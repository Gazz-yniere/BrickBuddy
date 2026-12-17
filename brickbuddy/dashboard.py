"""Accueil : un résumé de toute la collection, en une seule lecture."""
from . import categories
from . import colors
from . import db
from . import inventory
from . import prices
from collections import Counter
import time


def collection_summary():
    """Compteurs de la collection, pour les cartes de l'écran d'accueil."""
    with db.database() as connection:
        counts = connection.execute(
            """
            SELECT (SELECT COUNT(*) FROM sets WHERE in_collection = 1) AS owned_sets,
                   (SELECT COUNT(DISTINCT set_num) FROM sets WHERE in_collection = 1) AS owned_numbers,
                   (SELECT COUNT(DISTINCT theme_name) FROM sets
                    WHERE in_collection = 1 AND theme_name != 'Thème non renseigné') AS themes,
                   (SELECT COUNT(*) FROM sets WHERE in_gathering = 1) AS gathering_sets,
                   (SELECT COALESCE(SUM(p.missing_quantity), 0) FROM set_parts p
                    JOIN sets s ON s.id = p.set_id WHERE s.in_gathering = 1) AS to_gather,
                   (SELECT COALESCE(SUM(p.missing_quantity), 0) FROM set_parts p
                    JOIN sets s ON s.id = p.set_id WHERE s.in_collection = 1) AS to_buy,
                   (SELECT COUNT(DISTINCT p.part_num) FROM set_parts p
                    JOIN sets s ON s.id = p.set_id
                    WHERE s.in_collection = 1 AND p.missing_quantity > 0) AS to_buy_refs,
                   (SELECT COUNT(*) FROM set_instructions) AS instructions,
                   (SELECT COUNT(DISTINCT mp.fig_num) FROM minifig_parts mp
                    JOIN sets s ON s.id = mp.set_id WHERE s.in_collection = 1) AS minifigs,
                   (SELECT COALESCE(SUM(quantity), 0) FROM stock_parts) AS stock_pieces,
                   (SELECT COUNT(*) FROM stock_parts) AS stock_refs,
                   (SELECT COUNT(DISTINCT b.set_num) FROM set_bags b
                     JOIN sets s ON s.set_num = b.set_num AND s.in_collection = 1) AS bag_sets,
                   (SELECT COUNT(*) FROM set_bags b
                     JOIN sets s ON s.set_num = b.set_num AND s.in_collection = 1) AS bags,
                   (SELECT COALESCE(SUM(bp.quantity), 0) FROM set_bag_parts bp
                     JOIN sets s ON s.set_num = bp.set_num AND s.in_collection = 1) AS bag_pieces
            """
        ).fetchone()
        owned = inventory.get_owned_parts(connection)

    priced = [part["line_total"] for part in owned.values() if part["line_total"]]
    color_totals = Counter()
    for part in owned.values():
        label = colors.color_group_label(part["color_name"]) or "Sans couleur"
        color_totals[label] += part["total"]
    color_distribution = [
        {"name": name, "count": count}
        for name, count in color_totals.most_common(5)
    ]
    return {
        "sets": {
            "copies": counts["owned_sets"],
            "numbers": counts["owned_numbers"],
            "themes": counts["themes"],
        },
        "gathering": {"sets": counts["gathering_sets"], "pieces": counts["to_gather"]},
        "inventory": {
            "references": len(owned),
            "pieces": sum(part["total"] for part in owned.values()),
            "stock_pieces": counts["stock_pieces"],
            "stock_refs": counts["stock_refs"],
            "colors": color_distribution,
            "colors_tracked": len(color_totals),
        },
        "bags": {
            "sets": counts["bag_sets"],
            "bags": counts["bags"],
            "pieces": counts["bag_pieces"],
        },
        "missing": {"pieces": counts["to_buy"], "references": counts["to_buy_refs"]},
        "building": {"instructions": counts["instructions"], "minifigs": counts["minifigs"]},
        "value": {
            "total": round(sum(priced), 2),
            "priced_parts": len(priced),
        }
        if prices.prices_enabled()
        else None,
    }


