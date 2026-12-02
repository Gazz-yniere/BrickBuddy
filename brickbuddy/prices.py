"""Prix de l'inventaire : relève quotidienne, file, marqueurs."""
from . import brickowl
from . import config
from . import db
from . import rates
from . import settings
from .flask_app import app
import re
import sqlite3
import threading
import time

# --- Prix des pièces -------------------------------------------------------
# L'API Rebrickable n'expose aucun prix (sa documentation renvoie explicitement
# vers BrickLink et BrickOwl) : la source des prix est donc l'API BrickOwl,
# relevée une fois par jour et gardée dans la base locale.
PRICE_REFRESH_SECONDS = 24 * 3600



PRICE_REFRESH_LOCK_SECONDS = 30 * 60



PRICE_MISSING_RETRY_SECONDS = 30 * 24 * 3600



PRICE_REFRESH_LOG_EVERY = 25



# Une course abandonne après ce nombre d'échecs consécutifs (réseau coupé, clé
# refusée) : une référence fautive ne doit pas condamner les suivantes.
PRICE_FAILURE_LIMIT = 5



# La jauge reste affichée quelques secondes après une course courte : sinon le
# bouton semble ne rien faire quand il n'y a qu'une ou deux pièces à relever.
PRICE_GAUGE_GRACE_SECONDS = 8



DEFAULT_GBP_EUR_RATE = config.DEFAULT_GBP_EUR_RATE



# Pages d'inventaire Rebrickable dont on tire les références BrickOwl, set par set.
PRICE_BOID_SET_LIMIT = 300



# Rebrickable range les figurines sous la couleur 0 : elles n'ont pas de prix.
MINIFIG_COLOR_ID = 0



def prices_enabled():
    """L'affichage des prix demande l'option SHOW_PRICES et une clé BrickOwl."""
    return settings.flag("SHOW_PRICES") and bool(settings.setting_value("BRICKOWL_API_KEY"))



def gbp_to_eur(amount):
    """Convertit un prix BrickOwl (livres) en euros avec le taux en service."""
    return round(float(amount) * rates.current_rate(), 2)



@app.template_filter("price_eur")
def price_eur(amount):
    """Prix en euros au format français : 1 234 €, 3,50 €."""
    if amount is None:
        return ""
    value = float(amount)
    text = f"{round(value):d}" if value >= 100 else f"{value:.2f}"
    whole, _, decimals = text.partition(".")
    groups = re.findall(r".{1,3}", whole[::-1])
    whole = "\u202f".join(group[::-1] for group in reversed(groups))
    return f"{whole}{',' + decimals if decimals else ''} €"



def remember_brickowl_boids(connection, parts):
    """
    Mémorise les références BrickOwl publiées par Rebrickable, source direct des prix.

    Une pièce importée d'un set dont la référence n'est pas publiée est notée
    « connue sans référence » (« boid » vide) : la relève la laisse de côté au
    lieu de la payer une requête Rebrickable à chaque passage.
    """
    rows = [
        (part["part_num"], int(part.get("color_id") or 0), part.get("brickowl_boid") or "")
        for part in parts
        if part.get("item_type") != "minifig"
        and not str(part.get("part_num") or "").startswith("fig-")
    ]
    if not rows:
        return
    connection.executemany(
        """
        INSERT INTO part_boids (part_num, color_id, boid)
        VALUES (?, ?, ?)
        ON CONFLICT(part_num, color_id) DO UPDATE SET
            boid = CASE WHEN excluded.boid != '' THEN excluded.boid ELSE part_boids.boid END
        """,
        rows,
    )



