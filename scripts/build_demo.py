"""Export the actual Flask UI to GitHub Pages, using an isolated, offline fixture.

Run from any directory: python scripts/build_demo.py [--base-path /BrickBuddy].
Only the generated _site directory is deployed; no application database is read.
"""
import argparse
from contextlib import ExitStack
from datetime import date, timedelta
import html
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
GATHERING = (1, 2)
PAGES = ("/", "/sets", "/pieces", "/inventaire", "/inventaire/verifier", "/manquantes", "/parametres")


def seed_database(db):
    # La démo repose sur deux sets réels (76428-1 et 75193-1) : inventaires,
    # sachets, figurines et notices viennent de docs/demo-data.json, les images
    # de docs/demo-images. Les quantités suivies et les prix restent illustratifs.
    fixture = json.loads((ROOT / "docs/demo-data.json").read_text(encoding="utf-8"))
    with db.database() as connection:
        for set_id, item in enumerate(fixture["sets"], start=1):
            connection.execute(
                """INSERT INTO sets (id, set_num, title, theme_name, year, in_collection,
                   in_gathering, set_image_url, created_at) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)""",
                (set_id, item["set_num"], item["title"], item["theme_name"], item["year"],
                 item["set_image_url"], f"2026-01-{set_id:02} 12:00:00"),
            )
            for index, part in enumerate(item["inventory"]):
                missing = min(part["quantity"], (index % 3) + 1) if index % 4 != 3 else 0
                connection.execute(
                    """INSERT INTO set_parts (set_id, part_num, part_name, color_id, color_name,
                       quantity, missing_quantity, image_url, item_type)
                       VALUES (:set_id, :part_num, :part_name, :color_id, :color_name,
                       :quantity, :missing_quantity, :image_url, :item_type)""",
                    dict(part, set_id=set_id, missing_quantity=missing),
                )
            for part in item["minifigs"]:
                connection.execute(
                    """INSERT INTO minifig_parts (set_id, fig_num, part_num, part_name, color_id,
                       color_name, quantity, missing_quantity, image_url)
                       VALUES (:set_id, :fig_num, :part_num, :part_name, :color_id,
                       :color_name, :quantity, :missing_quantity, :image_url)""",
                    dict(part, set_id=set_id, missing_quantity=0),
                )
            for bag in item["bags"]:
                connection.execute(
                    "INSERT INTO set_bags (set_num, bag_number, leftover, virtual, fetched_at) VALUES (?, ?, ?, ?, 1)",
                    (item["set_num"], bag["bag_number"], int(bag["leftover"]), int(bag["virtual"])),
                )
                for part in bag["parts"]:
                    connection.execute(
                        """INSERT INTO set_bag_parts (set_num, bag_number, part_num, color_id,
                           color_name, quantity, part_name)
                           VALUES (:set_num, :bag_number, :part_num, :color_id,
                           :color_name, :quantity, :part_name)""",
                        dict(bag, **part, set_num=item["set_num"]),
                    )
            for position, notice in enumerate(item["instructions"]):
                connection.execute(
                    """INSERT INTO set_instructions (id, set_num, filename, source_url,
                       display_title, source_position) VALUES (?, ?, ?, ?, ?, ?)""",
                    (f"demo-{item['set_num']}-{position}", item["set_num"],
                     notice["url"].rsplit("/", 1)[-1], notice["url"], notice["title"], position),
                )
        # A stock row for every demo reference also supplies reusable inventory cards.
        seen = set()
        for index, item in enumerate(fixture["sets"]):
            for part in item["inventory"]:
                key = (part["part_num"], part["color_id"])
                if key in seen:
                    continue
                seen.add(key)
                connection.execute(
                    """INSERT INTO stock_parts (part_num, part_name, color_id, color_name,
                       quantity, image_url, item_type) VALUES (:part_num, :part_name, :color_id,
                       :color_name, :quantity, :image_url, :item_type)""",
                    dict(part, quantity=1 + index % 4),
                )
                connection.execute(
                    "INSERT INTO part_prices (part_num, color_id, price_gbp, fetched_at) VALUES (?, ?, ?, 1)",
                    (part["part_num"], part["color_id"], round(0.06 + index % 8 * 0.11, 2)),
                )
        connection.execute("INSERT INTO app_settings VALUES ('SHOW_PRICES', '1')")
        connection.execute("UPDATE exchange_rate SET rate = 1.18, fetched_at = 1 WHERE id = 1")
        for index in range(12):
            connection.execute("INSERT INTO value_history VALUES (?, ?)",
                               ((date.today() - timedelta(days=(12 - index) * 7)).isoformat(), 95 + index * 6.4))
        for part_num in {part["part_num"] for item in fixture["sets"] for part in item["inventory"]}:
            connection.execute("INSERT OR IGNORE INTO part_categories VALUES (?, 1, 'Pièces de démonstration')",
                               (part_num,))


