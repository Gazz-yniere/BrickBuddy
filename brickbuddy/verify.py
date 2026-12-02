"""Analyse locale d'un set à vérifier : répartition et sets à démonter."""
from . import config
from . import db
from . import rebrickable
from . import settings


def set_inventory(set_num):
    """Même inventaire requis, depuis Rebrickable ou la base en mode hors ligne."""
    if config.external_requests_enabled():
        if not settings.setting_value("REBRICKABLE_API_KEY"):
            raise RuntimeError("Configurez REBRICKABLE_API_KEY pour vérifier un set.")
        return rebrickable.fetch_set_inventory(set_num)
    return local_set_inventory(set_num)


def local_set_inventory(set_num):
    """Réutilise la liste complète d'un exemplaire, jamais la somme des copies.

    La quantité requise est `quantity`, pas ce qui manque ou ce qui est trouvé.
    Si plusieurs copies existent, la liste la plus renseignée sert de modèle.
    Les composants de figurines ne sont pas ajoutés une deuxième fois : comme
    Rebrickable, set_parts contient déjà les figurines comme références entières.
    """
    set_num = set_num if "-" in set_num else f"{set_num}-1"
    with db.database() as connection:
        item = connection.execute(
            """SELECT s.*, (SELECT COUNT(*) FROM set_parts p WHERE p.set_id = s.id) AS part_count
               FROM sets s WHERE s.set_num = ?
               ORDER BY part_count DESC, s.id LIMIT 1""",
            (set_num,),
        ).fetchone()
        if item is None or not item["part_count"]:
            suggestions = connection.execute(
                """SELECT DISTINCT s.set_num FROM sets s
                   WHERE EXISTS (SELECT 1 FROM set_parts p WHERE p.set_id = s.id)
                   ORDER BY s.set_num LIMIT 5"""
            ).fetchall()
            message = (
                f"Mode hors ligne : aucune liste de pièces enregistrée localement pour le set {set_num}. "
            )
            if suggestions:
                message += "Essaie une référence disponible : " + ", ".join(
                    row["set_num"] for row in suggestions
                ) + "."
            else:
                message += (
                    "Aucun set avec une liste de pièces n'est disponible dans la base. "
                    "Importe d'abord un inventaire lorsque les requêtes externes sont activées."
                )
            raise ValueError(message)
        parts = connection.execute(
            """SELECT part_num, part_name, color_id, color_name, quantity, image_url, item_type
               FROM set_parts WHERE set_id = ? ORDER BY id""",
            (item["id"],),
        ).fetchall()
    info = {
        "set_num": item["set_num"], "name": item["title"],
        "set_img_url": item["set_image_url"], "year": item["year"],
        "theme_name": item["theme_name"],
    }
    return info, [dict(part) for part in parts]


def target_set(connection, set_num):
    """Exemplaire vérifié : en préparation d'abord, sinon la première copie.

    Cette copie ne peut pas se fournir elle-même ; les autres exemplaires de la
    même référence restent des donneurs possibles, en ligne comme hors ligne.
    """
    return connection.execute(
        """SELECT id, in_gathering FROM sets WHERE set_num = ?
           ORDER BY in_gathering DESC, id LIMIT 1""",
        (set_num,),
    ).fetchone()


def available_quantities(connection, exclude_set_id=None):
    """Vrac et pièces réellement trouvées dans les autres sets, sans les modifier."""
    stock = {
        (row["part_num"], int(row["color_id"])): int(row["quantity"])
        for row in connection.execute("SELECT part_num, color_id, quantity FROM stock_parts")
    }
    in_sets = {
        (row["part_num"], int(row["color_id"])): int(row["quantity"])
        for row in connection.execute(
            """SELECT p.part_num, p.color_id,
                      SUM(p.quantity - p.missing_quantity) AS quantity
               FROM set_parts p JOIN sets s ON s.id = p.set_id
               WHERE (s.in_collection = 1 OR s.in_gathering = 1)
                     AND p.quantity > p.missing_quantity
                     AND (? IS NULL OR s.id != ?)
               GROUP BY p.part_num, p.color_id""",
            (exclude_set_id, exclude_set_id),
        )
    }
    return stock, in_sets