def sets_needing_boids(connection):
    """Sets dont l'inventaire n'a pas encore livré ses références BrickOwl."""
    return connection.execute(
        """
        SELECT DISTINCT s.id AS set_id, s.set_num
        FROM sets s
        JOIN (
            SELECT set_id, part_num, color_id FROM set_parts
            WHERE item_type != 'minifig' AND part_num NOT LIKE 'fig-%'
            UNION
            SELECT set_id, part_num, color_id FROM minifig_parts
            WHERE part_num NOT LIKE 'fig-%'
        ) p ON p.set_id = s.id
        LEFT JOIN part_boids b
            ON b.part_num = p.part_num AND b.color_id = p.color_id
        WHERE b.part_num IS NULL
              AND (s.in_collection = 1 OR s.in_gathering = 1)
        ORDER BY s.set_num
        """
    ).fetchall()



def refresh_known_boids(connection):
    """
    Complète les références BrickOwl connues pour les sets importés, set par set.

    Une page d'inventaire par set suffit pour ses mille premières pièces : aucune
    référence n'est demandée une par une. Une page ratée laisse les autres sets
    continuer et prévient l'hébergeur.

    Les écritures sont groupées **après** les appels réseau : chaque requête ouvre
    sa propre connexion pour son portique et prend le verrou d'écriture. Écrire
    entre deux sets garderait ce verrou pendant la requête suivante et la relève
    mourrait sur « database is locked ».
    """
    if not config.external_requests_enabled():
        return 0
    targets = sets_needing_boids(connection)
    if not targets:
        return 0
    app.logger.info("Rebrickable : %d set(s) sans références BrickOwl connues.", len(targets))
    resolved = 0
    found = []
    without_reference = []
    for row in targets:
        set_num = row["set_num"]
        try:
            boids, rows = brickowl.fetch_set_boids(set_num)
        except (RuntimeError, ValueError):
            app.logger.warning(
                "Rebrickable : références BrickOwl du set %s indisponibles.", set_num
            )
            continue
        found.extend(
            (part_num, color_id, boid) for (part_num, color_id), boid in boids.items()
        )
        # Les pièces de ce set sans référence publiée sont notées « connue sans prix »,
        # et ne repasseront plus par Rebrickable lors des prochaines relèves. Un
        # inventaire qui ne répond pas (aucune pièce lue) ne reçoit aucun marqueur.
        if rows:
            unknown = connection.execute(
                """
                SELECT p.part_num, p.color_id FROM (
                    SELECT part_num, color_id, item_type FROM set_parts WHERE set_id = ?
                    UNION ALL
                    SELECT part_num, color_id, 'part' AS item_type FROM minifig_parts WHERE set_id = ?
                ) p
                WHERE p.item_type != 'minifig' AND p.part_num NOT LIKE 'fig-%'
                """,
                (row["set_id"], row["set_id"]),
            ).fetchall()
            without_reference.extend(
                (part["part_num"], int(part["color_id"] or 0)) for part in unknown
            )
        resolved += len(boids)
        app.logger.info(
            "Rebrickable : %d référence(s) BrickOwl ajoutée(s) pour le set %s.",
            len(boids),
            set_num,
        )
    if found:
        connection.executemany(
            """
            INSERT INTO part_boids (part_num, color_id, boid)
            VALUES (?, ?, ?)
            ON CONFLICT(part_num, color_id) DO UPDATE SET boid = excluded.boid
            """,
            found,
        )
    if without_reference:
        connection.executemany(
            """
            INSERT INTO part_boids (part_num, color_id, boid)
            VALUES (?, ?, '')
            ON CONFLICT(part_num, color_id) DO NOTHING
            """,
            without_reference,
        )
    connection.commit()
    return resolved



def priced_references(connection):
    """Nombre de références possédées qui ont effectivement un prix en base."""
    return connection.execute(
        """
        SELECT COUNT(*) AS n FROM (
            SELECT wanted.part_num, wanted.color_id
            FROM (
                SELECT part_num, color_id FROM stock_parts
                WHERE item_type != 'minifig' AND part_num NOT LIKE 'fig-%'
                UNION
                SELECT sp.part_num, sp.color_id
                FROM set_parts sp JOIN sets s ON s.id = sp.set_id
                WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                      AND sp.item_type != 'minifig' AND sp.part_num NOT LIKE 'fig-%'
                UNION
                SELECT mp.part_num, mp.color_id
                FROM minifig_parts mp JOIN sets s ON s.id = mp.set_id
                WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                      AND mp.part_num NOT LIKE 'fig-%'
            ) AS wanted
            JOIN part_prices p
                ON p.part_num = wanted.part_num AND p.color_id = wanted.color_id
            WHERE p.price_gbp > 0
        )
        """
    ).fetchone()["n"]