def rewrite_urls(markup, base_path):
    """Prefix only local HTML URL attributes (works on project Pages and localhost)."""
    def replace(match):
        attribute, quote, value = match.groups()
        value = html.unescape(value)
        parsed = urlsplit(value)
        if not value.startswith("/") or value.startswith("//"):
            return match[0]
        path = parsed.path
        if attribute == "href" and (path in PAGES or re.fullmatch(r"/sets/\d+(/notices)?", path)):
            path = path.rstrip("/") + "/"
        value = urlunsplit(("", "", base_path + path, parsed.query, parsed.fragment))
        return f'{attribute}={quote}{html.escape(value, quote=True)}{quote}'
    return re.sub(r'''\b(href|src|action|data-[\w-]*url)=(['"])(.*?)\2''', replace, markup)


def build(output, base_path):
    # La vitrine occupe la racine du site ; l'application générée vit sous /demo/.
    app_base = f"{base_path}/demo"
    # Never recursively remove a user-selected path. Generated files may be overwritten.
    if output == ROOT or ROOT.is_relative_to(output) or output.is_relative_to(ROOT / "data"):
        raise ValueError("Choose a dedicated output directory, not the repository or data directory.")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="brickbuddy-demo-") as temporary, ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {
            "DATABASE_PATH": str(Path(temporary) / "demo.db"),
            "IMAGE_CACHE_PATH": str(Path(temporary) / "images"),
            "SECRET_KEY": secrets.token_hex(32), "APP_PASSWORD": secrets.token_hex(24),
            "REBRICKABLE_API_KEY": "", "BRICKOWL_API_KEY": "", "SHOW_PRICES": "1",
            "EXTERNAL_REQUESTS_ENABLED": "false", "DOTENV_DISABLED": "1",
        }))
        # Also works with python-dotenv versions predating DOTENV_DISABLED.
        stack.enter_context(patch("dotenv.load_dotenv", return_value=False))
        stack.enter_context(patch("socket.create_connection", side_effect=RuntimeError("Demo build must stay offline")))
        stack.enter_context(patch("socket.socket.connect", side_effect=RuntimeError("Demo build must stay offline")))
        from app import app
        from brickbuddy import auth, db, set_gallery

        app.config.update(TESTING=True)
        seed_database(db)
        # No gallery lookup or background jobs, even if a future route starts one.
        stack.enter_context(patch.object(set_gallery, "fetch_official_images", return_value=[]))
        for module, name in (("brickbuddy.rates", "request_rate_refresh"),
                             ("brickbuddy.prices", "request_price_refresh")):
            stack.enter_context(patch(f"{module}.{name}", return_value=None))
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(authenticated=True, auth_version=auth.authentication_version(), csrf_token="demo-only")

        snapshots = {}
        def render(route):
            response = client.get(route)
            if response.status_code != 200:
                raise RuntimeError(f"Cannot export {route}: HTTP {response.status_code}")
            markup = response.get_data(as_text=True)
            # A token is not needed in a static demo, and no session cookie is exported.
            markup = re.sub(r'(<input\b[^>]*name="csrf_token"[^>]*value=")[^"]*', r'\1demo-only', markup)
            return rewrite_urls(markup, app_base)

        for route in PAGES:
            snapshots[route] = render(route)
        # A reusable missing-page superset lets the browser reveal newly missing
        # references, not just those missing at build time.
        with db.database() as connection:
            initial_missing = connection.execute("SELECT id, missing_quantity FROM set_parts").fetchall()
            connection.execute("UPDATE set_parts SET missing_quantity = quantity")
        snapshots["/manquantes:all"] = render("/manquantes")
        with db.database() as connection:
            connection.executemany("UPDATE set_parts SET missing_quantity = ? WHERE id = ?",
                                   [(row["missing_quantity"], row["id"]) for row in initial_missing])
        # Let Flask do the set filtering/aggregation, including colours and toggle URLs.
        for size in range(1, len(GATHERING)):
            for selection in itertools.combinations(GATHERING, size):
                key = "/pieces?" + urlencode([("set", set_id) for set_id in selection])
                snapshots[key] = render(key)
        with client.session_transaction() as session:
            session.pop("pieces_set_ids", None)
        with db.database() as connection:
            set_rows = [dict(row) for row in connection.execute("SELECT * FROM sets ORDER BY id")]
        for item in set_rows:
            set_id = item["id"]
            # L'alias « Construire » marche pour tout set suivi, collectionné
            # ou seulement recherchés : la démo le sert pour tous.
            snapshots[f"/sets/{set_id}/notices"] = render(f"/sets/{set_id}/notices")
            snapshots[f"/sets/{set_id}/notices/rechercher"] = render(
                f"/sets/{set_id}/notices/rechercher"
            )
            if item["in_collection"]:
                # La tuile mène à la fiche du set : la démo doit la servir.
                snapshots[f"/sets/{set_id}/pieces"] = render(f"/sets/{set_id}/pieces")
                snapshots[f"/sets/{set_id}"] = render(f"/sets/{set_id}")
            key = "/inventaire/verifier?" + urlencode({"set_num": item["set_num"]})
            snapshots[key] = render(key)

        with db.database() as connection:
            payload = {
                "sets": set_rows,
                "parts": [dict(row) for row in connection.execute("SELECT * FROM set_parts ORDER BY id")],
                "components": [dict(row) for row in connection.execute("SELECT * FROM minifig_parts ORDER BY id")],
                "stock": [dict(row) for row in connection.execute("SELECT * FROM stock_parts ORDER BY id")],
                "prices": [dict(row) for row in connection.execute("SELECT * FROM part_prices")],
                "pages": snapshots,
            }

    # Vitrine à la racine : aucun script applicatif, aucune donnée privée.
    for name in ("index.html", "site.css", "brickbuddy-logo.svg", "demo-pieces.svg"):
        source = ROOT / "docs" / name
        if source.exists():
            shutil.copy2(source, output / name)
    shutil.copytree(ROOT / "docs/screenshots", output / "screenshots", dirs_exist_ok=True)

    # Assets de l'application, sous /demo/ ; données et adaptateur hors de ce dossier.
    for folder in ("css", "js", "fonts"):
        shutil.copytree(ROOT / "static" / folder, output / "demo" / "static" / folder, dirs_exist_ok=True)
    shutil.copy2(ROOT / "static/favicon.svg", output / "demo" / "static/favicon.svg")
    # Les URL d'images sont réécrites avec la base de l'application (/demo/).
    shutil.copytree(ROOT / "docs/demo-images", output / "demo" / "assets" / "images", dirs_exist_ok=True)
    (output / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "scripts/demo_runtime.js", output / "assets" / "runtime.js")
    payload["base"] = app_base + "/"
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (output / "assets" / "data.js").write_text(f"window.BRICKBUDDY_DEMO={serialized};\n", encoding="utf-8")
    for route in (*PAGES,
                  *(f"/sets/{item['id']}/notices" for item in set_rows),
                  *(f"/sets/{item['id']}" for item in set_rows if item["in_collection"])):
        markup = snapshots[route]
        hooks = (f'<script src="{base_path}/assets/data.js" defer></script>\n'
                 f'  <script src="{base_path}/assets/runtime.js" defer></script>\n  ')
        markup = markup.replace('<script src=', hooks + '<script src=', 1)
        markup = markup.replace('data-page-results>', 'data-page-results><noscript><p class="notice-card">'
                                'Démo à données fictives : active JavaScript pour utiliser les filtres '
                                'et les actions locales.</p></noscript>', 1)
        target = output / "demo" / route.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(markup, encoding="utf-8")
    (output / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Exported vitrine + {len(snapshots)} Flask snapshots under demo/ to {output} (base: {base_path or '/'})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    parser.add_argument("--base-path", default="", help="Project Pages prefix, e.g. /BrickBuddy; empty locally")
    args = parser.parse_args()
    base_path = args.base_path.rstrip("/")
    if base_path and not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)+", base_path):
        parser.error("--base-path must be a URL path such as /BrickBuddy")
    build(args.output.resolve(), base_path)


if __name__ == "__main__":
    main()