def shares(rows):
    """Répartit les pièces requises entre vrac, sets et achat."""
    needed = sum(int(row["needed"]) for row in rows)
    from_stock = sum(int(row["take"]) for row in rows)
    from_sets = sum(int(row["in_sets"]) for row in rows)
    to_buy = sum(int(row["to_buy"]) for row in rows)
    if not needed:
        return {
            "needed": 0, "from_stock": 0, "from_sets": 0, "to_buy": 0,
            "owned_pct": 0, "stock_pct": 0, "sets_pct": 0,
            "missing_pct": 0, "complete": True,
        }
    return {
        "needed": needed, "from_stock": from_stock, "from_sets": from_sets,
        "to_buy": to_buy,
        "owned_pct": round(100 * (from_stock + from_sets) / needed),
        "stock_pct": round(100 * from_stock / needed),
        "sets_pct": round(100 * from_sets / needed),
        "missing_pct": round(100 * to_buy / needed),
        "complete": to_buy == 0,
    }


def chart_data(summary):
    """Données du donut Highcharts, au même format que l'accueil."""
    return {
        "pieces": {
            "labels": ["En vrac", "Dans tes sets", "À acheter"],
            "values": [
                int(summary.get("from_stock") or 0),
                int(summary.get("from_sets") or 0),
                int(summary.get("to_buy") or 0),
            ],
        }
    }


def set_sources(connection, keys, exclude_set_id=None, everywhere=False):
    """Sets possédés pouvant fournir les clés, avec quantité réellement trouvée.

    Par défaut : seulement les sets rangés, hors figurines (sets à démonter).
    Avec `everywhere`, mêmes règles que `available_quantities` (sets rangés et
    sets à réunir, figurines comprises) pour dire d'où vient chaque pièce.
    """
    if not keys:
        return {}
    placeholders = ",".join("(?, ?)" for _ in keys)
    params = [1 if everywhere else 0, exclude_set_id, exclude_set_id, 1 if everywhere else 0]
    params += [value for key in keys for value in key]
    rows = connection.execute(
        f"""
        SELECT s.id AS set_id, s.set_num, s.title, s.in_collection, p.part_num, p.color_id,
               SUM(p.quantity - p.missing_quantity) AS qty,
               (SELECT COUNT(*) FROM set_parts sp WHERE sp.set_id = s.id) AS size
        FROM set_parts p JOIN sets s ON s.id = p.set_id
        WHERE (s.in_collection = 1 OR (? = 1 AND s.in_gathering = 1))
              AND (? IS NULL OR s.id != ?)
              AND (? = 1 OR (p.item_type != 'minifig' AND p.part_num NOT LIKE 'fig-%'))
              AND p.quantity > p.missing_quantity
              AND (p.part_num, p.color_id) IN ({placeholders})
        GROUP BY s.id, p.part_num, p.color_id
        ORDER BY s.set_num, s.id, p.part_num, p.color_id
        """,
        params,
    ).fetchall()
    result = {}
    for row in rows:
        key = (row["part_num"], int(row["color_id"] or 0))
        result.setdefault(key, []).append({
            "set_id": row["set_id"], "set_num": row["set_num"],
            "title": row["title"], "qty": int(row["qty"]), "size": int(row["size"]),
            "in_collection": bool(row["in_collection"]),
        })
    return result


ORIGINS = (
    ("sets", "Dans tes sets", "in_sets"),
    ("stock", "En vrac", "take"),
    ("buy", "À acheter", "to_buy"),
)

ORIGIN_COPY = {
    "sets": ("dans un set", "Déjà chez toi, rangées dans un autre set : à récupérer en le démontant."),
    "stock": ("en vrac", "À prendre directement dans ton vrac."),
    "buy": ("à acheter", "Ni dans ton vrac ni dans tes sets : à commander."),
}