def priceable_references(connection):
    """Nombre de références possédées qui peuvent réellement avoir un prix.

    Les figurines et les `fig-*` n'en ont pas : les compter dans le dénominateur
    de « Paramètres » faisait croire que BrickOwl en oubliait des centaines.
    """
    return connection.execute(
        """
        SELECT COUNT(*) AS n FROM (
            SELECT part_num, color_id FROM stock_parts
            WHERE item_type != 'minifig' AND part_num NOT LIKE 'fig-%'
            UNION
            SELECT sp.part_num, sp.color_id
            FROM set_parts sp JOIN sets s ON s.id = sp.set_id
            WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                  AND sp.item_type != 'minifig' AND sp.part_num NOT LIKE 'fig-%'
            UNION
            SELECT mp.part_num, mp.color_id
            FROM minifig_parts mp JOIN sets s ON s.id = mp.set_id
            WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                  AND mp.part_num NOT LIKE 'fig-%'
        )
        """
    ).fetchone()["n"]



def price_targets(connection):
    """
    Références possédées dont le prix est **absent ou vieux de plus de 24 h**.

    Une course ne traite que cette file : ajouter un set n'entraîne pas une
    nouvelle relève de tout l'inventaire, et un prix frais n'est jamais redemandé.
    Les figurines (`item_type = 'minifig'`) et les références connues sans
    référence BrickOwl (« boid » vide) sont exclues : elles n'ont pas de prix
    direct chez BrickOwl.
    """
    cutoff = time.time() - PRICE_REFRESH_SECONDS
    rows = connection.execute(
        """
        SELECT wanted.part_num, wanted.color_id, COALESCE(b.boid, p.boid, '') AS boid
        FROM (
            SELECT part_num, color_id FROM stock_parts
            WHERE item_type != 'minifig' AND part_num NOT LIKE 'fig-%'
            UNION
            SELECT sp.part_num, sp.color_id
            FROM set_parts sp JOIN sets s ON s.id = sp.set_id
            WHERE (s.in_collection = 1 OR s.in_gathering = 1)
              AND sp.item_type != 'minifig' AND sp.part_num NOT LIKE 'fig-%'
            UNION
            SELECT mp.part_num, mp.color_id
            FROM minifig_parts mp JOIN sets s ON s.id = mp.set_id
            WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                  AND mp.part_num NOT LIKE 'fig-%'
        ) AS wanted
        LEFT JOIN part_boids b
            ON b.part_num = wanted.part_num AND b.color_id = wanted.color_id
        LEFT JOIN part_prices p
            ON p.part_num = wanted.part_num AND p.color_id = wanted.color_id
        WHERE (p.part_num IS NULL OR p.fetched_at < ?)
              AND (b.part_num IS NULL OR b.boid != '')
        ORDER BY wanted.part_num, wanted.color_id
        """,
        (cutoff,),
    ).fetchall()
    return [(row["part_num"], int(row["color_id"] or 0), row["boid"] or "") for row in rows]



def record_part_price(part_num, color_id, boid, price):
    """Enregistre un prix relevé ; un prix absent est repousse d'un mois."""
    now = time.time()
    # Un prix relevé à 0 est un « pas de prix » : la référence est trop rare chez
    # les vendeurs, on ne la redemande pas chaque jour.
    fetched_at = now if price else now + (PRICE_MISSING_RETRY_SECONDS - PRICE_REFRESH_SECONDS)
    with db.database() as connection:
        connection.execute(
            """
            INSERT INTO part_prices (part_num, color_id, boid, price_gbp, fetched_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(part_num, color_id) DO UPDATE SET
                boid = excluded.boid,
                price_gbp = excluded.price_gbp,
                fetched_at = excluded.fetched_at
            """,
            (part_num, color_id, boid, float(price or 0), fetched_at),
        )



