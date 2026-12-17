"""API de la machine de tri : jeton dédié, lots de briques, catalogue, inconnues.

Aucun appel réseau : la machine est représentée par des requêtes JSON directes.
"""

from unittest.mock import patch
import base64
import app as legolist
from brickbuddy import settings
from testbase import SuiteTests

JETON = "jeton-machine-test"
PHOTO_JPEG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"faux-jpeg" * 8).decode("ascii")


class ApiTests(SuiteTests):
    def setUp(self):
        super().setUp()
        self.jeton_patcher = patch.dict("os.environ", {"BRICKBUDDY_API_TOKEN": JETON})
        self.jeton_patcher.start()
        self.addCleanup(self.jeton_patcher.stop)

    # --- helpers : la machine parle avec son jeton, jamais avec une session web

    def machine_get(self, path, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        headers["X-API-Key"] = JETON
        return self.client.get(path, headers=headers, **kwargs)

    def machine_post(self, path, payload, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        headers["X-API-Key"] = JETON
        return self.client.post(path, json=payload, headers=headers, **kwargs)

    def stock_quantity(self, part_num, color_id=4):
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT quantity FROM stock_parts WHERE part_num = ? AND color_id = ?",
                (part_num, color_id),
            ).fetchone()
        return row["quantity"] if row else 0

    # --- jeton : sans jeton configuré l'API est éteinte, sinon elle refuse tout le monde

    def test_api_is_off_without_a_token(self):
        with patch.dict("os.environ", {"BRICKBUDDY_API_TOKEN": ""}, clear=False):
            response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 503)
        self.assertIn("BRICKBUDDY_API_TOKEN", response.get_json()["error"])

    def test_health_answers_the_token_and_nothing_else(self):
        response = self.machine_get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})
        self.assertEqual(self.client.get("/api/v1/health").status_code, 401)
        self.assertEqual(
            self.client.get("/api/v1/health", headers={"X-API-Key": "faux"}).status_code,
            401,
        )

    def test_api_routes_never_need_a_web_session(self):
        # La machine n'a pas de cookie de connexion : une session vierge passe quand même.
        from brickbuddy.flask_app import app

        stranger = app.test_client()
        response = stranger.get("/api/v1/health", headers={"X-API-Key": JETON})
        self.assertEqual(response.status_code, 200)
        # Sans jeton, la même session vierge est refusée, pas renvoyée vers /login.
        self.assertEqual(stranger.get("/api/v1/health").status_code, 401)

    def test_api_answers_json_not_pages(self):
        for path in ("/api/v1/health", "/api/v1/catalog", "/api/v1/unknown"):
            response = self.machine_get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("application/json", response.content_type)

    # --- scan : le vrac reçoit les briques, un scan_id ne compte jamais deux fois

    def test_scan_adds_bricks_to_the_stock(self):
        response = self.machine_post(
            "/api/v1/scan",
            {
                "session": "tri-2026-12-15",
                "bricks": [
                    {"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 12},
                    {"scan_id": "b2", "part_num": "3069", "color_id": 1, "quantity": 3,
                     "part_name": "Tuile 1 x 2", "color_name": "Bleu"},
                ],
            },
        )
        payload = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["session"], "tri-2026-12-15")
        self.assertEqual(payload["counts"], {"added": 2, "updated": 0, "duplicate": 0, "unresolved": 0})
        self.assertEqual(payload["results"][0]["stock_quantity"], 12)
        self.assertEqual(self.stock_quantity("3001"), 12)
        self.assertEqual(self.stock_quantity("3069", color_id=1), 3)
        with legolist.database() as connection:
            logged = connection.execute("SELECT COUNT(*) AS n FROM api_scan_log").fetchone()["n"]
        self.assertEqual(logged, 2)

    def test_scan_is_idempotent_per_scan_id(self):
        brick = {"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 5}
        self.machine_post("/api/v1/scan", {"bricks": [brick]})
        response = self.machine_post("/api/v1/scan", {"bricks": [brick]})
        payload = response.get_json()
        self.assertEqual(payload["counts"]["duplicate"], 1)
        self.assertEqual(payload["results"][0]["status"], "duplicate")
        self.assertEqual(self.stock_quantity("3001"), 5)

    def test_scan_dry_run_writes_nothing(self):
        response = self.machine_post(
            "/api/v1/scan",
            {
                "dry_run": True,
                "bricks": [{"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 5}],
            },
        )
        payload = response.get_json()
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["counts"]["added"], 1)
        self.assertEqual(self.stock_quantity("3001"), 0)
        with legolist.database() as connection:
            logged = connection.execute("SELECT COUNT(*) AS n FROM api_scan_log").fetchone()["n"]
        self.assertEqual(logged, 0)

    def test_scan_accepts_a_part_never_seen_before(self):
        response = self.machine_post(
            "/api/v1/scan",
            {"bricks": [{"scan_id": "b1", "part_num": "99999", "color_id": 0, "quantity": 1}]},
        )
        self.assertEqual(response.get_json()["results"][0]["status"], "added")
        self.assertEqual(self.stock_quantity("99999", color_id=0), 1)

    def test_scan_rejects_a_batch_that_is_too_large(self):
        bricks = [
            {"scan_id": f"b{i}", "part_num": "3001", "color_id": 4, "quantity": 1}
            for i in range(501)
        ]
        response = self.machine_post("/api/v1/scan", {"bricks": bricks})
        self.assertEqual(response.status_code, 400)
        self.assertIn("500", response.get_json()["error"])

    def test_scan_reports_invalid_bricks_without_blocking_the_batch(self):
        response = self.machine_post(
            "/api/v1/scan",
            {
                "bricks": [
                    {"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 2},
                    {"scan_id": "b2", "color_id": 4, "quantity": 1},
                    {"scan_id": "b3", "part_num": "3001", "color_id": 4, "quantity": 0},
                    {"scan_id": "b4", "part_num": "3001", "color_id": "bleu", "quantity": 1},
                    {"part_num": "3001", "color_id": 4, "quantity": 1},
                ]
            },
        )
        payload = response.get_json()
        self.assertEqual(payload["counts"]["added"], 1)
        self.assertEqual(payload["counts"]["unresolved"], 4)
        reasons = {result["reason"] for result in payload["results"] if result["status"] == "unresolved"}
        self.assertIn("part_num manquant.", reasons)
        self.assertIn("Quantité invalide.", reasons)
        self.assertIn("Couleur invalide.", reasons)
        self.assertIn("scan_id manquant.", reasons)
        self.assertEqual(self.stock_quantity("3001"), 2)

    def test_scan_accumulates_between_calls(self):
        self.machine_post(
            "/api/v1/scan",
            {"bricks": [{"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 5}]},
        )
        response = self.machine_post(
            "/api/v1/scan",
            {"bricks": [{"scan_id": "b2", "part_num": "3001", "color_id": 4, "quantity": 3}]},
        )
        payload = response.get_json()
        self.assertEqual(payload["results"][0]["status"], "updated")
        self.assertEqual(payload["results"][0]["stock_quantity"], 8)
        self.assertEqual(self.stock_quantity("3001"), 8)

    def test_scan_never_logs_the_token(self):
        with self.capture_logs() as logged:
            self.machine_post(
                "/api/v1/scan",
                {"bricks": [{"scan_id": "b1", "part_num": "3001", "color_id": 4, "quantity": 1}]},
            )
        self.assertNotIn(JETON, logged())
        self.assertIn("API scan", logged())

    # --- catalogue : les références connues de l'application, catégorie comprise

    def test_catalog_lists_stock_and_set_parts_with_categories(self):
        self.add_stock_part("3001", color_id=4, quantity=5)
        set_id = self.add_set_and_part()  # 3001 rouge ×3 dans le set 10312
        self.insert_set_part(set_id, "3069", color_id=1, quantity=2, part_name="Tuile 1 x 2")
        with legolist.database() as connection:
            connection.execute(
                """
                INSERT INTO part_categories (part_num, category_id, category_name)
                VALUES ('3001', 9, 'Bricks')
                """
            )
        response = self.machine_get("/api/v1/catalog")
        parts = {(entry["part_num"], entry["color_id"]): entry for entry in response.get_json()["parts"]}
        self.assertEqual(response.status_code, 200)
        brick = parts[("3001", 4)]
        self.assertEqual(brick["stock_quantity"], 5)
        self.assertEqual(brick["sets_quantity"], 3)
        self.assertEqual(brick["category_id"], 9)
        self.assertEqual(brick["category_name"], "Bricks")
        tile = parts[("3069", 1)]
        self.assertEqual(tile["stock_quantity"], 0)
        self.assertEqual(tile["sets_quantity"], 2)

    # --- pièces non identifiées : déclaration, file, photo, résolution

    def test_unknown_queue_declare_list_and_resolve(self):
        response = self.machine_post(
            "/api/v1/unknown",
            {
                "scan_id": "b9",
                "part_guess": "3001 ?",
                "color_id": 4,
                "color_name": "Red",
                "quantity": 2,
                "dimensions_mm": "30.4 x 14.4",
                "notes": "brique usée",
                "photo_base64": PHOTO_JPEG,
            },
        )
        payload = response.get_json()
        self.assertEqual(response.status_code, 201)
        unknown_id = payload["id"]
        self.assertEqual(payload["status"], "open")
        self.assertEqual(payload["photo"], f"/api/v1/unknown/{unknown_id}/photo")
        # La photo est rangée à côté de la base, comme les autres données locales.
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT photo_path FROM api_unknown_parts WHERE id = ?", (unknown_id,)
            ).fetchone()
        self.assertTrue(row["photo_path"].endswith(f"unknown-{unknown_id}.jpg"))

        photo = self.machine_get(f"/api/v1/unknown/{unknown_id}/photo")
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo.content_type, "image/jpeg")
        self.assertTrue(photo.data.startswith(b"\xff\xd8\xff"))

        listing = self.machine_get("/api/v1/unknown").get_json()["parts"]
        self.assertEqual([entry["id"] for entry in listing], [unknown_id])
        self.assertEqual(listing[0]["dimensions_mm"], "30.4 x 14.4")

        resolved = self.machine_post(
            f"/api/v1/unknown/{unknown_id}/resolve",
            {"part_num": "3001", "color_id": 4, "part_name": "Brique 2 x 4", "quantity": 2},
        )
        body = resolved.get_json()
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(body["status"], "resolved")
        self.assertEqual(body["stock_quantity"], 2)
        self.assertEqual(self.stock_quantity("3001"), 2)
        # Résoudre deux fois la même pièce est un erreur : la file ne la retient plus.
        again = self.machine_post(
            f"/api/v1/unknown/{unknown_id}/resolve", {"part_num": "3001", "color_id": 4}
        )
        self.assertEqual(again.status_code, 404)
        self.assertEqual(self.machine_get("/api/v1/unknown").get_json()["parts"], [])
        resolved_listing = self.machine_get("/api/v1/unknown?status=resolved").get_json()["parts"]
        self.assertEqual(resolved_listing[0]["resolved_part_num"], "3001")
        self.assertEqual(resolved_listing[0]["resolved_color_id"], 4)

    def test_unknown_without_a_photo_has_no_photo_url(self):
        response = self.machine_post("/api/v1/unknown", {"part_guess": "quelque chose"})
        payload = response.get_json()
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(payload["photo"])
        missing = self.machine_get(f"/api/v1/unknown/{payload['id']}/photo")
        self.assertEqual(missing.status_code, 404)

    def test_unknown_declare_rejects_bad_photos_and_quantities(self):
        response = self.machine_post("/api/v1/unknown", {"photo_base64": "pas-du-base64!!"})
        self.assertEqual(response.status_code, 400)
        response = self.machine_post(
            "/api/v1/unknown", {"photo_base64": base64.b64encode(b"GIF89a....").decode("ascii")}
        )
        self.assertEqual(response.status_code, 400)
        response = self.machine_post("/api/v1/unknown", {"quantity": 0})
        self.assertEqual(response.status_code, 400)
        response = self.machine_post("/api/v1/unknown", {"color_id": -1})
        self.assertEqual(response.status_code, 400)

    def test_unknown_resolve_requires_a_reference(self):
        response = self.machine_post("/api/v1/unknown", {"part_guess": "x"})
        unknown_id = response.get_json()["id"]
        response = self.machine_post(f"/api/v1/unknown/{unknown_id}/resolve", {"color_id": 4})
        self.assertEqual(response.status_code, 400)
        response = self.machine_post("/api/v1/unknown/4242/resolve", {"part_num": "3001"})
        self.assertEqual(response.status_code, 404)

    # --- réglage : le jeton se saisit sur « Paramètres », jamais affiché ni journalisé

    def test_settings_page_saves_the_token_without_ever_showing_it(self):
        with self.capture_logs() as logged:
            self.client.post(
                "/parametres",
                data={
                    "csrf_token": "test-csrf-token",
                    "BRICKBUDDY_API_TOKEN": "jeton-depuis-la-page",
                },
            )
            page = self.client.get("/parametres").get_data(as_text=True)
        self.assertEqual(settings.setting("BRICKBUDDY_API_TOKEN"), "jeton-depuis-la-page")
        self.assertIn("Enregistré dans l'app", page)
        self.assertNotIn("jeton-depuis-la-page", page)
        self.assertNotIn("jeton-depuis-la-page", logged())
        # Le jeton enregistré dans la base prime sur le .env, y compris pour la machine.
        with patch.dict("os.environ", {"BRICKBUDDY_API_TOKEN": ""}, clear=False):
            response = self.client.get(
                "/api/v1/health", headers={"X-API-Key": "jeton-depuis-la-page"}
            )
        self.assertEqual(response.status_code, 200)
        # Un champ vide retire le jeton enregistré : l'API revient au .env, ici éteinte.
        self.client.post(
            "/parametres", data={"csrf_token": "test-csrf-token", "BRICKBUDDY_API_TOKEN": ""}
        )
        with patch.dict("os.environ", {"BRICKBUDDY_API_TOKEN": ""}, clear=False):
            self.assertEqual(self.client.get("/api/v1/health").status_code, 503)