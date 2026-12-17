"""Cache local des catégories de pièces Rebrickable, rempli par référence manquante.

Le type d'une pièce vit ici : catégorie Rebrickable réelle (`part_categories`),
interrogée une seule fois par référence inconnue — jamais pour une référence
déjà en cache. C'est le vocabulaire du tri par type et de la machine de tri.
"""

from . import config
from . import rebrickable
import time

CHUNK = 1000
REFRESH_SECONDS = 24 * 3600


def ensure_categories(connection, part_nums):
    """Remplit le cache pour les références pas encore connues ; un échec
    réseau reste silencieux. Les références que Rebrickable ne connaît pas
    sont mémorisées sans catégorie pour ne pas être redemandées."""
    if not config.external_requests_enabled():
        return
    numbers = sorted({str(number) for number in part_nums if number})
    if not numbers:
        return
    known = {
        row["part_num"]
        for row in connection.execute("SELECT part_num FROM part_categories").fetchall()
    }
    missing = [number for number in numbers if number not in known]
    if not missing:
        return
    try:
        categories_page = rebrickable.rebrickable_get("part_categories/?page_size=1000")
        names = {
            int(row["id"]): row.get("name") or ""
            for row in categories_page.get("results", [])
            if row.get("id")
        }
        rows = []
        returned = set()
        for start in range(0, len(missing), CHUNK):
            chunk = missing[start : start + CHUNK]
            page = rebrickable.rebrickable_get(
                "parts/?part_nums=" + ",".join(chunk) + "&inc_part_details=1&page_size=1000"
            )
            for item in page.get("results", []):
                part_num = str(item.get("part_num") or "")
                category_id = int(item.get("part_cat_id") or 0)
                if part_num:
                    returned.add(part_num)
                    rows.append(
                        (part_num, category_id, names.get(category_id, "") or "Autres")
                    )
        for number in missing:
            if number not in returned:
                rows.append((number, 0, "Autres"))
    except (RuntimeError, ValueError):
        return
    connection.executemany(
        """
        INSERT INTO part_categories (part_num, category_id, category_name)
        VALUES (?, ?, ?)
        ON CONFLICT(part_num) DO UPDATE SET
            category_id = excluded.category_id,
            category_name = excluded.category_name
        """,
        rows,
    )
    connection.execute(
        "UPDATE part_category_state SET fetched_at = ? WHERE id = 1", (time.time(),)
    )
    connection.commit()


def category_names(connection, part_nums):
    """Nom de catégorie par référence, « Autres » pour ce qui est inconnu."""
    ensure_categories(connection, part_nums)
    rows = connection.execute(
        "SELECT part_num, category_name FROM part_categories"
    ).fetchall()
    known = {row["part_num"]: row["category_name"] or "Autres" for row in rows}
    return {str(number): known.get(str(number), "Autres") for number in part_nums}


def category_types(connection, part_nums):
    """(category_id, category_name) par référence ; sans catégorie connue,
    (0, ""). Le nom renvoyé est le type réel de Rebrickable, tel que la
    machine de tri le reçoit déjà dans son catalogue."""
    ensure_categories(connection, part_nums)
    rows = connection.execute(
        "SELECT part_num, category_id, category_name FROM part_categories"
    ).fetchall()
    known = {
        row["part_num"]: (int(row["category_id"] or 0), row["category_name"] or "")
        for row in rows
    }
    return {str(number): known.get(str(number), (0, "")) for number in part_nums}