def set_price_targets(parts, remember=False):
    """Références d'un set vérifié dont le prix manque ou a plus de 24 h.

    Le BOID vient de l'inventaire Rebrickable déjà lu pour la vérification, ou
    de `part_boids` pour les sets importés auparavant. Avec `remember`, on
    enregistre d'abord ces références en base ; sans, la fonction ne fait que lire.
    """
    cutoff = time.time() - PRICE_REFRESH_SECONDS
    targets = []
    seen = set()
    with db.database() as connection:
        if remember:
            remember_brickowl_boids(connection, parts)
        for part in parts:
            if part.get("item_type") == "minifig":
                continue
            part_num = str(part.get("part_num") or "")
            if not part_num or part_num.startswith("fig-"):
                continue
            key = (part_num, int(part.get("color_id") or 0))
            if key in seen:
                continue
            seen.add(key)
            boid = str(part.get("brickowl_boid") or "")
            if not boid:
                row = connection.execute(
                    "SELECT boid FROM part_boids WHERE part_num = ? AND color_id = ?", key
                ).fetchone()
                boid = row["boid"] if row else ""
            if not boid:
                continue  # référence jamais publiée par Rebrickable : pas de prix
            price = connection.execute(
                "SELECT fetched_at FROM part_prices WHERE part_num = ? AND color_id = ?", key
            ).fetchone()
            if price and price["fetched_at"] >= cutoff:
                continue
            targets.append((key[0], key[1], boid))
    return targets


def refresh_set_prices(parts):
    """Lance en arrière-plan la relève ciblée des prix d'un set vérifié."""
    if not config.external_requests_enabled() or not prices_enabled():
        return 0
    targets = set_price_targets(parts, remember=True)
    if not targets:
        return 0
    threading.Thread(
        target=refresh_part_prices,
        kwargs={"targets": targets, "targeted": True},
        daemon=True,
    ).start()
    return len(targets)


def refresh_part_prices(limit=None, targets=None, targeted=False):
    """Relève les prix de l'inventaire chez BrickOwl, uniquement ceux qui manquent
    ou qui ont plus de 24 h, en une course sans plafond.

    Une course `targeted` ne porte que sur les références d'un set vérifié : elle
    ne touche ni à la date ni à la jauge de la relève générale de l'inventaire.
    La limite ne sert qu'à raccourcir une course dans les tests.
    """
    if not config.external_requests_enabled():
        return 0
    if targets is None:
        with db.database() as connection:
            # Les pièces importées d'un set n'ont pas toutes leur référence BrickOwl en
            # base : on la demande une fois par set, jamais une fois par pièce.
            refresh_known_boids(connection)
            targets = price_targets(connection)
            if limit:
                targets = targets[:limit]
    if not targets:
        if not targeted:
            save_price_progress(0, 0)
            mark_prices_refreshed()
        app.logger.info("BrickOwl : aucun prix à relever")
        return 0
    app.logger.info("BrickOwl : relève de %d références, commencée", len(targets))
    if not targeted:
        save_price_progress(0, len(targets))
    saved = 0
    unknown = 0
    failures = 0
    interrupted = False
    for index, (part_num, color_id, cached_boid) in enumerate(targets, start=1):
        if not config.external_requests_enabled():
            interrupted = True
            break
        # La jauge avance avant chaque référence : elle montre la pièce en cours.
        if not targeted:
            save_price_progress(index, len(targets))
        try:
            boid = cached_boid or brickowl.lookup_brickowl_boid(part_num, color_id)
        except (RuntimeError, ValueError) as error:
            failures = _price_failure(failures, error, index, len(targets))
            if failures >= PRICE_FAILURE_LIMIT:
                interrupted = True
                break
            continue
        if not boid:
            # Référence jamais publiée chez BrickOwl : rien à relever. La marqueur
            # « connue sans référence » la garde hors de la file, sans prix en base.
            unknown += 1
            failures = 0
            with db.database() as connection:
                connection.execute(
                    """
                    INSERT INTO part_boids (part_num, color_id, boid)
                    VALUES (?, ?, '')
                    ON CONFLICT(part_num, color_id) DO NOTHING
                    """,
                    (part_num, color_id),
                )
                connection.commit()
            continue
        try:
            price = brickowl.extract_brickowl_price(brickowl.brickowl_get("catalog/price_history", {"boid": boid}))
        except LookupError:
            record_part_price(part_num, color_id, boid, 0)
            unknown += 1
            failures = 0
            continue
        except (RuntimeError, ValueError) as error:
            failures = _price_failure(failures, error, index, len(targets))
            if failures >= PRICE_FAILURE_LIMIT:
                interrupted = True
                break
            continue
        record_part_price(part_num, color_id, boid, price)
        saved += 1
        failures = 0
        if index % PRICE_REFRESH_LOG_EVERY == 0:
            app.logger.info("BrickOwl : relève des prix %d/%d", index, len(targets))
    if interrupted:
        if not targeted:
            with db.database() as connection:
                connection.execute("UPDATE price_refresh_state SET running_since = 0 WHERE id = 1")
    elif not targeted:
        mark_prices_refreshed()
    app.logger.info(
        "BrickOwl : relève %s · %d prix relevés, %d références sans prix",
        "interrompue" if interrupted else "terminée",
        saved,
        unknown,
    )
    return saved



