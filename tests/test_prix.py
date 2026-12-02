"""Prix des pièces.

Chaque test pilote l'app par son client de test, sur une base temporaire.
"""

from unittest.mock import patch
import csv
import io
import sqlite3
import time
import xml.etree.ElementTree as ET
from brickbuddy import brickowl
from brickbuddy import db
from brickbuddy import prices
from brickbuddy import rates
from brickbuddy import rebrickable
import app as legolist
import urllib.error
from testbase import FakeBrickOwlResponse
from testbase import ImmediateThread
from testbase import PRICE_HISTORY
from testbase import SilentThread
from testbase import SuiteTests

# Ces tests exercent les clients avec des réponses bouchonnées ; les sockets
# externes restent interdites par conftest.py même avec le coupe-circuit levé.
@patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true"})
class PrixTests(SuiteTests):
    def test_bricklink_and_brickowl_exports_aggregate_piece_quantities(self):
        self.add_set_and_part()
        with legolist.database() as connection:
            set_id = connection.execute("SELECT id FROM sets").fetchone()["id"]
        self.client.post(
            f"/sets/{set_id}/parts",
            data={"part_num": "3001", "color_id": "4", "color_name": "Rouge", "quantity": "2"},
        )

        bricklink = ET.fromstring(self.client.get("/export/bricklink.xml").data)
        item = bricklink.find("ITEM")
        self.assertEqual(item.findtext("ITEMID"), "3001")
        self.assertEqual(item.findtext("COLOR"), "4")
        self.assertEqual(item.findtext("MINQTY"), "5")

        brickowl_rows = list(csv.reader(io.StringIO(self.client.get("/export/brickowl.csv").data.decode("utf-8"))))
        self.assertEqual(brickowl_rows, [["ItemNo", "Color", "Qty"], ["3001", "4", "5"]])

    def test_set_price_targets_reads_inventory_boids_and_skips_fresh_prices(self):
        parts = [
            {"part_num": "3001", "color_id": 4, "brickowl_boid": "771344-81"},
            {"part_num": "3002", "color_id": 5, "brickowl_boid": ""},
            {"part_num": "3001", "color_id": 4, "brickowl_boid": "771344-81"},
        ]
        with patch.dict("os.environ", self.price_env):
            self.assertEqual(
                prices.set_price_targets(parts), [("3001", 4, "771344-81")]
            )
            self.record_price("3001", 4, 2, boid="771344-81")
            self.assertEqual(prices.set_price_targets(parts), [])

    def test_refresh_set_prices_remembers_boids_and_starts_targeted_run(self):
        parts = [{"part_num": "3001", "color_id": 4, "brickowl_boid": "771344-81"}]
        with patch.dict("os.environ", self.price_env), patch.object(
            prices.threading, "Thread", SilentThread
        ):
            self.assertEqual(prices.refresh_set_prices(parts), 1)
        with legolist.database() as connection:
            boid = connection.execute(
                "SELECT boid FROM part_boids WHERE part_num = ? AND color_id = ?",
                ("3001", 4),
            ).fetchone()["boid"]
        self.assertEqual(boid, "771344-81")

    def test_fetch_set_inventory_captures_brickowl_references(self):
        inventory_page = {
            "results": [
                {
                    "part": {
                        "part_num": "3001",
                        "name": "Brique 2 x 4",
                        "external_ids": {"BrickOwl": ["771344"]},
                    },
                    "color": {
                        "id": 4,
                        "name": "Rouge",
                        "external_ids": {"BrickOwl": {"ext_ids": [81]}},
                    },
                    "quantity": 2,
                },
                {
                    "part": {"part_num": "3002", "name": "Plaque"},
                    "color": {"id": 4, "name": "Rouge"},
                    "quantity": 1,
                },
            ],
            "next": None,
        }
        with patch.object(rebrickable, "fetch_set_info", return_value={"name": "Set"}):
            with patch.object(rebrickable, "rebrickable_get", return_value=inventory_page):
                _, parts = rebrickable.fetch_set_inventory("10312")

        by_num = {part["part_num"]: part for part in parts}
        self.assertEqual(by_num["3001"]["brickowl_boid"], "771344-81")
        self.assertEqual(by_num["3002"]["brickowl_boid"], "")

    def test_adding_a_set_caches_its_brickowl_references(self):
        imported_parts = [
            {
                "part_num": "3001",
                "part_name": "Brique 2 x 4",
                "color_id": 4,
                "color_name": "Rouge",
                "quantity": 3,
                "image_url": "",
                "brickowl_boid": "771344-81",
            }
        ]
        with patch.dict("os.environ", {"REBRICKABLE_API_KEY": "test-key"}):
            with patch.object(
    rebrickable,
    "fetch_set_inventory",
                return_value=(
                    {"name": "Set importé", "theme_id": 22, "set_img_url": "", "year": 2020},
                    imported_parts,
                ),
            ):
                with patch.object(rebrickable, "fetch_theme_name", return_value="Creator"):
                    with patch.object(
    rebrickable, "fetch_minifig_parts_for_set", return_value=[]
                    ):
                        self.client.post("/sets", data={"set_num": "10312", "return_to": "sets"})

        with legolist.database() as connection:
            row = connection.execute(
                "SELECT part_num, color_id, boid FROM part_boids"
            ).fetchone()
        self.assertEqual((row["part_num"], row["color_id"], row["boid"]), ("3001", 4, "771344-81"))

    def test_prices_are_hidden_without_the_option(self):
        self.own_a_part()
        page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b"stat-tile-price", page.data)
        self.assertNotIn(b"alloc-price", page.data)
        self.assertNotIn(b"stat-tile-note", page.data)

    def test_prices_need_both_the_option_and_the_key(self):
        self.assertFalse(prices.prices_enabled())
        with patch.dict(
            "os.environ", {"SHOW_PRICES": "true", "BRICKOWL_API_KEY": ""}, clear=False
        ):
            self.assertFalse(prices.prices_enabled())
        with patch.dict(
            "os.environ",
            {"SHOW_PRICES": "false", "BRICKOWL_API_KEY": "cle-brickowl"},
            clear=False,
        ):
            self.assertFalse(prices.prices_enabled())
        with patch.dict("os.environ", self.price_env, clear=False):
            self.assertTrue(prices.prices_enabled())

    def test_inventory_shows_unit_price_line_total_and_the_total_value(self):
        self.own_a_part()
        self.record_price("3001", 4, 2.0)
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            legolist.threading, "Thread", SilentThread
        ):
            page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        # 2,00 £ × 1,5 = 3,00 € l'unité, × 3 pièces = 9,00 €.
        self.assertIn(b"3,00 \xe2\x82\xac l\xe2\x80\x99unit\xc3\xa9", page.data)
        self.assertIn(b"<strong>9,00 \xe2\x82\xac</strong>", page.data)
        self.assertIn(b"stat-tile-price", page.data)
        self.assertIn(b"valeur estim\xc3\xa9e", page.data)
        self.assertIn(b"1 r\xc3\xa9f\xc3\xa9rence sur 1 avec un prix", page.data)

    def test_parts_without_a_known_price_show_nothing(self):
        self.own_a_part()
        self.record_price("3001", 4, 0)
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            legolist.threading, "Thread", SilentThread
        ):
            page = self.client.get("/inventaire")
        self.assertIn(b"stat-tile-price", page.data)
        self.assertIn(b"0,00 \xe2\x82\xac", page.data)
        self.assertNotIn(b"alloc-price", page.data)
        self.assertIn(b"0 r\xc3\xa9f\xc3\xa9rences sur 1 avec un prix", page.data)

    def test_price_refresh_runs_once_per_day_and_caches_the_price(self):
        self.own_a_part()
        calls = []

        def fake_brickowl_get(path, params=None):
            calls.append((path, dict(params or {})))
            return dict(PRICE_HISTORY)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")

        # La référence BrickOwl vient de Rebrickable : pièce 771344, couleur 81 (Rouge).
        self.assertEqual(calls, [("catalog/price_history", {"boid": "771344-81"})])
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT boid, price_gbp FROM part_prices WHERE part_num = '3001'"
            ).fetchone()
            state = connection.execute(
                "SELECT last_refresh_date, running_since FROM price_refresh_state WHERE id = 1"
            ).fetchone()
        self.assertEqual((row["boid"], row["price_gbp"]), ("771344-81", 0.42))
        self.assertEqual(state["last_refresh_date"], time.strftime("%Y-%m-%d"))
        self.assertEqual(state["running_since"], 0)

        calls.clear()
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")
        self.assertEqual(calls, [])

    def test_set_parts_use_the_brickowl_reference_published_by_rebrickable(self):
        self.own_a_part()
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3001', 4, '771344-81')"
            )
        calls = []

        def fake_brickowl_get(path, params=None):
            calls.append((path, dict(params or {})))
            return dict(PRICE_HISTORY)

        def no_rebrickable(path):
            raise AssertionError("La référence connue ne doit pas être redemandée.")

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(rebrickable, "rebrickable_get", no_rebrickable), patch.object(
            legolist.threading, "Thread", ImmediateThread
        ):
            self.client.get("/inventaire")
        self.assertEqual(calls, [("catalog/price_history", {"boid": "771344-81"})])
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT boid, price_gbp FROM part_prices WHERE part_num = '3001'"
            ).fetchone()
        self.assertEqual((row["boid"], row["price_gbp"]), ("771344-81", 0.42))

    def test_a_price_of_zero_is_not_reshown_and_not_reshasked(self):
        self.own_a_part()
        calls = []

        def fake_brickowl_get(path, params=None):
            calls.append((path, dict(params or {})))
            # Réponse relevée sur une référence rare : aucun prix chez les vendeurs.
            return dict(
                PRICE_HISTORY,
                current_average_all="0.00",
                current_average_new="0.00",
                current_average_used="0.00",
                current_min_all="0",
                current_total_lots_all="0",
            )

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")

        with legolist.database() as connection:
            row = connection.execute(
                "SELECT price_gbp, fetched_at FROM part_prices WHERE part_num = '3001'"
            ).fetchone()
            # Le relevé du jour est repoussé d'un mois : il ne sera pas redemandé.
            pending = prices.price_targets(connection)
        self.assertEqual(row["price_gbp"], 0)
        self.assertGreater(row["fetched_at"], time.time())
        self.assertEqual(pending, [])

    def test_price_refresh_survives_a_network_failure(self):
        self.own_a_part()
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3001', 4, '771344-81')"
            )

        def failing_brickowl_get(path, params=None):
            raise RuntimeError("Impossible de joindre BrickOwl. Vérifiez votre connexion.")

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", failing_brickowl_get
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        with legolist.database() as connection:
            stored = connection.execute("SELECT COUNT(*) AS n FROM part_prices").fetchone()["n"]
            state = connection.execute(
                "SELECT running_since FROM price_refresh_state WHERE id = 1"
            ).fetchone()
        self.assertEqual(stored, 0)
        self.assertEqual(state["running_since"], 0)

    def test_price_refresh_lock_blocks_a_second_worker(self):
        self.own_a_part()
        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET running_since = ? WHERE id = 1", (time.time(),)
            )
        calls = []
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", lambda path, params=None: calls.append(path)
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")
        self.assertEqual(calls, [])

    def test_one_run_refreshes_every_owned_reference(self):
        self.own_a_part()
        self.client.post("/stock", data={"part_num": "3004", "color_id": "1", "quantity": "2"})
        calls = []
        rebrickable_calls = []

        def fake_brickowl_get(path, params=None):
            calls.append((path, dict(params or {})))
            return dict(PRICE_HISTORY)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup(rebrickable_calls)
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")
        # Une seule course relève toutes les références possédées, sans plafond.
        self.assertEqual(
            calls,
            [
                ("catalog/price_history", {"boid": "771344-81"}),
                ("catalog/price_history", {"boid": "771344-39"}),
            ],
        )
        # La table des couleurs est commune : une seule demande pour toutes les pièces.
        self.assertEqual(sum(1 for _, path in rebrickable_calls if path.startswith("colors/")), 1)
        with legolist.database() as connection:
            self.assertEqual(prices.price_targets(connection), [])

    def test_price_refresh_stops_when_rebrickable_is_unreachable(self):
        """Sans clé Rebrickable, la relève s'arrête sans inventer un prix à 0."""
        self.own_a_part()

        def fake_brickowl_get(path, params=None):
            raise AssertionError("Aucun prix ne doit être demandé sans BOID.")

        def no_rebrickable(path):
            raise RuntimeError("Ajoutez REBRICKABLE_API_KEY dans le fichier .env.")

        with self.capture_logs() as logged:
            with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
            ), patch.object(rebrickable, "rebrickable_get", no_rebrickable), patch.object(
                legolist.threading, "Thread", ImmediateThread
            ):
                page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        with legolist.database() as connection:
            row = connection.execute("SELECT boid, price_gbp FROM part_prices").fetchone()
            state = connection.execute(
                "SELECT running_since FROM price_refresh_state WHERE id = 1"
            ).fetchone()
            # La référence reste en file : on ne sait pas si elle a un prix chez BrickOwl.
            pending = prices.price_targets(connection)
        self.assertIsNone(row)
        self.assertEqual(state["running_since"], 0)
        self.assertEqual(pending, [("3001", 4, "")])
        self.assertIn("REBRICKABLE_API_KEY", logged())

    def test_price_history_lookup_errors_are_recorded_as_priceless(self):
        self.own_a_part()
        self.name_part_color("Red")

        def fake_brickowl_get(path, params=None):
            if path == "catalog/price_history":
                raise LookupError("Référence inconnue chez BrickOwl.")
            return dict(PRICE_HISTORY)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT boid, price_gbp, fetched_at FROM part_prices"
            ).fetchone()
            targets = prices.price_targets(connection)
        self.assertEqual((row["boid"], row["price_gbp"]), ("771344-81", 0))
        self.assertGreater(row["fetched_at"], time.time())
        self.assertEqual(targets, [])

    def test_price_refresh_button_starts_a_refresh_after_the_daily_one(self):
        self.own_a_part()
        self.name_part_color("Red")
        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET last_refresh_date = ? WHERE id = 1",
                (time.strftime("%Y-%m-%d"),),
            )

        def fake_brickowl_get(path, params=None):
            if path == "catalog/price_history":
                return dict(PRICE_HISTORY)
            raise AssertionError("Seul le prix est demandé chez BrickOwl.")

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            page = self.client.post(
                "/parametres/prix/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
            self.assertEqual(page.status_code, 302)
            self.assertIn("/parametres", page.headers["Location"])
            # Le message de confirmation s'affiche sur les paramètres, après la redirection.
            settings_page = self.client.get("/parametres").get_data(as_text=True)
            self.assertIn("Relève des prix lancée", settings_page)
            # La relève forcée a relevé toutes les pièces : la couverture est à jour.
            self.assertIn("prix connu pour 1 référence sur 1", settings_page)
        with legolist.database() as connection:
            price = connection.execute(
                "SELECT price_gbp FROM part_prices WHERE part_num = '3001'"
            ).fetchone()
            state = connection.execute(
                "SELECT running_since FROM price_refresh_state WHERE id = 1"
            ).fetchone()
        # Le relevé forcé passe outre la date du jour et rend la main en fin de course.
        self.assertEqual(price["price_gbp"], 0.42)
        self.assertEqual(state["running_since"], 0)

    def test_price_refresh_button_reports_a_running_refresh(self):
        self.own_a_part()
        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET running_since = ? WHERE id = 1", (time.time(),)
            )
        started = []

        def fake_thread(target, **kwargs):
            started.append(target)
            return ImmediateThread(target=target, **kwargs)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            legolist.threading, "Thread", fake_thread
        ):
            page = self.client.post(
                "/parametres/prix/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        self.assertEqual(page.status_code, 302)
        self.assertEqual(started, [])
        self.assertIn("déjà en cours", self.client.get("/parametres").get_data(as_text=True))

    def test_the_price_button_lives_on_the_settings_page_only(self):
        self.own_a_part()
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            legolist.threading, "Thread", SilentThread
        ):
            inventory_page = self.client.get("/inventaire").get_data(as_text=True)
            settings_page = self.client.get("/parametres").get_data(as_text=True)
        self.assertNotIn("Rafraîchir les prix", inventory_page)
        self.assertIn("Rafraîchir les prix", settings_page)
        self.assertIn("prix connu pour 0 références sur 1", settings_page)

    def test_price_refresh_button_requires_the_form_token(self):
        self.own_a_part()
        with patch.dict("os.environ", self.price_env, clear=False):
            page = self.client.post("/parametres/prix/rafraichir", data={"csrf_token": "wrong"})
        self.assertEqual(page.status_code, 400)

    def test_price_refresh_button_without_the_api_key(self):
        self.own_a_part()
        started = []

        def fake_thread(target, **kwargs):
            started.append(target)
            return ImmediateThread(target=target, **kwargs)

        with patch.dict(
            "os.environ", {"SHOW_PRICES": "true", "BRICKOWL_API_KEY": ""}, clear=False
        ), patch.object(legolist.threading, "Thread", fake_thread):
            page = self.client.post(
                "/parametres/prix/rafraichir",
                data={"csrf_token": "test-csrf-token"},
                follow_redirects=True,
            )
        self.assertEqual(page.status_code, 200)
        self.assertEqual(started, [])
        self.assertIn("désactivé", page.get_data(as_text=True))

    def test_price_refresh_logs_its_run(self):
        self.own_a_part()
        self.name_part_color("Red")

        def fake_brickowl_get(path, params=None):
            if path == "catalog/price_history":
                return dict(PRICE_HISTORY)
            raise AssertionError("Seul le prix est demandé chez BrickOwl.")

        with self.capture_logs() as logged:
            with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", fake_brickowl_get
            ), patch.object(
    rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
            ), patch.object(legolist.threading, "Thread", ImmediateThread):
                self.client.get("/inventaire")
        self.assertIn("BrickOwl : relève de 1 références, commencée", logged())
        self.assertIn("relève terminée · 1 prix relevés, 0 références sans prix", logged())

    def test_priceless_references_do_not_starve_the_queue(self):
        """Les références sans prix sont mises de côté, les autres sont toutes relevées."""
        with legolist.database() as connection:
            for index in range(40):
                connection.execute(
                    """INSERT INTO stock_parts (part_num, part_name, color_id, color_name, quantity)
                       VALUES (?, ?, ?, ?, ?)""",
                    (f"3{index:03d}", f"Pièce {index}", 4, "Red", 1),
                )
        known = {f"3{index:03d}" for index in range(30)}

        def lookup_boid(part_num, color_id):
            return "771344-81" if part_num in known else ""

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
    brickowl, "brickowl_get", lambda path, params=None: dict(PRICE_HISTORY)
        ), patch.object(brickowl, "lookup_brickowl_boid", lookup_boid), patch.object(
            legolist.threading, "Thread", ImmediateThread
        ):
            page = self.client.get("/inventaire")
        self.assertEqual(page.status_code, 200)
        with legolist.database() as connection:
            priced = connection.execute(
                "SELECT COUNT(*) AS n FROM part_prices WHERE price_gbp > 0"
            ).fetchone()["n"]
            priceless = connection.execute(
                "SELECT COUNT(*) AS n FROM part_prices WHERE price_gbp = 0"
            ).fetchone()["n"]
            marked = connection.execute(
                "SELECT COUNT(*) AS n FROM part_boids WHERE boid = ''"
            ).fetchone()["n"]
            targets = prices.price_targets(connection)
        # Une seule course pour les 40 références : les 10 sans référence BrickOwl sont
        # marquées « connue sans référence », jamais redemandées, jamais payées en prix 0.
        self.assertEqual((priced, priceless), (30, 0))
        self.assertEqual(marked, 10)
        self.assertEqual(targets, [])

    def test_brickowl_requests_are_logged_without_the_api_key(self):
        def fake_urlopen(req, timeout=None):
            return FakeBrickOwlResponse(dict(PRICE_HISTORY))

        with self.capture_logs() as logged:
            with patch.dict("os.environ", {"BRICKOWL_API_KEY": "cle-test"}, clear=False), patch.object(
                legolist.urllib.request, "urlopen", fake_urlopen
            ):
                brickowl.brickowl_get("catalog/price_history", {"boid": "771344-81"})
        self.assertIn("BrickOwl : catalog/price_history boid=771344-81", logged())
        self.assertNotIn("cle-test", logged())

    def test_brickowl_requests_are_gated_and_authenticated(self):
        seen = []

        def fake_urlopen(req, timeout=None):
            seen.append(req.full_url)
            return FakeBrickOwlResponse({"status": "success", "data": {"price": 1.0}})

        with patch.dict("os.environ", {"BRICKOWL_API_KEY": "cle-test"}, clear=False), patch.object(
            legolist.urllib.request, "urlopen", fake_urlopen
        ):
            payload = brickowl.brickowl_get("catalog/price_history", {"boid": "3001-4"})
            brickowl.brickowl_get("catalog/price_history", {"boid": "3001-4"})
        self.assertEqual(payload["data"]["price"], 1.0)
        self.assertIn("api.brickowl.com/v1/catalog/price_history?", seen[0])
        self.assertIn("boid=3001-4", seen[0])
        self.assertIn("key=cle-test", seen[0])
        with legolist.database() as connection:
            gate = connection.execute(
                "SELECT next_request_at FROM brickowl_request_gate WHERE id = 1"
            ).fetchone()["next_request_at"]
        self.assertGreater(gate, time.time())

    def test_brickowl_errors_are_reported_in_french(self):
        with patch.dict("os.environ", {"BRICKOWL_API_KEY": ""}, clear=False):
            self.assertRaises(RuntimeError, brickowl.brickowl_get, "catalog/list")

        def http_error(code):
            def raiser(req, timeout=None):
                raise urllib.error.HTTPError(
                    "https://api.brickowl.com/v1/catalog/list", code, "Erreur", None, io.BytesIO(b"")
                )

            return raiser

        with patch.dict("os.environ", {"BRICKOWL_API_KEY": "cle-test"}, clear=False):
            with patch.object(legolist.urllib.request, "urlopen", http_error(404)):
                self.assertRaises(LookupError, brickowl.brickowl_get, "catalog/id_lookup")
            with patch.object(legolist.urllib.request, "urlopen", http_error(401)):
                with self.assertRaises(ValueError) as caught:
                    brickowl.brickowl_get("catalog/list")
                self.assertIn("clé BrickOwl", str(caught.exception))
            with patch.object(legolist.urllib.request, "urlopen", http_error(429)):
                with self.assertRaises(RuntimeError) as caught:
                    brickowl.brickowl_get("catalog/price_history", {"boid": "3001-4"})
                self.assertIn("dernière mise à jour", str(caught.exception))

    def test_brickowl_references_are_read_from_rebrickable(self):
        self.assertEqual(brickowl.brickowl_external_id({"BrickOwl": ["771344"]}, "BrickOwl"), "771344")
        self.assertEqual(brickowl.brickowl_external_id({"BrickOwl": {"ext_ids": [81]}}, "BrickOwl"), "81")
        self.assertEqual(brickowl.brickowl_external_id({"BrickOwl": {"ext_ids": [None, 38]}}, "BrickOwl"), "38")
        self.assertEqual(brickowl.brickowl_external_id({"BrickOwl": ["None"]}, "BrickOwl"), "")
        self.assertEqual(brickowl.brickowl_external_id({"BrickOwl": []}, "BrickOwl"), "")
        self.assertEqual(brickowl.brickowl_external_id({}, "BrickOwl"), "")
        self.assertEqual(brickowl.brickowl_external_id(None, "BrickOwl"), "")

    def test_color_table_maps_rebrickable_colors_to_brickowl(self):
        calls = []
        with patch.object(rebrickable, "rebrickable_get", self.fake_rebrickable_lookup(calls)):
            mapping = brickowl.brickowl_color_ids()
        self.assertEqual((mapping[4], mapping[1]), (81, 39))
        self.assertTrue(calls)
        # La table est gardée en mémoire : elle n'est pas redemandée à chaque pièce.
        with patch.object(rebrickable, "rebrickable_get", self.fake_rebrickable_lookup(calls)):
            calls.clear()
            self.assertEqual(brickowl.brickowl_color_ids()[4], 81)
        self.assertEqual(calls, [])

    def test_brickowl_price_parsing_is_tolerant(self):
        self.assertEqual(brickowl.extract_brickowl_price(dict(PRICE_HISTORY)), 0.42)
        self.assertEqual(brickowl.extract_brickowl_price({"data": dict(PRICE_HISTORY)}), 0.42)
        self.assertEqual(brickowl.extract_brickowl_price({"data": {"current_average_new": "2.50"}}), 2.5)
        self.assertEqual(brickowl.extract_brickowl_price({"data": {"current_min_all": 1.1567}}), 1.157)
        self.assertIsNone(brickowl.extract_brickowl_price({"data": {"current_average_all": "0.00"}}))
        self.assertIsNone(brickowl.extract_brickowl_price({"data": {"2year_average_all": "0.03"}}))
        self.assertIsNone(brickowl.extract_brickowl_price({"data": {}}))
        self.assertIsNone(brickowl.extract_brickowl_price({"data": "pas un objet"}))

    def test_prices_are_converted_with_the_env_rate_and_shown_in_french(self):
        with patch.dict("os.environ", {"PRICE_GBP_EUR_RATE": "2"}, clear=False):
            self.assertEqual(prices.gbp_to_eur(2.5), 5.0)
        with patch.dict("os.environ", {"PRICE_GBP_EUR_RATE": "absurde"}, clear=False):
            self.assertEqual(
                prices.gbp_to_eur(1.0), round(1.0 * prices.DEFAULT_GBP_EUR_RATE, 2)
            )
        self.assertEqual(prices.price_eur(None), "")
        self.assertEqual(prices.price_eur(3.5), "3,50 €")
        self.assertEqual(prices.price_eur(1234.0), "1\u202f234 €")
        self.assertEqual(prices.price_eur(12345.6), "12\u202f346 €")

    def test_the_settings_gauge_reports_progress(self):
        self.own_a_part()
        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET running_since = ?, "
                "progress_done = 3, progress_total = 40 WHERE id = 1",
                (time.time(),),
            )
        with patch.dict("os.environ", self.price_env, clear=False):
            state = self.client.get("/parametres/prix/progression").get_json()
        self.assertEqual(state, {"running": True, "done": 3, "total": 40})

    def test_the_settings_gauge_is_hidden_between_refreshes(self):
        self.own_a_part()
        with patch.dict("os.environ", self.price_env, clear=False):
            idle = self.client.get("/parametres/prix/progression").get_json()
            hidden_page = self.client.get("/parametres").get_data(as_text=True)
        self.assertEqual(idle, {"running": False, "done": 0, "total": 0})
        self.assertIn("data-price-progress", hidden_page)
        self.assertIn("hidden", hidden_page.split("data-price-progress")[1].split(">")[0])

        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET running_since = ?, progress_done = 1, "
                "progress_total = 4 WHERE id = 1",
                (time.time(),),
            )
        with patch.dict("os.environ", self.price_env, clear=False):
            running_page = self.client.get("/parametres").get_data(as_text=True)
        gauge = running_page.split("data-price-progress")[1].split(">")[0]
        self.assertNotIn("hidden", gauge)
        self.assertIn('value="1"', running_page)
        self.assertIn('max="4"', running_page)

    def test_a_refresh_advances_the_gauge_piece_by_piece(self):
        self.own_a_part()
        self.client.post("/stock", data={"part_num": "3004", "color_id": "1", "quantity": "2"})
        with legolist.database() as connection:
            connection.executemany(
                "INSERT INTO part_boids (part_num, color_id, boid) VALUES (?, ?, ?)",
                [("3001", 4, "771344-81"), ("3004", 1, "771344-39")],
            )
        seen = []
        original = prices.save_price_progress

        def spy(done, total):
            seen.append((done, total))
            original(done, total)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            brickowl, "brickowl_get", lambda path, params=None: dict(PRICE_HISTORY)
        ), patch.object(prices, "save_price_progress", spy), patch.object(
            legolist.threading, "Thread", ImmediateThread
        ):
            self.client.get("/inventaire")
        # Le total est connu avant la première pièce, puis la jauge avance à chaque référence.
        self.assertEqual(seen, [(0, 2), (1, 2), (2, 2)])
        with legolist.database() as connection:
            state = connection.execute(
                "SELECT progress_done, progress_total, running_since FROM price_refresh_state"
            ).fetchone()
        self.assertEqual((state["progress_done"], state["progress_total"]), (2, 2))
        self.assertEqual(state["running_since"], 0)

    def test_price_refresh_is_skipped_without_the_option(self):
        self.own_a_part()
        calls = []
        with patch.object(
    brickowl, "brickowl_get", lambda path, params=None: calls.append(path)
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/inventaire")
        self.assertEqual(calls, [])

    def test_minifig_price_is_estimated_from_its_components(self):
        """Une figurine n'a pas de référence BrickOwl : son prix vient de ses composants connus."""
        set_id = self.create_collected_set()
        with legolist.database() as connection:
            connection.execute(
                """INSERT INTO set_parts
                   (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity, item_type)
                   VALUES (?, 'fig-000123', 'Figurine', 0, 'Figurine', 1, 0, 'minifig')""",
                (set_id,),
            )
            connection.executemany(
                """INSERT INTO minifig_parts
                   (set_id, fig_num, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                   VALUES (?, 'fig-000123', ?, 'Composant', 4, 'Red', ?, 0)""",
                [(set_id, "3001", 2), (set_id, "3002", 1)],
            )
        self.record_price("3001", 4, 0.5)
        self.record_price("3002", 4, 0.5)
        with patch.dict("os.environ", self.price_env, clear=False):
            with legolist.database() as connection:
                price_map = prices.load_price_map(connection)
                targets = prices.price_targets(connection)
            expected = round(1.5 * rates.current_rate(), 2)
        # 2 × 0,50 £ + 1 × 0,50 £ = 1,50 £ converti, sans requête supplémentaire.
        self.assertEqual(price_map[("fig-000123", 0)], expected)
        self.assertEqual(targets, [])  # la figurine n'entre pas dans la file BrickOwl

    def test_the_daily_price_refresh_starts_from_the_entry_page(self):
        """Ouvrir l'application suffit : la relève du jour ne dépend pas de l'inventaire."""
        self.own_a_part()
        self.name_part_color("Red")
        calls = []

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            brickowl, "brickowl_get",
            lambda path, params=None: (calls.append(dict(params or {})), dict(PRICE_HISTORY))[1],
        ), patch.object(
            rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(rates, "request_rate_refresh", lambda: None), patch.object(
            legolist.threading, "Thread", ImmediateThread
        ):
            page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(calls, [{"boid": "771344-81"}])
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT price_gbp FROM part_prices WHERE part_num = '3001'"
            ).fetchone()
            state = connection.execute(
                "SELECT last_refresh_date FROM price_refresh_state WHERE id = 1"
            ).fetchone()
        self.assertEqual(row["price_gbp"], 0.42)
        self.assertEqual(state["last_refresh_date"], time.strftime("%Y-%m-%d"))

    def test_the_button_only_releases_prices_that_are_missing_or_old(self):
        """Le bouton relance la file, sans redemander les prix encore à jour."""
        self.own_a_part()
        self.record_price("3001", 4, 0.5, boid="771344-81")  # relevé à l'instant
        self.client.post("/stock", data={"part_num": "3004", "color_id": "1", "quantity": "1"})
        self.record_price(
            "3004", 1, 0.2, boid="771344-39", fetched_at=time.time() - 2 * 24 * 3600
        )
        with legolist.database() as connection:
            connection.execute(
                "UPDATE price_refresh_state SET last_refresh_date = ? WHERE id = 1",
                (time.strftime("%Y-%m-%d"),),
            )
        calls = []

        def fake_brickowl_get(path, params=None):
            calls.append((path, dict(params or {})))
            return dict(PRICE_HISTORY)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            brickowl, "brickowl_get", fake_brickowl_get
        ), patch.object(
            rebrickable, "rebrickable_get", self.fake_rebrickable_lookup()
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.post(
                "/parametres/prix/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        # Seule la référence périmée a été redemandée.
        self.assertEqual(calls, [("catalog/price_history", {"boid": "771344-39"})])
        with legolist.database() as connection:
            prices_rows = {
                row["part_num"]: row["price_gbp"]
                for row in connection.execute("SELECT part_num, price_gbp FROM part_prices")
            }
        self.assertEqual(prices_rows["3001"], 0.5)
        self.assertEqual(prices_rows["3004"], 0.42)

    def test_one_failing_reference_does_not_stop_the_others(self):
        self.own_a_part()
        self.client.post("/stock", data={"part_num": "3004", "color_id": "1", "quantity": "2"})
        with legolist.database() as connection:
            connection.executemany(
                "INSERT INTO part_boids (part_num, color_id, boid) VALUES (?, ?, ?)",
                [("3001", 4, "771344-81"), ("3004", 1, "771344-39")],
            )

        def fake_brickowl_get(path, params=None):
            if (params or {}).get("boid") == "771344-81":
                raise RuntimeError("BrickOwl a répondu avec l'erreur 500.")
            return dict(PRICE_HISTORY)

        with self.capture_logs() as logged:
            with patch.dict("os.environ", self.price_env, clear=False), patch.object(
                brickowl, "brickowl_get", fake_brickowl_get
            ), patch.object(legolist.threading, "Thread", ImmediateThread):
                self.client.get("/inventaire")
        with legolist.database() as connection:
            priced = {
                row["part_num"]
                for row in connection.execute(
                    "SELECT part_num FROM part_prices WHERE price_gbp > 0"
                ).fetchall()
            }
        # La référence fautive est sautée, la suivante est bien relevée.
        self.assertEqual(priced, {"3004"})
        self.assertIn("référence 1/2 ignorée", logged())

    def test_brickowl_reference_refresh_does_not_hold_a_write_lock(self):
        """Les références de tous les sets sont cherchées sans bloquer le portique.

        Chaque requête Rebrickable prend le verrou d'écriture pour son portique :
        écrire en base entre deux sets faisait mourir la relève sur
        « database is locked ».
        """
        with legolist.database() as connection:
            for set_num in ("1000-1", "2000-1"):
                connection.execute(
                    """INSERT INTO sets (set_num, title, in_collection, in_gathering)
                       VALUES (?, ?, 1, 0)""",
                    (set_num, f"Set {set_num}"),
                )
                connection.execute(
                    """INSERT INTO set_parts
                       (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                       VALUES ((SELECT id FROM sets WHERE set_num = ?), ?, 'Pièce', 4, 'Red', 1, 0)""",
                    (set_num, f"30{set_num[0]}1"),
                )

        def fake_fetch_set_boids(set_num):
            # Mime le portique de Rebrickable : une autre connexion écrit en base.
            connection = sqlite3.connect(db.DATABASE_PATH)
            try:
                connection.execute("PRAGMA busy_timeout = 100")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "UPDATE rebrickable_request_gate SET next_request_at = next_request_at + 1"
                )
                connection.commit()
            finally:
                connection.close()
            return {(f"30{set_num[0]}1", 4): f"771344-8{set_num[0]}"}, 1

        with patch.object(brickowl, "fetch_set_boids", fake_fetch_set_boids):
            with legolist.database() as connection:
                prices.refresh_known_boids(connection)
        with legolist.database() as connection:
            stored = connection.execute("SELECT COUNT(*) AS n FROM part_boids").fetchone()["n"]
        self.assertEqual(stored, 2)

    @patch.object(rates, "rate_payload", lambda: {})
    def test_black_parts_and_nested_rebrickable_boids_are_resolved_while_minifigs_are_skipped(self):
        """La couleur 0 (Black) reçoit son prix, et les figurines ne font plus avorter la relève."""
        set_id = self.create_collected_set("75193")
        self.insert_set_part(set_id, "3001", color_id=0, quantity=2, missing_quantity=0, color_name="Black")
        with legolist.database() as connection:
            for index in range(6):
                connection.execute(
                    """INSERT INTO set_parts
                       (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity, item_type)
                       VALUES (?, ?, ?, 0, 'Figurine', 1, 0, 'minifig')""",
                    (set_id, f"fig-000{index}", f"Figurine {index}"),
                )

        def fake_rebrickable_get(path):
            if path.startswith("colors/"):
                return {
                    "results": [
                        {"id": 0, "name": "Black", "external_ids": {"BrickOwl": {"ext_ids": [38]}}},
                        {"id": 4, "name": "Red", "external_ids": {"BrickOwl": {"ext_ids": [81]}}},
                    ],
                    "next": None,
                }
            if path.startswith("sets/75193-1/parts/"):
                return {
                    "results": [
                        {
                            "part": {"part_num": "3001", "external_ids": {"BrickOwl": ["771344"]}},
                            "color": {"id": 0, "external_ids": {"BrickOwl": {"ext_ids": [38]}}},
                            "is_spare": False,
                        },
                        {
                            "part": {"part_num": "3002", "external_ids": {"BrickOwl": ["771345"]}},
                            "color": {"id": 4, "external_ids": {"BrickOwl": {"ext_ids": [81]}}},
                            "is_spare": True,
                        },
                    ],
                    "next": None,
                }
            raise AssertionError(f"Requête Rebrickable inattendue : {path}")

        brickowl_calls = []

        def fake_brickowl_get(path, params=None):
            brickowl_calls.append((path, dict(params or {})))
            return dict(PRICE_HISTORY)

        color_id_snapshot = {}
        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            rebrickable, "rebrickable_get", fake_rebrickable_get
        ), patch.object(brickowl, "brickowl_get", fake_brickowl_get), patch.object(
            legolist.threading, "Thread", ImmediateThread
        ):
            self.client.get("/")
            color_id_snapshot.update(brickowl.brickowl_color_ids())
            settings_page = self.client.get("/parametres").get_data(as_text=True)

        self.assertEqual(color_id_snapshot.get(0), 38)
        self.assertEqual(brickowl_calls, [("catalog/price_history", {"boid": "771344-38"})])
        with legolist.database() as connection:
            price = connection.execute(
                "SELECT boid, price_gbp FROM part_prices WHERE part_num = '3001' AND color_id = 0"
            ).fetchone()
            self.assertEqual(prices.price_targets(connection), [])
        self.assertEqual((price["boid"], price["price_gbp"]), ("771344-38", 0.42))
        self.assertIn("prix connu pour 1 référence sur 1", settings_page)

    def test_a_recent_price_is_not_refetched(self):
        """Un prix relevé il y a moins de 24 h sort de la file : pas de requête inutile."""
        self.own_a_part()
        self.record_price(
            "3001", 4, 0.25, boid="771344-81", fetched_at=time.time() - 60 * 60
        )
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3001', 4, '771344-81')"
            )
            targets = prices.price_targets(connection)
        self.assertEqual(targets, [])

    @patch.object(rates, "rate_payload", lambda: {})
    def test_interrupted_refresh_does_not_mark_the_day_as_done(self):
        """Si la relève s'interrompt sur erreur réseau, le jour n'est pas marqué terminé."""
        with legolist.database() as connection:
            for index in range(6):
                connection.execute(
                    """INSERT INTO stock_parts (part_num, part_name, color_id, color_name, quantity)
                       VALUES (?, ?, 4, 'Red', 1)""",
                    (f"3{index:03d}", f"Pièce {index}"),
                )
                connection.execute(
                    "INSERT INTO part_boids (part_num, color_id, boid) VALUES (?, 4, ?)",
                    (f"3{index:03d}", f"77134{index}-81"),
                )

        def failing_brickowl_get(path, params=None):
            raise RuntimeError("BrickOwl indisponible")

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            brickowl, "brickowl_get", failing_brickowl_get
        ), patch.object(legolist.threading, "Thread", ImmediateThread):
            self.client.get("/")

        with legolist.database() as connection:
            state = connection.execute(
                "SELECT last_refresh_date, running_since FROM price_refresh_state WHERE id = 1"
            ).fetchone()
        self.assertEqual(state["last_refresh_date"], "")
        self.assertEqual(state["running_since"], 0)

    def test_black_boid_migration_cleans_poisoned_entries_once(self):
        """La migration purge les anciens marqueurs vides de couleur 0 une seule fois."""
        with legolist.database() as connection:
            connection.execute("UPDATE price_refresh_state SET black_boids_migrated = 0 WHERE id = 1")
            connection.execute("INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3001', 0, '')")
            connection.execute("INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3002', 4, '')")
            connection.execute(
                "INSERT INTO part_prices (part_num, color_id, boid, price_gbp, fetched_at) VALUES ('3001', 0, '', 0, 9999999999)"
            )
        legolist.initialize_database()
        with legolist.database() as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM part_boids WHERE part_num = '3001' AND color_id = 0"
                ).fetchone()
            )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT 1 FROM part_boids WHERE part_num = '3002' AND color_id = 4"
                ).fetchone()
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM part_prices WHERE part_num = '3001' AND color_id = 0"
                ).fetchone()
            )
            # Une fois migré, un futur marqueur vide légitime sur la couleur 0 est conservé.
            connection.execute("INSERT INTO part_boids (part_num, color_id, boid) VALUES ('3003', 0, '')")
        legolist.initialize_database()
        with legolist.database() as connection:
            self.assertIsNotNone(
                connection.execute(
                    "SELECT 1 FROM part_boids WHERE part_num = '3003' AND color_id = 0"
                ).fetchone()
            )

    def test_settings_count_ignores_minifigs_and_counts_gathering_references(self):
        set_id = self.create_collected_set()
        self.insert_set_part(set_id, "3001", color_id=0, quantity=1, missing_quantity=0, color_name="Black")
        self.insert_set_part(set_id, "fig-0001", color_id=0, quantity=1, missing_quantity=0,
                             part_name="Figurine", color_name="Figurine")
        with legolist.database() as connection:
            connection.execute(
                "UPDATE set_parts SET item_type = 'minifig' WHERE part_num = 'fig-0001'"
            )
            self.assertEqual(prices.priceable_references(connection), 1)
        # Un set en recherche compte aussi, même si aucune pièce n'est encore trouvée.
        gathering_id = self.create_gathering_set()
        self.insert_set_part(gathering_id, "3002", color_id=4, quantity=1, missing_quantity=1)
        with legolist.database() as connection:
            self.assertEqual(prices.priceable_references(connection), 2)
        with patch.dict("os.environ", self.price_env, clear=False):
            page = self.client.get("/parametres").get_data(as_text=True)
        self.assertIn("sur 2.", page)