def _pct(part, total):
    """Pourcentage entier borné, avec 0 % quand il n'y a rien à mesurer."""
    return round(100 * part / total) if total else 0


def _shares(values):
    """Pourcentages entiers qui totalisent 100, 0 partout si rien n'est mesuré."""
    total = sum(values)
    if not total:
        return [0 for _ in values]
    exact = [100 * value / total for value in values]
    parts = [int(value) for value in exact]
    missing = 100 - sum(parts)
    order = sorted(
        range(len(values)),
        key=lambda index: (exact[index] - parts[index], values[index]),
        reverse=True,
    )
    for index in order[:missing]:
        parts[index] += 1
    return parts


def sparkline_points(values, width=120, height=30):
    """Points SVG d'une courbe de valeur ; ligne plate avec un seul point."""
    amounts = [float(value) for value in values]
    if not amounts:
        return ""
    if len(amounts) == 1:
        return f"0,{height} {width},{height}"
    low, high = min(amounts), max(amounts)
    span = high - low or 1
    step = width / (len(amounts) - 1)
    return " ".join(
        f"{round(index * step)},{round(height - (amount - low) * height / span)}"
        for index, amount in enumerate(amounts)
    )


def sparkline_area(values, width=120, height=30):
    """Points du remplissage sous la courbe de valeur, pour une surface SVG."""
    points = sparkline_points(values, width, height)
    return f"{points} {width},{height} 0,{height}" if points else ""


def format_count(value):
    """Nombre lisible avec des espaces comme séparateur de milliers."""
    return f"{int(value):,}".replace(",", " ")


def theme_slices(themes, limit=5):
    """Cinq parts de camembert au plus, les thèmes restants dans « Autres ».

    Chaque part porte son pourcentage arrondi et le seuil cumulé attendu par le
    dégradé CSS ; le dernier seuil vaut toujours 100 pour fermer le disque.
    """
    kept = limit - 1 if len(themes) > limit else limit
    items = list(themes[:kept])
    rest = themes[kept:]
    if rest:
        items.append({
            "name": "Autres",
            "count": sum(item["count"] for item in rest),
        })
    if not items:
        return []
    total = sum(item["count"] for item in items)
    if not total:
        return []
    slices = []
    running = 0
    for item in items:
        running += item["count"]
        slices.append({
            "name": item["name"],
            "count": item["count"],
            "pct": _pct(item["count"], total),
            "stop": round(100 * running / total),
        })
    slices[-1]["stop"] = 100
    return slices


def theme_donut(slices, limit=5):
    """Seuils du dégradé CSS, complétés pour garder cinq couleurs stables."""
    stops = [item["stop"] for item in slices[:limit]]
    while len(stops) < limit:
        stops.append(stops[-1] if stops else 0)
    return stops


def collection_visuals(summary):
    """Pourcentages des camemberts et jauges, dérivés du résumé existant."""
    owned_sets = summary["sets"]["copies"]
    gathering_sets = summary["gathering"]["sets"]
    sets_total = owned_sets + gathering_sets
    owned_pieces = summary["inventory"]["pieces"]
    to_buy = summary["missing"]["pieces"]
    to_gather = summary["gathering"]["pieces"]
    pieces_total = owned_pieces + to_buy + to_gather
    set_shares = _shares([owned_sets, gathering_sets])
    piece_shares = _shares([owned_pieces, to_gather, to_buy])
    return {
        "sets": {
            "owned": owned_sets, "gathering": gathering_sets, "total": sets_total,
            "owned_pct": set_shares[0],
            "gathering_pct": set_shares[1],
        },
        "pieces": {
            "owned": owned_pieces, "to_buy": to_buy, "to_gather": to_gather,
            "total": pieces_total,
            "owned_pct": piece_shares[0],
            "to_gather_pct": piece_shares[1],
            "to_buy_pct": piece_shares[2],
        },
        "themes": summary["sets"]["themes"],
        "instructions": summary["building"]["instructions"],
        "minifigs": summary["building"]["minifigs"],
    }