def _price_failure(failures, error, index, total):
    """Compte un échec de référence sans abandonner la course dès le premier."""
    app.logger.warning(
        "BrickOwl : référence %d/%d ignorée (%s)%s",
        index,
        total,
        error,
        " ; la relève s'arrête" if failures + 1 >= PRICE_FAILURE_LIMIT else "",
    )
    return failures + 1



def mark_prices_refreshed():
    """Horodate la dernière relève des prix."""
    with db.database() as connection:
        connection.execute(
            "UPDATE price_refresh_state SET last_refresh_date = ?, running_since = 0 WHERE id = 1",
            (time.strftime("%Y-%m-%d"),),
        )



def save_price_progress(done, total):
    """Enregistre l'avancement que lit la jauge de la page « Paramètres »."""
    with db.database() as connection:
        connection.execute(
            "UPDATE price_refresh_state SET progress_done = ?, progress_total = ? WHERE id = 1",
            (int(done), int(total)),
        )



def price_progress():
    """Avancement de la relève : pièces traitées sur le total de la course."""
    with db.database() as connection:
        row = connection.execute(
            """
            SELECT running_since, finished_at, progress_done, progress_total
            FROM price_refresh_state WHERE id = 1
            """
        ).fetchone()
    if row is None:
        return {"running": False, "done": 0, "total": 0}
    now = time.time()
    running_since = row["running_since"] or 0
    finished_at = row["finished_at"] or 0
    # Le verrou pendant la course, puis un court délai pour qu'une course rapide
    # reste visible dans la jauge après le clic sur « Rafraîchir les prix ».
    running = (bool(running_since) and now - running_since <= PRICE_REFRESH_LOCK_SECONDS) or (
        bool(finished_at) and now - finished_at <= PRICE_GAUGE_GRACE_SECONDS
    )
    return {
        "running": running,
        "done": int(row["progress_done"] or 0),
        "total": int(row["progress_total"] or 0),
    }



def prices_refreshed_today():
    """True si une relève des prix a déjà eu lieu aujourd'hui."""
    with db.database() as connection:
        row = connection.execute(
            "SELECT last_refresh_date FROM price_refresh_state WHERE id = 1"
        ).fetchone()
    return bool(row and row["last_refresh_date"] == time.strftime("%Y-%m-%d"))



