"""Cache local des catégories de pièces Rebrickable, rempli au plus une fois par jour."""

from . import config
from . import rebrickable
import time

REFRESH_SECONDS = 24 * 3600
CHUNK = 1000


def ensure_categories(connection, part_nums):
    """Remplit le cache une fois par jour ; un échec réseau reste silencieux."""
    if not config.external_requests_enabled():
        return
    numbers = sorted({str(number) for number in part_nums if number})
    if not numbers:
        return
    state = connection.execute(
        "SELECT fetched_at FROM part_category_state WHERE id = 1"
    ).fetchone()
    if state and time.time() - (state["fetched_at"] or 0) < REFRESH_SECONDS:
        return
    try:
        categories_page = rebrickable.rebrickable_get("part_categories/?page_size=1000")
        names = {
            int(row["id"]): row.get("name") or ""
            for row in categories_page.get("results", [])
            if row.get("id")
        }
        rows = []
        for start in range(0, len(numbers), CHUNK):
            chunk = numbers[start : start + CHUNK]
            page = rebrickable.rebrickable_get(
                "parts/?part_nums=" + ",".join(chunk) + "&inc_part_details=1&page_size=1000"
            )
            for item in page.get("results", []):
                part_num = str(item.get("part_num") or "")
                category_id = int(item.get("part_cat_id") or 0)
                if part_num:
                    rows.append(
                        (part_num, category_id, names.get(category_id, "") or "Autres")
                    )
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
