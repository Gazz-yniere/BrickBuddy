"""Sachets des sets : la liste des pièces par sachet numéroté.

Source : l'API publique de Bricks Per Bag, `https://bricksperbag.com/api/sets/<numéro>`.
C'est la seule API qui renvoie la répartition pièces → sachet d'un set ; ni
Rebrickable ni l'API GraphQL de LEGO ne la donnent (leurs inventaires sont
globaux, sans sachet). Un appel par set, résultat gardé en base
(`set_bags` + `set_bag_parts`) : les écrans requêtent la base, jamais le site,
et un set absent de la source n'est pas une erreur mais « aucun sachet ».
"""
from . import config
from . import db
from . import set_gallery
import json
import threading
import time
import urllib.error
import urllib.request

BAGS_API_URL = "https://bricksperbag.com/api/sets/"
# Un gros set (Millennium Falcon, 17 sachets) tient largement sous 4 Mo de JSON.
MAX_BAGS_BYTES = 4_000_000
BAGS_HEADERS = {
    "User-Agent": "BrickBuddy/1.0 (collection LEGO personnelle)",
    "Accept": "application/json",
    "Accept-Encoding": "identity",
}


def _bag_sort_key(bag_number):
    """« 2 » avant « 10 » ; « Extra » et autres libellés après les numéros."""
    text = str(bag_number)
    return (0, int(text), "") if text.isdigit() else (1, 0, text)


def parse_bags_payload(payload):
    """Payload JSON de Bricks Per Bag → [{bag_number, leftover, virtual, parts}].

    Chaque pièce porte son numéro LEGO (`part_ex_id`), son identifiant de
    couleur LEGO (`color_id`), sa quantité et son nom ; ce sont les clés de
    jonction avec l'inventaire de BrickBuddy.
    """
    bags = []
    for bag in payload.get("bags") or []:
        number = str(bag.get("bagNumber") or "").strip()
        if not number:
            continue
        parts = []
        for part in bag.get("parts") or []:
            part_num = str(part.get("part_ex_id") or part.get("bl_part_id") or "").strip()
            if not part_num:
                continue
            parts.append({
                "part_num": part_num[:32],
                "color_id": int(part.get("color_id") or 0),
                "color_name": str(part.get("colorName") or "")[:64],
                "quantity": max(int(part.get("quantity") or 0), 0),
                "part_name": str(part.get("name") or "")[:255],
            })
        bags.append({
            "bag_number": number[:16],
            "leftover": bool(bag.get("leftover")),
            "virtual": bool(bag.get("virtual")),
            "parts": [part for part in parts if part["quantity"] > 0],
        })
    bags.sort(key=lambda bag: _bag_sort_key(bag["bag_number"]))
    return bags


def fetch_set_bags(set_num):
    """Sachets d'un set depuis l'API ; [] si le set iinconnu de la source."""
    if not config.external_requests_enabled():
        raise RuntimeError("Les requêtes externes sont désactivées.")
    base = set_gallery.base_set_number(set_num)
    if not base:
        return []
    request = urllib.request.Request(BAGS_API_URL + base, headers=BAGS_HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(MAX_BAGS_BYTES)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []  # set absent de Bricks Per Bag : aucun sachet, sans erreur
        raise RuntimeError("Bricks Per Bag est injoignable.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError("Bricks Per Bag est injoignable.") from error
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError as error:
        raise RuntimeError("La réponse de Bricks Per Bag est illisible.") from error
    if not isinstance(payload, dict):
        raise RuntimeError("La réponse de Bricks Per Bag est illisible.")
    return parse_bags_payload(payload)


def save_bags(connection, set_num, bags):
    """Remplace les sachets enregistrés d'un set (stockés par référence)."""
    connection.execute("DELETE FROM set_bags WHERE set_num = ?", (set_num,))
    connection.execute("DELETE FROM set_bag_parts WHERE set_num = ?", (set_num,))
    now = time.time()
    for bag in bags:
        connection.execute(
            "INSERT INTO set_bags (set_num, bag_number, leftover, virtual, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (set_num, bag["bag_number"], int(bag["leftover"]), int(bag["virtual"]), now),
        )
        connection.executemany(
            "INSERT INTO set_bag_parts (set_num, bag_number, part_num, color_id, "
            "color_name, quantity, part_name) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (set_num, bag["bag_number"], part["part_num"], part["color_id"],
                 part["color_name"], part["quantity"], part["part_name"])
                for part in bag["parts"]
            ],
        )
    connection.commit()


