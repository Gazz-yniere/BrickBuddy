"""Vérification d'un set : répartition et suggestion de sets à démonter."""

import json
from unittest.mock import patch

from flask import template_rendered

import app as legolist
from brickbuddy import rebrickable, verify
from brickbuddy.flask_app import app
from testbase import SuiteTests


class VerificationTests(SuiteTests):
    def verified_page(self, set_num, **params):
        contexts = []

        def capture(_sender, template, context, **_extra):
            if template.name == "verify_set.html":
                contexts.append(context)

        with template_rendered.connected_to(capture, app), patch(
            "urllib.request.urlopen"
        ) as urlopen, patch("urllib.request.build_opener") as opener:
            response = self.client.get(
                "/inventaire/verifier", query_string={"set_num": set_num, **params}
            )
        self.assertEqual(response.status_code, 200)
        urlopen.assert_not_called()
        opener.assert_not_called()
        return response.get_data(as_text=True), contexts[-1]

    def variant_html(self, page, mode):
        """Le HTML d'une variante « avec / sans sets » du résultat."""
        start = page.index(f'<div class="verify-page" data-verify-mode="{mode}"')
        rest = page[start:]
        end = rest.find('<div class="verify-page"', 1)
        return rest if end == -1 else rest[:end]

    def test_offline_seaside_harbor_reference_with_or_without_suffix(self):
        target_id = self.create_collected_set("60422")
        donor_id = self.create_collected_set("76392")
        self.insert_set_part(target_id, "3001", quantity=5, missing_quantity=0)
        self.insert_set_part(donor_id, "3001", quantity=1, missing_quantity=0)
        with legolist.database() as connection:
            connection.execute(
                "UPDATE sets SET title = 'Seaside Harbor with Cargo Ship' WHERE id = ?", (target_id,)
            )
        with patch.object(rebrickable, "fetch_set_inventory") as fetch:
            for number in ("60422", "60422-1"):
                with self.subTest(set_num=number):
                    _, context = self.verified_page(number)
                    self.assertTrue(context["checked"])
                    self.assertEqual(context["set_num"], "60422-1")
                    self.assertEqual(context["set_info"]["name"], "Seaside Harbor with Cargo Ship")
                    self.assertEqual(context["summary"]["needed"], 5)
                    self.assertEqual(context["summary"]["from_sets"], 1)
                    self.assertEqual(context["summary"]["to_buy"], 4)
                    self.assertEqual([item["set_id"] for item in context["ranking"]], [donor_id])
            fetch.assert_not_called()

    def test_not_found_suggestions_list_up_to_five_local_inventories(self):
        for number in ("10006", "10005", "10004", "10003", "10002", "10001"):
            set_id = self.create_collected_set(number)
            self.insert_set_part(set_id, "3001", quantity=1)
        _, context = self.verified_page("99999")
        self.assertIn(
            "Essaie une référence disponible : 10001-1, 10002-1, 10003-1, 10004-1, 10005-1.",
            context["error"],
        )
        self.assertNotIn("10006-1", context["error"])

    def test_offline_verification_renders_full_analysis_from_local_inventory_without_api_key(self):
        target_id = self.create_collected_set("75957")
        donor_id = self.create_collected_set("76392")
        reserved_id = self.create_gathering_set("31145")
        self.insert_set_part(target_id, "3001", quantity=5, missing_quantity=0)
        self.insert_set_part(target_id, "3002", color_id=1, quantity=2, missing_quantity=2)
        self.insert_set_part(donor_id, "3001", quantity=4, missing_quantity=2)
        self.insert_set_part(donor_id, "3002", color_id=1, quantity=1, missing_quantity=0)
        self.insert_set_part(reserved_id, "3001", quantity=2, missing_quantity=1)
        self.add_stock_part("3001", quantity=1)
        self.record_price("3001", 4, 2)
        self.record_price("3002", 1, 4)
        with legolist.database() as connection:
            connection.execute(
                "UPDATE sets SET title = 'The Knight Bus', year = 2019, theme_name = 'Harry Potter' WHERE id = ?",
                (target_id,),
            )
        with patch.dict("os.environ", self.price_env), patch.object(
            rebrickable, "fetch_set_inventory"
        ) as fetch:
            page, context = self.verified_page("75957")
        fetch.assert_not_called()
        self.assertFalse(context["has_api_key"])
        self.assertTrue(context["checked"])
        self.assertIsNone(context["error"])
        self.assertEqual(context["set_num"], "75957-1")
        self.assertEqual(context["set_info"]["name"], "The Knight Bus")
        self.assertEqual(context["set_info"]["year"], 2019)
        self.assertEqual(context["summary"]["needed"], 7)
        self.assertEqual(context["summary"]["from_stock"], 1)
        self.assertEqual(context["summary"]["from_sets"], 4)
        self.assertEqual(context["summary"]["to_buy"], 2)
        self.assertFalse(context["summary"]["complete"])
        self.assertEqual(context["purchase"], {"references": 2, "priced_references": 2, "amount": 9.0})
        self.assertEqual([item["set_id"] for item in context["ranking"]], [donor_id])
        self.assertTrue(all(source["set_id"] != target_id for row in context["rows"] for source in row["sources"]))
        for marker in ("verify-donut", "verify-panel-origin", "verify-panel-ranking", "verify-bill", "verify-list"):
            self.assertIn(marker, page)

    def test_local_inventory_uses_fullest_single_copy_and_does_not_expand_minifigs_twice(self):
        first_id = self.create_collected_set("76392")
        self.insert_set_part(first_id, "3001", quantity=8, missing_quantity=8)
        with legolist.database() as connection:
            copy_id = connection.execute(
                "INSERT INTO sets (set_num, title, year, set_image_url, in_collection) VALUES (?, ?, ?, ?, 1)",
                ("76392-1", "Hogwarts Wizard's Chess", 2021, "https://cdn.rebrickable.com/76392.jpg"),
            ).lastrowid
        self.insert_set_part(copy_id, "3001", quantity=8, missing_quantity=0)
        self.insert_set_part(copy_id, "fig-123", color_id=0, quantity=2, missing_quantity=1)
        with legolist.database() as connection:
            connection.execute("UPDATE set_parts SET item_type = 'minifig' WHERE part_num = 'fig-123'")
            connection.execute(
                """INSERT INTO minifig_parts
                   (set_id, fig_num, part_num, part_name, color_id, color_name, quantity)
                   VALUES (?, 'fig-123', '3626', 'Tête', 14, 'Yellow', 2)""",
                (copy_id,),
            )
        info, parts = verify.set_inventory("76392-1")
        self.assertEqual(info["name"], "Hogwarts Wizard's Chess")
        self.assertEqual(info["year"], 2021)
        self.assertEqual(info["set_img_url"], "https://cdn.rebrickable.com/76392.jpg")
        self.assertEqual([(part["part_num"], part["quantity"]) for part in parts], [("3001", 8), ("fig-123", 2)])
        self.assertEqual(parts[1]["item_type"], "minifig")

    def test_offline_unknown_or_empty_local_inventory_lists_usable_local_references(self):
        known_id = self.create_collected_set("75957")
        self.insert_set_part(known_id, "3001", quantity=2)
        self.create_gathering_set("99998")
        for number in ("99999", "99998"):
            with self.subTest(set_num=number):
                page, context = self.verified_page(number)
                self.assertFalse(context["checked"])
                self.assertIn("Mode hors ligne", context["error"])
                self.assertIn(f"{number}-1", context["error"])
                self.assertIn("Essaie une référence disponible : 75957-1.", context["error"])
                self.assertNotIn("Configurez REBRICKABLE_API_KEY", page)
                self.assertNotIn('class="verify-result"', page)

    def test_offline_empty_database_explains_how_to_add_an_inventory(self):
        _, context = self.verified_page("75957")
        self.assertFalse(context["checked"])
        self.assertIn("Aucun set avec une liste de pièces", context["error"])
        self.assertIn("Importe d'abord un inventaire", context["error"])

    def test_offline_alphanumeric_local_reference_is_supported(self):
        set_id = self.create_gathering_set("run")
        self.insert_set_part(set_id, "3001", quantity=1, missing_quantity=1)
        _, context = self.verified_page("run")
        self.assertTrue(context["checked"])
        self.assertEqual(context["set_num"], "run-1")

    def test_target_copy_is_excluded_but_another_copy_can_donate(self):
        donor_id = self.create_collected_set("75957")
        self.insert_set_part(donor_id, "3001", quantity=3, missing_quantity=1)
        with legolist.database() as connection:
            target_id = connection.execute(
                "INSERT INTO sets (set_num, title, in_gathering) VALUES ('75957-1', 'À assembler', 1)"
            ).lastrowid
        self.insert_set_part(target_id, "3001", quantity=3, missing_quantity=0)
        _, context = self.verified_page("75957-1")
        self.assertEqual(context["existing_set_id"], target_id)
        self.assertEqual(context["summary"]["from_sets"], 2)
        self.assertEqual(context["summary"]["to_buy"], 1)
        self.assertEqual([item["set_id"] for item in context["ranking"]], [donor_id])
        self.assertEqual([item["set_id"] for item in context["rows"][0]["sources"]], [donor_id])

    def test_online_verification_keeps_api_source_and_also_excludes_target(self):
        target_id = self.create_collected_set("75957")
        donor_id = self.create_collected_set("76392")
        self.insert_set_part(target_id, "3001", quantity=5, missing_quantity=0)
        self.insert_set_part(donor_id, "3001", quantity=1, missing_quantity=0)
        parts = [{"part_num": "3001", "part_name": "Brique API", "color_id": 4, "quantity": 5}]
        with patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true", "REBRICKABLE_API_KEY": "fake"}), patch.object(
            rebrickable, "fetch_set_inventory", return_value=({"name": "Inventaire API"}, parts)
        ) as fetch:
            _, context = self.verified_page("75957")
        fetch.assert_called_once_with("75957-1")
        self.assertEqual(context["set_info"]["name"], "Inventaire API")
        self.assertEqual(context["summary"]["from_sets"], 1)
        self.assertEqual(context["summary"]["to_buy"], 4)
        self.assertEqual([item["set_id"] for item in context["ranking"]], [donor_id])

    def test_shares_split_stock_sets_and_missing(self):
        rows = [
            {"part_num": "3001", "color_id": 4, "needed": 4,
             "take": 1, "in_sets": 2, "to_buy": 1},
            {"part_num": "3002", "color_id": 0, "needed": 6,
             "take": 2, "in_sets": 0, "to_buy": 4},
        ]
        result = verify.shares(rows)
        self.assertEqual(result["needed"], 10)
        self.assertEqual(result["from_stock"], 3)
        self.assertEqual(result["from_sets"], 2)
        self.assertEqual(result["to_buy"], 5)
        self.assertEqual(result["owned_pct"], 50)
        self.assertEqual(result["stock_pct"], 30)
        self.assertEqual(result["sets_pct"], 20)
        self.assertEqual(result["missing_pct"], 50)
        self.assertFalse(result["complete"])

    def test_set_sources_only_use_found_parts_of_owned_sets(self):
        set_id = self.create_collected_set()
        gathering_id = self.create_gathering_set()
        with legolist.database() as connection:
            connection.execute(
                """INSERT INTO set_parts
                   (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                   VALUES (?, '3001', 'Brique', 0, 'Black', 4, 1)""",
                (set_id,),
            )
            connection.execute(
                """INSERT INTO set_parts
                   (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                   VALUES (?, '3001', 'Brique', 0, 'Black', 3, 0)""",
                (gathering_id,),
            )
            sources = verify.set_sources(connection, [("3001", 0)])
        self.assertEqual(len(sources[("3001", 0)]), 1)
        source = sources[("3001", 0)][0]
        self.assertEqual(source["qty"], 3)
        self.assertEqual(source["set_id"], set_id)
        self.assertGreaterEqual(source["size"], 1)

    def test_set_sources_handles_large_sets_above_sqlite_variable_limit(self):
        set_id = self.create_collected_set()
        with legolist.database() as connection:
            connection.execute(
                """INSERT INTO set_parts
                   (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                   VALUES (?, '3001', 'Brique', 4, 'Red', 2, 0)""",
                (set_id,),
            )
            keys = [(f"p{index}", 4) for index in range(600)] + [("3001", 4)]
            sources = verify.set_sources(connection, keys)
        self.assertEqual(sources[("3001", 4)][0]["qty"], 2)

    def test_rank_sets_prefers_the_set_covering_most_needs(self):
        rows = [
            {"part_num": "3001", "color_id": 4, "needed": 2,
             "take": 0, "in_sets": 0, "to_buy": 2},
            {"part_num": "3002", "color_id": 4, "needed": 1,
             "take": 0, "in_sets": 0, "to_buy": 1},
        ]
        sources = {
            ("3001", 4): [
                {"set_id": 1, "set_num": "100-1", "title": "A", "qty": 2, "size": 2},
                {"set_id": 2, "set_num": "200-1", "title": "B", "qty": 2, "size": 10},
            ],
            ("3002", 4): [
                {"set_id": 1, "set_num": "100-1", "title": "A", "qty": 1, "size": 2},
            ],
        }
        ranking = verify.rank_sets(rows, sources)
        self.assertEqual([item["set_id"] for item in ranking], [1])
        self.assertEqual(ranking[0]["pieces"], 3)
        self.assertEqual(ranking[0]["parts"][0]["part_num"], "3001")

    def test_rank_sets_never_reuses_a_set_and_stops_when_covered(self):
        rows = [{"part_num": "3001", "color_id": 4, "needed": 1,
                 "take": 0, "in_sets": 0, "to_buy": 1}]
        sources = {("3001", 4): [
            {"set_id": 1, "set_num": "100-1", "title": "A", "qty": 1, "size": 4},
        ]}
        ranking = verify.rank_sets(rows, sources)
        self.assertEqual(len(ranking), 1)
        self.assertEqual(verify.rank_sets([], sources), [])

    def test_rank_sets_considers_pieces_already_found_in_sets(self):
        """Une pièce déjà dans un set doit pouvoir justifier de le démonter."""
        rows = [{
            "part_num": "3001", "color_id": 4, "needed": 2,
            "take": 0, "in_sets": 2, "to_buy": 0,
        }]
        sources = {("3001", 4): [
            {"set_id": 1, "set_num": "100-1", "title": "A", "qty": 2, "size": 4},
        ]}
        ranking = verify.rank_sets(rows, sources)
        self.assertEqual(len(ranking), 1)
        self.assertEqual(ranking[0]["pieces"], 2)

    def test_parts_are_grouped_by_origin_with_sets_vrac_and_price_explained(self):
        target_id = self.create_collected_set("75957")
        donor_id = self.create_collected_set("76392")
        reserved_id = self.create_gathering_set("31145")
        self.insert_set_part(target_id, "3001", quantity=6, missing_quantity=0)
        self.insert_set_part(target_id, "3002", color_id=1, quantity=2, missing_quantity=0)
        self.insert_set_part(target_id, "3003", quantity=1, missing_quantity=0)
        self.insert_set_part(donor_id, "3001", quantity=4, missing_quantity=2)
        self.insert_set_part(donor_id, "3003", quantity=1, missing_quantity=0)
        self.insert_set_part(reserved_id, "3001", quantity=2, missing_quantity=1)
        self.add_stock_part("3001", quantity=1)
        self.record_price("3001", 4, 2)
        with patch.dict("os.environ", self.price_env):
            page, context = self.verified_page("75957")

        rows = {row["part_num"]: row for row in context["rows"]}
        mixed = rows["3001"]
        # 6 requises : 1 en vrac, 2 dans le set rangé, 1 dans le set à réunir, 2 à acheter.
        self.assertEqual((mixed["take"], mixed["in_sets"], mixed["to_buy"]), (1, 3, 2))
        self.assertEqual(
            [(holder["set_id"], holder["take"]) for holder in mixed["holders"]],
            [(donor_id, 2), (reserved_id, 1)],
        )
        self.assertFalse(mixed["holders"][1]["in_collection"])
        self.assertEqual(mixed["origin_count"], 3)
        self.assertEqual(mixed["unit_price"], 3.0)
        self.assertEqual(mixed["buy_amount"], 6.0)
        self.assertIsNone(rows["3002"]["unit_price"])
        self.assertEqual(rows["3003"]["holders"][0]["set_id"], donor_id)

        sections = {section["key"]: section for section in context["sections"]}
        self.assertEqual([section["key"] for section in context["sections"]], ["sets", "stock", "buy"])
        self.assertEqual({row["part_num"] for row in sections["sets"]["rows"]}, {"3001", "3003"})
        self.assertEqual([row["part_num"] for row in sections["stock"]["rows"]], ["3001"])
        self.assertEqual({row["part_num"] for row in sections["buy"]["rows"]}, {"3001", "3002"})
        self.assertEqual(
            (sections["sets"]["pieces"], sections["stock"]["pieces"], sections["buy"]["pieces"]),
            (4, 1, 4),
        )

        # Une seule rangée de pastilles par variante, au-dessus de la liste.
        active = self.variant_html(page, 1)
        self.assertEqual(active.count('class="verify-chips"'), 1)
        self.assertEqual(active.count('for="vf-buy"'), 1)
        self.assertEqual(page.count('data-verify-mode="'), 2)
        self.assertIn("verify-origin-facts", page)
        for key in ("sets", "stock", "buy"):
            self.assertIn(f'id="origine-{key}"', page)
        self.assertIn('class="piece-card verify-piece is-sets"', page)
        self.assertIn("verify-alloc is-mixed", page)
        self.assertIn("prix inconnu", page)

    def test_explain_origins_prefers_suggested_sets_then_largest_holder(self):
        rows = [{"part_num": "3001", "color_id": 4, "needed": 5,
                 "take": 0, "in_sets": 4, "to_buy": 1}]
        holders = {("3001", 4): [
            {"set_id": 1, "set_num": "100-1", "title": "A", "qty": 1, "size": 9, "in_collection": True},
            {"set_id": 2, "set_num": "200-1", "title": "B", "qty": 5, "size": 9, "in_collection": True},
            {"set_id": 3, "set_num": "300-1", "title": "C", "qty": 2, "size": 9, "in_collection": True},
        ]}
        ranking = [{"set_id": 3}]
        verify.explain_origins(rows, holders, ranking)
        self.assertEqual([(item["set_id"], item["take"]) for item in rows[0]["holders"]], [(3, 2), (2, 2)])
        self.assertIsNone(rows[0]["unit_price"])
        self.assertEqual(rows[0]["origin_count"], 2)

    def test_shares_on_empty_need(self):
        result = verify.shares([])
        self.assertEqual(result["needed"], 0)
        self.assertEqual(result["owned_pct"], 0)
        self.assertTrue(result["complete"])

    def test_verify_donut_uses_dashboard_chart_without_radial_rays(self):
        target_id = self.create_collected_set("75957")
        donor_id = self.create_collected_set("76392")
        self.insert_set_part(target_id, "3001", quantity=5, missing_quantity=0)
        self.insert_set_part(target_id, "3002", color_id=1, quantity=2, missing_quantity=0)
        self.insert_set_part(donor_id, "3001", quantity=2, missing_quantity=0)
        self.add_stock_part("3001", quantity=1)
        page, _ = self.verified_page("75957")
        self.assertIn("data-charts", page)
        self.assertIn('class="dash-chart-wrap dash-chart-wrap-donut verify-donut"', page)
        self.assertIn('data-chart="pieces"', page)
        self.assertIn('class="dash-chart-center"', page)
        payload = page.split('id="dash-chart-data" data-chart-data>')[1].split("</script>")[0]
        self.assertEqual(
            json.loads(payload),
            {
                "pieces": {
                    "labels": ["En vrac", "Dans tes sets", "À acheter"],
                    "values": [1, 2, 4],
                }
            },
        )
        css = self.client.get("/static/css/verify.css").get_data(as_text=True)
        self.assertNotIn("repeating-conic-gradient", css)
        self.assertNotIn("conic-gradient", css)

    def test_mode_filter_lives_in_summary_and_switches_without_a_request(self):
        target_id = self.create_collected_set("75957")
        self.insert_set_part(target_id, "3001", quantity=2, missing_quantity=1)
        page, _ = self.verified_page("75957")
        active = self.variant_html(page, 1)
        summary_block = active.split('class="verify-summary"', 1)[1]
        self.assertIn('class="verify-mode"', summary_block)
        self.assertIn('class="verify-mode-radio" type="radio" value="1" checked', summary_block)
        self.assertNotIn("verify-mode", page.split("verify-results", 1)[0])

        scripts = self.client.get("/static/js/core.js").get_data(as_text=True)
        self.assertIn(".verify-mode input.verify-mode-radio", scripts)
        self.assertIn("variant.hidden = variant.dataset.verifyMode !== mode", scripts)
        self.assertIn("verify-mode-changed", scripts)
        self.assertIn('document.querySelector(\'.verify-form input[name="sets"]\')', scripts)
        dashboard = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertIn('addEventListener("verify-mode-changed", renderDashboardCharts)', dashboard)
        css = self.client.get("/static/css/verify.css").get_data(as_text=True)
        self.assertIn(".verify-page[hidden] { display: none; }", css)

    def test_verify_offers_a_targeted_price_refresh_for_the_checked_set(self):
        parts = [{
            "part_num": "3001", "color_id": 4, "quantity": 2,
            "part_name": "Brique", "color_name": "Rouge", "image_url": "",
            "item_type": "part", "brickowl_boid": "771344-81",
        }]
        with patch.dict("os.environ", self.price_env), patch(
            "brickbuddy.verify.set_inventory",
            return_value=({"name": "Set de preuve"}, parts),
        ):
            page, context = self.verified_page("75957")
        self.assertEqual(context["price_target_count"], 1)
        self.assertIn("Relever les prix de ce set", page)
        self.assertIn('action="/inventaire/verifier/prix"', page)
        self.assertIn('name="csrf_token"', page)

    def test_verify_price_refresh_launches_the_targeted_run(self):
        parts = [{"part_num": "3001", "color_id": 4, "brickowl_boid": "771344-81"}]
        with patch.dict("os.environ", self.price_env), patch(
            "brickbuddy.routes.prices.verify.set_inventory",
            return_value=({"name": "Set de preuve"}, parts),
        ), patch(
            "brickbuddy.routes.prices.prices.refresh_set_prices", return_value=1
        ) as refresh:
            response = self.client.post(
                "/inventaire/verifier/prix",
                data={"set_num": "75957", "sets": "1", "csrf_token": "test-csrf-token"},
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/inventaire/verifier?set_num=75957&sets=1"
        )
        refresh.assert_called_once_with(parts)

    def test_verify_can_exclude_sets_for_vrac_and_buy_only(self):
        target_id = self.create_collected_set("75957")
        donor_id = self.create_collected_set("76392")
        reserved_id = self.create_gathering_set("31145")
        self.insert_set_part(target_id, "3001", quantity=6, missing_quantity=0)
        self.insert_set_part(target_id, "3002", color_id=1, quantity=2, missing_quantity=0)
        self.insert_set_part(target_id, "3003", quantity=1, missing_quantity=0)
        self.insert_set_part(donor_id, "3001", quantity=4, missing_quantity=2)
        self.insert_set_part(donor_id, "3003", quantity=1, missing_quantity=0)
        self.insert_set_part(reserved_id, "3001", quantity=2, missing_quantity=1)
        self.add_stock_part("3001", quantity=1)
        self.record_price("3001", 4, 2)
        with patch.dict("os.environ", self.price_env):
            page, context = self.verified_page("75957", sets="0")

        self.assertFalse(context["include_sets"])
        self.assertEqual(context["summary"]["from_stock"], 1)
        self.assertEqual(context["summary"]["from_sets"], 0)
        self.assertEqual(context["summary"]["to_buy"], 8)
        self.assertEqual(context["summary"]["sets_pct"], 0)
        self.assertEqual(context["ranking"], [])
        self.assertEqual(
            context["purchase"],
            {"references": 3, "priced_references": 1, "amount": 15.0},
        )
        self.assertEqual(context["verify_chart_data"]["pieces"]["values"], [1, 0, 8])
        self.assertEqual([section["key"] for section in context["sections"] if section["rows"]], ["stock", "buy"])
        active = self.variant_html(page, 0)
        with_sets = self.variant_html(page, 1)
        self.assertNotIn('id="origine-sets"', active)
        self.assertIn('id="origine-stock"', active)
        self.assertIn('id="origine-buy"', active)
        self.assertNotIn('for="vf-sets"', active)
        self.assertIn('for="vf-stock"', active)
        self.assertIn('for="vf-buy"', active)
        self.assertIn('class="verify-summary is-stock-only"', active)
        self.assertNotIn("dans un set</span>", active)
        self.assertIn("Récupération dans tes sets désactivée", active)
        self.assertIn('class="verify-mode-radio" type="radio" value="0" checked', active)
        # L'autre variante voyage dans la même réponse : la bascule est locale.
        self.assertIn('id="origine-sets"', with_sets)
        self.assertIn('data-verify-mode="1" hidden', page)
        self.assertEqual(context["summary_other"]["to_buy"], 4)
        self.assertEqual(context["count_buy_other"], 2)

    def test_take_stock_from_verify_preserves_sets_zero_mode(self):
        set_id = self.create_gathering_set("31145")
        self.insert_set_part(set_id, "3001", color_id=4, quantity=3, missing_quantity=3)
        self.add_stock_part("3001", color_id=4, quantity=1)
        response = self.client.post(
            f"/sets/{set_id}/take-stock",
            data={"return_to": "verify", "sets": "0"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/inventaire/verifier?set_num=31145-1&sets=0", response.location)