def record_value(summary):
    """Une valeur estimée par jour, au plus une écriture quotidienne."""
    value = summary.get("value")
    if not value or not value.get("total"):
        return
    with db.database() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO value_history (date, amount) VALUES (?, ?)",
            (time.strftime("%Y-%m-%d"), float(value["total"])),
        )


def value_points():
    """Les 30 derniers jours de valeur connue, du plus ancien au plus récent."""
    with db.database() as connection:
        rows = connection.execute(
            "SELECT date, amount FROM value_history ORDER BY date DESC LIMIT 30"
        ).fetchall()
    return [{"date": row["date"], "amount": row["amount"]} for row in reversed(rows)]


def _bar_segments(parts):
    """Géométrie et libellés des segments, sans déformer les parts trop étroites."""
    active = [part for part in parts if part["value"] > 0]
    total = sum(part["value"] for part in active)
    if not total:
        return []
    result = []
    consumed = 0
    previous = 0
    for index, part in enumerate(active):
        consumed += part["value"]
        boundary = 1000 if index == len(active) - 1 else round(1000 * consumed / total)
        width = boundary - previous
        percent = int(part["pct"])
        result.append({
            "name": part["name"], "x": previous, "width": width,
            "center": round((previous + width / 2) / 10, 2),
            "label": f"{percent} %" if percent >= 12 else "",
        })
        previous = boundary
    return result


def chart_data(summary, details, visuals, theme_slices):
    """Données des graphiques, sans chiffre inventé."""
    piece_labels = ["Possédées", "À réunir", "À acheter"]
    piece_values = [
        visuals["pieces"]["owned"],
        visuals["pieces"]["to_gather"],
        visuals["pieces"]["to_buy"],
    ]
    inventory = summary["inventory"]
    inventory_colors = inventory.get("colors", [])
    inventory_total = inventory["pieces"]
    inventory_max = max((item["count"] for item in inventory_colors), default=0)
    missing_refs = summary["missing"]["references"]
    missing_max = max((item["count"] for item in details["categories"]), default=0)
    return {
        "completion": {
            "complete": details["completion"]["complete"],
            "total": details["completion"]["total"],
        },
        "pieces": {
            "labels": piece_labels,
            "values": piece_values,
            "formatted": [format_count(value) for value in piece_values],
            # Les mêmes entiers que la légende HTML, calculés par _shares.
            "percents": [
                visuals["pieces"]["owned_pct"],
                visuals["pieces"]["to_gather_pct"],
                visuals["pieces"]["to_buy_pct"],
            ],
        },
        "gathering_segments": _bar_segments([
            {"name": "missing", "value": summary["gathering"]["pieces"],
             "pct": 100 - details["gathering_pct"]},
            {"name": "found", "value": details["gathering_found"],
             "pct": details["gathering_pct"]},
        ]),
        "themes": [
            {"name": item["name"], "count": item["count"]}
            for item in theme_slices
        ],
        "gathering": [
            {
                "title": item["title"],
                "set_num": item["set_num"],
                "pct": item["pct"],
                "remaining": item["remaining"],
            }
            for item in details["gathering"][:3]
        ],
        "gathering_card": {
            "found": details["gathering_found"],
            "remaining": summary["gathering"]["pieces"],
            "found_pct": details["gathering_pct"],
        },
        "inventory_card": [
            {
                "name": item["name"],
                "count": item["count"],
                "pct": _pct(item["count"], inventory_total),
                "bar_pct": _pct(item["count"], inventory_max),
            }
            for item in inventory_colors
        ],
        "missing_card": [
            {
                "name": item["name"],
                "count": item["count"],
                "pct": _pct(item["count"], missing_refs),
                "bar_pct": _pct(item["count"], missing_max),
            }
            for item in details["categories"]
        ],
        "build_card": {
            "pct": details["notice_pct"],
            "instructions": summary["building"]["instructions"],
            "sets": summary["sets"]["numbers"],
        },
    }