def load_bags(connection, set_num):
    """Sachets enregistrés d'un set, pièces groupées, triés par numéro."""
    bags = connection.execute(
        "SELECT bag_number, leftover, virtual FROM set_bags WHERE set_num = ?",
        (set_num,),
    ).fetchall()
    ordered = sorted(bags, key=lambda bag: _bag_sort_key(bag["bag_number"]))
    result = []
    for bag in ordered:
        parts = connection.execute(
            """SELECT part_num, color_id, color_name, quantity, part_name
               FROM set_bag_parts WHERE set_num = ? AND bag_number = ?
               ORDER BY part_num, color_id""",
            (set_num, bag["bag_number"]),
        ).fetchall()
        result.append({"bag_number": bag["bag_number"], "leftover": bag["leftover"],
                       "virtual": bag["virtual"], "parts": parts})
    return result


def refresh_set_bags(set_num):
    """Relève les sachets d'un set et les enregistre ; renvoie leur nombre."""
    bags = fetch_set_bags(set_num)
    with db.database() as connection:
        save_bags(connection, set_num, bags)
    return len(bags)


# --- Sets déjà en collection : une vérification par set et par jour ---

BAG_CHECK_INTERVAL = 86_400
_bag_check_thread = None


def sets_needing_bag_check(connection, now=None):
    """Sets collectionnés sans sachet enregistré et non vérifiés aujourd'hui.

    Une référence sans sachet numéroté renvoie un 404 : sans trace, elle serait
    re-interrogée à chaque affichage de « Mes sets ».
    """
    now = time.time() if now is None else now
    rows = connection.execute(
        """
        SELECT s.set_num
        FROM sets s
        WHERE s.in_collection = 1
          AND NOT EXISTS (
              SELECT 1 FROM set_bags b WHERE b.set_num = s.set_num
          )
          AND NOT EXISTS (
              SELECT 1 FROM set_bag_checks c
              WHERE c.set_num = s.set_num AND c.checked_at > ?
          )
        """,
        (now - BAG_CHECK_INTERVAL,),
    ).fetchall()
    return [row["set_num"] for row in rows]


def run_bag_check():
    """Vérifie un par un les sets en attente ; chaque set est tracé, même vide."""
    with db.database() as connection:
        set_nums = sets_needing_bag_check(connection)
    for set_num in set_nums:
        try:
            refresh_set_bags(set_num)
        except (RuntimeError, ValueError):
            pass
        with db.database() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO set_bag_checks (set_num, checked_at) VALUES (?, ?)",
                (set_num, time.time()),
            )


def request_bag_check():
    """Lance la vérification des sachets en arrière-plan au premier affichage
    de « Mes sets » ; un seul fil à la fois, comme la relève des prix."""
    global _bag_check_thread
    if not config.external_requests_enabled():
        return
    if _bag_check_thread is not None and _bag_check_thread.is_alive():
        return
    _bag_check_thread = threading.Thread(target=run_bag_check, daemon=True)
    _bag_check_thread.start()


# --- Saisie manuelle : pour les sets que les sources ne couvrent pas ---

def ensure_bag(connection, set_num, label):
    """Crée le sachet s'il n'existe pas encore ; renvoie son libellé."""
    label = str(label).strip()[:16]
    if not label:
        return None
    existing = connection.execute(
        "SELECT 1 FROM set_bags WHERE set_num = ? AND bag_number = ?", (set_num, label)
    ).fetchone()
    if existing is None:
        connection.execute(
            "INSERT INTO set_bags (set_num, bag_number, leftover, virtual, fetched_at) "
            "VALUES (?, ?, 0, 0, ?)",
            (set_num, label, time.time()),
        )
    return label


def add_bag_part(connection, set_num, bag, part_num, color_name, quantity, part_name, color_id=0):
    """Ajoute (ou remplace) une pièce dans un sachet, en créant le sachet si besoin."""
    bag = ensure_bag(connection, set_num, bag)
    if bag is None:
        return None
    part_num = str(part_num).strip()[:32]
    if not part_num:
        return None
    quantity = max(int(quantity or 0), 0)
    connection.execute(
        "DELETE FROM set_bag_parts WHERE set_num = ? AND bag_number = ? AND part_num = ? AND color_id = ?",
        (set_num, bag, part_num, color_id),
    )
    if quantity > 0:
        connection.execute(
            "INSERT INTO set_bag_parts (set_num, bag_number, part_num, color_id, color_name, "
            "quantity, part_name) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (set_num, bag, part_num, color_id, str(color_name)[:64], quantity, str(part_name)[:255]),
        )
    connection.commit()
    return bag


def remove_bag_part(connection, set_num, bag, part_num, color_id=0):
    connection.execute(
        "DELETE FROM set_bag_parts WHERE set_num = ? AND bag_number = ? AND part_num = ? AND color_id = ?",
        (set_num, bag, part_num, color_id),
    )
    connection.commit()


def remove_bag(connection, set_num, bag):
    connection.execute("DELETE FROM set_bag_parts WHERE set_num = ? AND bag_number = ?", (set_num, bag))
    connection.execute("DELETE FROM set_bags WHERE set_num = ? AND bag_number = ?", (set_num, bag))
    connection.commit()