def explain_origins(rows, holders, ranking, price_map=None):
    """Précise, pour chaque pièce, d'où vient chaque quantité.

    - `holders` : sets qui fournissent la part « dans tes sets », les sets à
      démonter suggérés en premier, puis ceux qui en contiennent le plus ;
    - `unit_price` / `buy_amount` : prix déjà relevé pour la part à acheter.
    Rien n'est recalculé : vrac, sets et achat gardent leurs quantités.
    """
    price_map = price_map or {}
    rank = {item["set_id"]: index for index, item in enumerate(ranking)}
    for row in rows:
        key = (row["part_num"], int(row["color_id"] or 0))
        entries = sorted(
            holders.get(key, []),
            key=lambda entry: (rank.get(entry["set_id"], len(rank)), -entry["qty"],
                               entry["set_num"], entry["set_id"]),
        )
        left = int(row["in_sets"])
        picked = []
        for entry in entries:
            if left <= 0:
                break
            qty = min(left, entry["qty"])
            picked.append({**entry, "take": qty})
            left -= qty
        row["holders"] = picked
        row["set_rank"] = rank.get(picked[0]["set_id"], len(rank)) if picked else len(rank)
        unit_price = price_map.get(key)
        row["unit_price"] = unit_price or None
        row["buy_amount"] = round(row["to_buy"] * unit_price, 2) if unit_price else None
        row["origin_count"] = sum(1 for _, _, field in ORIGINS if row[field] > 0)
    return rows


def origin_sections(rows):
    """Rubriques de la liste : une pièce répartie figure dans chacune de ses origines."""
    sections = []
    for key, title, field in ORIGINS:
        items = [row for row in rows if row[field] > 0]
        if key == "sets":
            first_set = lambda row: row["holders"][0]["set_num"] if row.get("holders") else ""
            items.sort(key=lambda row: (row.get("set_rank", 0), first_set(row)))
        unit, hint = ORIGIN_COPY[key]
        sections.append({
            "key": key, "title": title, "field": field, "rows": items,
            "pieces": sum(int(row[field]) for row in items),
            "unit": unit, "hint": hint,
        })
    return sections


def rank_sets(rows, sources, max_sets=12):
    """Suggestion déterministe de sets à démonter, du plus rentable au moins."""
    # Le besoin restant est ce que le vrac ne couvre pas : les pièces déjà
    # trouvées dans un set comptent comme possédées, mais pour les utiliser il
    # faut démonter le set qui les contient. `to_buy` est déjà calculé après
    # déduction de tous les sets et ne peut donc pas servir ici.
    remaining = {}
    for row in rows:
        key = (row["part_num"], int(row["color_id"] or 0))
        need = int(row["needed"]) - int(row["take"])
        if need > 0:
            remaining[key] = need
    if not remaining:
        return []

    sets = {}
    for key, entries in sources.items():
        for entry in entries:
            item = sets.setdefault(entry["set_id"], {
                "set_id": entry["set_id"], "set_num": entry["set_num"],
                "title": entry["title"], "size": entry["size"], "parts": {},
            })
            item["parts"][key] = entry["qty"]

    ranking = []
    chosen = set()
    for _ in range(max_sets):
        best = None
        for item in sets.values():
            if item["set_id"] in chosen:
                continue
            apport = {}
            total = 0
            for key, need in remaining.items():
                qty = min(need, item["parts"].get(key, 0))
                if qty > 0:
                    apport[key] = qty
                    total += qty
            if not total:
                continue
            score = total / item["size"] if item["size"] else 0
            candidate = (-score, item["set_num"], item["set_id"], item, apport, total)
            if best is None or candidate[:3] < best[:3]:
                best = candidate
        if best is None:
            break
        _, _, _, item, apport, total = best
        chosen.add(item["set_id"])
        for key, qty in apport.items():
            remaining[key] -= qty
        ranking.append({
            "set_id": item["set_id"], "set_num": item["set_num"],
            "title": item["title"], "pieces": total,
            "parts": [
                {"part_num": key[0], "color_id": key[1], "qty": qty}
                for key, qty in sorted(apport.items())
            ],
        })
    return ranking