def collection_details(connection):
    """Données des quatre panneaux de l'accueil, sans nouvelle écriture."""
    completion = connection.execute(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN missing = 0 THEN 1 ELSE 0 END), 0) AS complete
        FROM (
            SELECT s.id, COALESCE(SUM(p.missing_quantity), 0) AS missing
            FROM sets s LEFT JOIN set_parts p ON p.set_id = s.id
            WHERE s.in_collection = 1 GROUP BY s.id
        )
        """
    ).fetchone()
    total = int(completion["total"] or 0)
    complete = int(completion["complete"] or 0)
    themes = [
        {"name": row["theme_name"] or "Autres", "count": int(row["n"])}
        for row in connection.execute(
            """
            SELECT theme_name, COUNT(*) AS n FROM sets
            WHERE in_collection = 1 GROUP BY theme_name ORDER BY n DESC, theme_name
            """
        ).fetchall()
    ]
    gathering_counts = connection.execute(
        """
        SELECT COALESCE(SUM(p.quantity), 0) AS total,
               COALESCE(SUM(p.missing_quantity), 0) AS remaining
        FROM set_parts p JOIN sets s ON s.id = p.set_id
        WHERE s.in_gathering = 1
        """
    ).fetchone()
    gathering_total = int(gathering_counts["total"] or 0)
    gathering_remaining = int(gathering_counts["remaining"] or 0)
    gathering_found = gathering_total - gathering_remaining
    gathering = []
    for row in connection.execute(
        """
        SELECT s.id, s.title, s.set_num,
               COALESCE(SUM(p.quantity), 0) AS total,
               COALESCE(SUM(p.missing_quantity), 0) AS remaining
        FROM sets s JOIN set_parts p ON p.set_id = s.id
        WHERE s.in_gathering = 1
        GROUP BY s.id ORDER BY remaining DESC, s.set_num LIMIT 5
        """
    ).fetchall():
        pieces = int(row["total"])
        remaining = int(row["remaining"])
        gathering.append({
            "id": row["id"], "title": row["title"], "set_num": row["set_num"],
            "total": pieces, "remaining": remaining,
            "pct": round(100 * (pieces - remaining) / pieces) if pieces else 0,
        })

    part_nums = [
        row["part_num"]
        for row in connection.execute(
            """
            SELECT DISTINCT p.part_num FROM set_parts p JOIN sets s ON s.id = p.set_id
            WHERE s.in_collection = 1 AND p.missing_quantity > 0
            """
        ).fetchall()
    ]
    names = categories.category_names(connection, part_nums)
    counts = Counter(names.values())
    category_distribution = [
        {"name": name, "count": count}
        for name, count in counts.most_common(5)
    ]
    notice_coverage = connection.execute(
        """
        SELECT COUNT(DISTINCT s.set_num) AS with_notice,
               (SELECT COUNT(DISTINCT set_num) FROM sets WHERE in_collection = 1) AS total
        FROM sets s JOIN set_instructions i ON i.set_num = s.set_num
        WHERE s.in_collection = 1
        """
    ).fetchone()
    with_notice = int(notice_coverage["with_notice"] or 0)
    notice_total = int(notice_coverage["total"] or 0)
    return {
        "completion": {
            "total": total, "complete": complete,
            "pct": round(100 * complete / total) if total else 0,
        },
        "themes": themes,
        "gathering": gathering,
        "categories": category_distribution,
        "gathering_found": gathering_found,
        "gathering_total": gathering_total,
        "gathering_pct": _pct(gathering_found, gathering_total),
        "with_notice": with_notice,
        "notice_pct": round(100 * with_notice / notice_total) if notice_total else 0,
    }