def run_price_refresh(limit=None):
    try:
        refresh_part_prices(limit)
    except (RuntimeError, ValueError, OSError, sqlite3.Error) as error:
        app.logger.warning("Relève des prix interrompue : %s", error)
    finally:
        with db.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET running_since = 0, finished_at = ? WHERE id = 1",
                (time.time(),),
            )



def claim_price_refresh(force=False):
    """Réserve la relève des prix et la lance en arrière-plan ; False si déjà lancée.

    `force` sert au bouton « Rafraîchir les prix » : il passe outre l'horodatage
    du jour pour relancer la file, mais **ne refait pas** les prix déjà frais.
    """
    if not config.external_requests_enabled():
        return False
    with db.database() as connection:
        state = connection.execute(
            "SELECT last_refresh_date, running_since FROM price_refresh_state WHERE id = 1"
        ).fetchone()
        if state is None:
            return False
        stale_lock = (
            state["running_since"]
            and time.time() - state["running_since"] > PRICE_REFRESH_LOCK_SECONDS
        )
        if state["running_since"] and not stale_lock:
            return False
        if force:
            # Le bouton force une relève : on efface l'horodatage du jour pour
            # qu'elle reparte vraiment au lieu de ne rien relever.
            connection.execute(
                "UPDATE price_refresh_state SET last_refresh_date = '', running_since = ?, "
                "progress_done = 0, progress_total = 0 WHERE id = 1",
                (time.time(),),
            )
        else:
            if state["last_refresh_date"] == time.strftime("%Y-%m-%d"):
                return False
            connection.execute(
                "UPDATE price_refresh_state SET running_since = ?, "
                "progress_done = 0, progress_total = 0 WHERE id = 1",
                (time.time(),),
            )
    threading.Thread(target=run_price_refresh, daemon=True).start()
    return True



def request_price_refresh():
    """Lance la relève des prix au premier affichage de la journée, en arrière-plan."""
    if config.external_requests_enabled() and prices_enabled() and not prices_refreshed_today():
        claim_price_refresh()



def price_refresh_running():
    """True pendant qu'une relève des prix tourne (verrou posé depuis moins de 30 min)."""
    with db.database() as connection:
        row = connection.execute(
            "SELECT running_since FROM price_refresh_state WHERE id = 1"
        ).fetchone()
    running_since = row["running_since"] if row else 0
    return bool(running_since) and time.time() - running_since <= PRICE_REFRESH_LOCK_SECONDS



def load_price_map(connection):
    """Prix unitaires en euros, par (référence, couleur), pour les prix connus.

    Une figurine n'a pas de référence BrickOwl : son prix estimé est la somme des
    composants déjà relevés, multipliée par leur quantité dans la figurine. Cela
    ne coûte **aucune requête** de plus et suit automatiquement les prix des pièces.
    """
    rate = rates.current_rate()
    price_map = {
        (row["part_num"], int(row["color_id"] or 0)): round(float(row["price_gbp"]) * rate, 2)
        for row in connection.execute(
            "SELECT part_num, color_id, price_gbp FROM part_prices WHERE price_gbp > 0"
        ).fetchall()
    }
    for row in connection.execute(
        """
        SELECT mp.fig_num, SUM(pp.price_gbp * mp.quantity) AS price_gbp
        FROM minifig_parts mp
        JOIN part_prices pp
            ON pp.part_num = mp.part_num AND pp.color_id = mp.color_id
        WHERE pp.price_gbp > 0
        GROUP BY mp.fig_num
        """
    ).fetchall():
        price_map[(row["fig_num"], 0)] = round(float(row["price_gbp"]) * rate, 2)
    return price_map



def price_refresh_date():
    """Date du dernier relevé de prix, affichée aux utilisateurs."""
    with db.database() as connection:
        row = connection.execute(
            "SELECT last_refresh_date FROM price_refresh_state WHERE id = 1"
        ).fetchone()
    raw = (row["last_refresh_date"] if row else "") or ""
    if not raw:
        return ""
    try:
        year, month, day = raw.split("-")
        return f"{day}/{month}/{year}"
    except ValueError:
        return raw
