"""Coupe-circuit réseau : aucune sortie ni parsing, caches locaux conservés."""
import io
import socket
from pathlib import Path
from unittest.mock import patch

import pytest

from testbase import SuiteTests
from brickbuddy import brickowl, categories, config, db, images, instructions, prices, rates, rebrickable, set_gallery
from brickbuddy.flask_app import app


@pytest.mark.parametrize("value, enabled", [
    (None, True), ("true", True), (" TRUE ", True), ("1", True),
    ("false", False), ("FALSE", False), ("0", False), ("", False),
])
def test_external_requests_flag(monkeypatch, value, enabled):
    if value is None:
        monkeypatch.delenv("EXTERNAL_REQUESTS_ENABLED", raising=False)
    else:
        monkeypatch.setenv("EXTERNAL_REQUESTS_ENABLED", value)
    assert config.external_requests_enabled() is enabled


@pytest.mark.parametrize("method", ["connect", "connect_ex"])
def test_socket_safety_net_blocks_external_connections(method):
    with socket.socket() as sock:
        with pytest.raises(AssertionError, match="réseau externe interdit"):
            getattr(sock, method)(("203.0.113.1", 443))


def test_socket_safety_net_blocks_external_dns():
    with pytest.raises(AssertionError, match="réseau externe interdit"):
        socket.create_connection(("example.com", 443))


def test_socket_safety_net_allows_localhost():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        with socket.create_connection(server.getsockname(), timeout=1):
            connection, _ = server.accept()
            connection.close()


class ExternalRequestsTests(SuiteTests):
    def test_test_session_defaults_to_offline(self):
        self.assertFalse(config.external_requests_enabled())

    def test_disabled_clients_skip_network_and_api_key_validation(self):
        with patch("urllib.request.urlopen") as urlopen, patch("urllib.request.build_opener") as opener:
            self.assertEqual(rebrickable.rebrickable_get("sets/10312-1/"), {})
            self.assertEqual(rebrickable.fetch_set_inventory("10312-1"), ({}, []))
            self.assertEqual(rebrickable.fetch_minifig_parts_for_set("10312-1"), [])
            self.assertEqual(brickowl.brickowl_get("catalog/price_history"), {})
            self.assertEqual(brickowl.fetch_set_boids("10312-1"), ({}, 0))
            self.assertEqual(rates.rate_payload(), {})
            self.assertEqual(set_gallery.fetch_official_images("10312-1"), [])
            self.assertIsNone(set_gallery.download_image("https://www.lego.com/image.jpg"))
            self.assertEqual(instructions.find_lego_instructions("10312-1"), [])
        urlopen.assert_not_called()
        opener.assert_not_called()

    def test_disabled_refreshes_do_not_start_threads_or_mutate_state(self):
        before = self.refresh_state()
        with patch("threading.Thread") as thread, patch.object(
            rates, "rate_payload"
        ) as payload, patch.object(brickowl, "brickowl_get") as fetch_price:
            self.assertFalse(rates.claim_rate_refresh(force=True))
            self.assertIsNone(rates.refresh_now())
            self.assertIsNone(rates.refresh_rate())
            self.assertFalse(prices.claim_price_refresh(force=True))
            self.assertEqual(prices.refresh_part_prices(), 0)
            prices.request_price_refresh()
            rates.request_rate_refresh()
            self.assertEqual(before, self.refresh_state())
        thread.assert_not_called()
        payload.assert_not_called()
        fetch_price.assert_not_called()

    def refresh_state(self):
        with db.database() as connection:
            return [
                tuple(connection.execute(f"SELECT * FROM {table}").fetchone())
                for table in ("exchange_rate", "price_refresh_state")
            ]

    def test_disabled_parser_does_not_process_notice_html(self):
        parser = instructions.LegoInstructionParser()
        with patch.object(instructions.HTMLParser, "feed") as feed:
            parser.feed('<a href="https://www.lego.com/cdn/product-assets/product.bi.core.pdf/123.pdf">PDF</a>')
        feed.assert_not_called()
        self.assertEqual(parser.instructions(), [])

    def test_disabled_category_refresh_preserves_cache_state(self):
        # Le socle bouche cette fonction : appeler l'implémentation réelle ici.
        self.categories_patcher.stop()
        try:
            with db.database() as connection, patch.object(rebrickable, "rebrickable_get") as fetch:
                categories.ensure_categories(connection, ["3001"])
                state = connection.execute("SELECT fetched_at FROM part_category_state WHERE id = 1").fetchone()
                self.assertFalse(state["fetched_at"])
            fetch.assert_not_called()
        finally:
            self.categories_patcher.start()

    def test_disabled_color_lookup_uses_even_stale_cache(self):
        with patch.dict(brickowl.BRICKOWL_COLOR_CACHE, {"ids": {4: 81}, "fetched_at": 0}):
            self.assertEqual(brickowl.brickowl_color_ids(), {4: 81})

    def test_disabled_image_download_serves_existing_cache_only(self):
        folder = Path(self.temp_dir.name) / "images"
        source = "https://cdn.rebrickable.com/media/parts/test.png"
        with patch.object(images, "IMAGE_CACHE_PATH", folder):
            with app.test_request_context("/"):
                route = images.local_image_url(source)
                app.process_response(app.response_class())
            with patch("urllib.request.urlopen") as fetch:
                self.assertEqual(self.client.get(route).status_code, 204)
                folder.mkdir()
                key = route.rsplit("/", 1)[-1]
                content = b"\x89PNG\r\n\x1a\nlocal image"
                (folder / f"{key}.png").write_bytes(content)
                with db.database() as connection:
                    connection.execute("UPDATE rebrickable_image_cache SET content_type = 'image/png'")
                response = self.client.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, content)
                response.close()
            fetch.assert_not_called()

    def test_disabled_notice_download_skips_but_uploaded_pdf_stays_readable(self):
        set_id = self.add_set_and_part()
        url = "https://www.lego.com/cdn/product-assets/product.bi.core.pdf/123.pdf"
        with patch("urllib.request.build_opener") as opener:
            response = self.client.post(
                f"/sets/{set_id}/notices/telecharger",
                data={"csrf_token": "test-csrf-token", "url": url},
                headers={"X-Requested-With": "XMLHttpRequest"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"saved": False, "disabled": True})
        opener.assert_not_called()
        pdf = b"%PDF-1.4 local notice"
        notice_id = instructions.save_instruction("10312-1", "local.pdf", io.BytesIO(pdf))
        response = self.client.get(f"/sets/{set_id}/notices/{notice_id}/pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, pdf)
        response.close()

    @patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true", "REBRICKABLE_API_KEY": "fake"})
    def test_enabled_flag_calls_mocked_client(self):
        with patch("urllib.request.urlopen") as fetch, patch("time.sleep"):
            fetch.return_value.__enter__.return_value.read.return_value = b'{"name": "Test"}'
            self.assertEqual(rebrickable.fetch_set_info("10312-1"), {"name": "Test"})
        fetch.assert_called_once()
