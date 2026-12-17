"""Accueil : le tableau de bord de toute la collection."""

import json
import time
from pathlib import Path
from unittest.mock import patch
import app as legolist
from testbase import SilentThread
from testbase import SuiteTests


class AccueilTests(SuiteTests):
    def test_collection_visuals_split_sets_and_pieces(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 3, "numbers": 2, "themes": 4},
            "gathering": {"sets": 1, "pieces": 7},
            "inventory": {"pieces": 30, "references": 5, "stock_pieces": 10, "stock_refs": 3},
            "missing": {"pieces": 10, "references": 2},
            "building": {"instructions": 4, "minifigs": 2},
            "value": None,
        }
        visuals = dashboard.collection_visuals(summary)
        self.assertEqual(visuals["sets"]["owned_pct"], 75)
        self.assertEqual(visuals["sets"]["gathering_pct"], 25)
        self.assertEqual(visuals["pieces"]["owned_pct"], 64)
        self.assertEqual(visuals["pieces"]["to_buy_pct"], 21)
        self.assertEqual(visuals["pieces"]["to_gather_pct"], 15)

    def test_collection_visuals_with_an_empty_collection(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 0, "pieces": 0},
            "inventory": {"pieces": 0, "references": 0, "stock_pieces": 0, "stock_refs": 0},
            "missing": {"pieces": 0, "references": 0},
            "building": {"instructions": 0, "minifigs": 0}, "value": None,
        }
        visuals = dashboard.collection_visuals(summary)
        self.assertEqual(visuals["sets"]["owned_pct"], 0)
        self.assertEqual(visuals["pieces"]["owned_pct"], 0)

    def test_collection_details_completion_and_gathering(self):
        from brickbuddy import dashboard
        collected = self.create_collected_set()
        self.create_collected_set("75194")
        self.insert_set_part(collected, "3001", color_id=4, quantity=2, missing_quantity=0)
        self.insert_set_part(collected, "3002", color_id=4, quantity=2, missing_quantity=1)
        gathering = self.create_gathering_set()
        self.insert_set_part(gathering, "3003", color_id=1, quantity=4, missing_quantity=1)
        with legolist.database() as connection:
            details = dashboard.collection_details(connection)
        self.assertEqual(details["completion"]["total"], 2)
        self.assertEqual(details["completion"]["complete"], 1)
        self.assertEqual(details["completion"]["pct"], 50)
        self.assertEqual(len(details["gathering"]), 1)
        self.assertEqual(details["gathering"][0]["pct"], 75)
        self.assertEqual(details["gathering_found"], 3)
        self.assertEqual(details["gathering_total"], 4)
        self.assertEqual(details["gathering_pct"], 75)
        self.assertTrue(details["themes"])

    def test_theme_slices_group_small_themes(self):
        from brickbuddy import dashboard
        themes = [
            {"name": "Star Wars", "count": 7},
            {"name": "Technic", "count": 4},
            {"name": "City", "count": 2},
            {"name": "Ideas", "count": 2},
            {"name": "Architecture", "count": 1},
            {"name": "Harry Potter", "count": 1},
        ]
        slices = dashboard.theme_slices(themes)
        self.assertEqual(len(slices), 5)
        self.assertEqual(slices[-1]["name"], "Autres")
        self.assertEqual(slices[-1]["count"], 2)
        self.assertEqual(slices[-1]["stop"], 100)
        self.assertEqual([item["stop"] for item in slices], sorted(item["stop"] for item in slices))
        self.assertEqual(dashboard.theme_slices([]), [])

    def test_value_history_records_once_per_day(self):
        from brickbuddy import dashboard
        summary = {"value": {"total": 1234.5}}
        dashboard.record_value(summary)
        dashboard.record_value(summary)
        with legolist.database() as connection:
            rows = connection.execute("SELECT date, amount FROM value_history").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 1234.5)
        self.assertEqual(len(dashboard.value_points()), 1)

    def test_dashboard_cards_place_inventory_pair_above_final_four_card_row(self):
        page = self.client.get("/").get_data(as_text=True)
        for tint in ("inventory", "missing", "sets", "gathering", "value", "build"):
            self.assertIn(f'data-tint="{tint}"', page)
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr))", css)
        self.assertIn('.dash-card[data-tint="inventory"] {', css)
        self.assertIn("order: 1", css)
        self.assertIn('.dash-card[data-tint="missing"] {', css)
        self.assertIn("order: 2", css)
        self.assertIn('.dash-card[data-tint="value"] {', css)
        self.assertIn("order: 5", css)
        self.assertIn('.dash-card[data-tint="build"] {', css)
        self.assertIn("order: 6", css)
        responsive = self.client.get("/static/css/responsive.css").get_data(as_text=True)
        self.assertIn('.dash-card[data-tint="inventory"], .dash-card[data-tint="missing"] { grid-column: auto; }', responsive)

    def test_dashboard_has_four_visual_panels_and_no_canvas(self):
        self.create_collected_set()
        gathering = self.create_gathering_set()
        self.insert_set_part(gathering, "3003", color_id=4, quantity=4, missing_quantity=1)
        page = self.client.get("/").get_data(as_text=True)
        visuals = page.split('class="dash-visuals"')[1].split("</section>")[0]
        self.assertIn("data-charts", page)
        self.assertIn('class="dash-panels"', page)
        self.assertEqual(page.count('class="dash-panel"'), 4)
        for name in ("completion", "pieces", "themes"):
            self.assertIn(f'data-chart="{name}"', page)
        self.assertIn('class="dash-bar dash-segmented-bar"', page)
        self.assertIn('class="dash-bar dash-native-progress dash-progress-found"', page)
        payload = page.split('id="dash-chart-data">')[1].split("</script>")[0]
        data = json.loads(payload)
        self.assertEqual(data["completion"]["total"], 1)
        self.assertEqual(data["pieces"]["values"][1], 1)
        self.assertEqual(len(data["gathering"]), 1)
        self.assertIn('class="dash-notice-progress"', page)
        self.assertIn('class="dash-category-list dash-inventory-categories"', page)
        self.assertNotIn('data-chart="build-card"', page)
        self.assertIn("Déjà réunies", page)
        self.assertIn("À trouver", page)
        self.assertIn("État de la collection", page)
        self.assertNotIn("<canvas", page)
        self.assertNotIn("<script", visuals)

    def test_dashboard_counts_every_part_of_the_collection(self):
        collected_id = self.create_collected_set()
        self.insert_set_part(collected_id, "3001", color_id=4, quantity=3, missing_quantity=2)
        gathering_id = self.create_gathering_set()
        self.insert_set_part(gathering_id, "3002", color_id=1, quantity=4)
        self.add_stock_part("3003", color_id=4, quantity=7)

        page = self.client.get("/").get_data(as_text=True)
        self.assertEqual(page.count('class="dash-card"'), 7)
        self.assertIn("<strong>1</strong><span>sets différents</span>", page)
        self.assertIn("<strong>4</strong><span>pièces à trouver</span>", page)
        self.assertIn("<strong>7</strong><span>en vrac</span>", page)
        self.assertIn("<strong>2</strong><span>pièces à acheter</span>", page)
        self.assertIn("<strong>1</strong><span>références à acheter</span>", page)

    def test_dashboard_missing_card_uses_colored_category_bars(self):
        collected = self.create_collected_set()
        self.insert_set_part(collected, "3001", color_id=4, quantity=2, missing_quantity=1)
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO part_categories (part_num, category_id, category_name) "
                "VALUES ('3001', 1, 'Plates')"
            )
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('class="dash-category-row"', page)
        self.assertIn('aria-label="Plates : 1 référence, 100 %"', page)
        self.assertNotIn('data-chart="missing-card"', page)
        self.assertNotIn('data-chart="inventory-card"', page)

    def test_dashboard_value_appears_only_when_prices_are_enabled(self):
        self.own_a_part()
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("Les prix ne sont pas activés", page)

        with patch.dict("os.environ", self.price_env, clear=False), patch.object(
            legolist.threading, "Thread", SilentThread
        ):
            self.record_price("3001", "4", "0.42")
            priced = self.client.get("/").get_data(as_text=True)

        # 0,42 £ × 3 pièces × 1,5 £/€ : la carte « valeur estimée » apparaît.
        self.assertIn("<span>valeur des pièces connues</span>", priced)
        self.assertIn("2 €", priced)

    def test_completion_donut_has_no_decorative_background_and_keeps_context(self):
        self.create_collected_set("75192")
        incomplete = self.create_collected_set("75194")
        self.insert_set_part(incomplete, "3001", quantity=2, missing_quantity=1)
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("1 / 2", page)
        self.assertIn("sets complets", page)
        self.assertNotIn("dash-gauge-legend", page)
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        self.assertNotIn(".dash-chart-wrap-gauge::before", css)
        charts = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertIn("donutDataLabels(colors)", charts)
        self.assertIn('innerSize: "62%"', charts)
        self.assertNotIn("startAngle: -90", charts)
        self.assertNotIn("endAngle: 90", charts)

    def test_piece_percentages_sum_to_one_hundred(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 0, "pieces": 1},
            "inventory": {"pieces": 1, "references": 0, "stock_pieces": 0, "stock_refs": 0},
            "missing": {"pieces": 1, "references": 0},
            "building": {"instructions": 0, "minifigs": 0},
            "value": None,
        }
        pieces = dashboard.collection_visuals(summary)["pieces"]
        self.assertEqual(
            pieces["owned_pct"] + pieces["to_gather_pct"] + pieces["to_buy_pct"], 100
        )

    def test_notice_percentage_ignores_instructions_of_other_sets(self):
        from brickbuddy import dashboard
        self.create_collected_set("75192")
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO set_instructions (id, set_num, filename) "
                "VALUES ('etrangere', '99999-1', 'hors-collection.pdf')"
            )
        with legolist.database() as connection:
            details = dashboard.collection_details(connection)
        self.assertEqual(details["notice_pct"], 0)
        self.assertEqual(details["with_notice"], 0)
        self.assertIn("<strong>0 / 1</strong><span>notices sur les sets</span>",
                      self.client.get("/").get_data(as_text=True))
        with legolist.database() as connection:
            connection.execute(
                "INSERT INTO set_instructions (id, set_num, filename) "
                "VALUES ('possedee', '75192-1', 'dans-collection.pdf')"
            )
        with legolist.database() as connection:
            details = dashboard.collection_details(connection)
        self.assertEqual(details["notice_pct"], 100)
        self.assertEqual(details["with_notice"], 1)

    def test_gathering_panel_has_caption_rows_and_set_number(self):
        gathering = self.create_gathering_set("31145")
        self.insert_set_part(gathering, "3003", quantity=4, missing_quantity=1)
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("75 % · 1 p. restantes", page)
        self.assertIn('class="dash-bar dash-native-progress dash-progress-found"', page)
        self.assertIn("31145-1", page)
        payload = page.split('id="dash-chart-data">')[1].split("</script>")[0]
        data = json.loads(payload)
        self.assertEqual(data["gathering"][0]["set_num"], "31145-1")

    def test_chart_script_keeps_reduced_motion_and_plays_animation_once(self):
        charts = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertIn("chart: {", charts)
        self.assertIn("animation: animate", charts)
        self.assertIn("matchMedia(\"(prefers-reduced-motion: reduce)\")", charts)
        self.assertNotIn("categoryBarsChart", charts)
        self.assertIn("let dashboardChartsPlayed = false;", charts)
        self.assertIn("!dashboardChartsPlayed", charts)
        self.assertNotIn("chartsReady", charts)

    def test_gathering_bar_preserves_proportions_and_outer_rounding(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 1, "pieces": 16},
            "inventory": {"pieces": 30, "references": 0, "stock_pieces": 0, "stock_refs": 0},
            "missing": {"pieces": 0, "references": 0},
            "building": {"instructions": 0, "minifigs": 0},
            "value": None,
        }
        details = {
            "completion": {"complete": 0, "total": 0}, "themes": [], "gathering": [],
            "categories": [], "gathering_found": 84, "gathering_total": 100,
            "gathering_pct": 84, "notice_pct": 0, "with_notice": 0,
        }
        data = dashboard.chart_data(summary, details, dashboard.collection_visuals(summary), [])
        segments = data["gathering_segments"]
        self.assertEqual([item["name"] for item in segments], ["missing", "found"])
        self.assertEqual([item["width"] for item in segments], [160, 840])
        self.assertEqual([item["label"] for item in segments], ["16 %", "84 %"])
        template = (Path(__file__).resolve().parents[1] / "templates/dashboard.html").read_text(encoding="utf-8")
        self.assertNotIn("<clipPath", template)
        self.assertIn('class="dash-bar dash-segmented-bar"', template)
        self.assertIn('class="dash-segment dash-segment-{{ segment.name }}"', template)
        self.assertIn("chart_data.gathering_segments", template)

    def test_chart_panels_can_shrink_without_overflowing_their_grid_cells(self):
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        panel_rule = next(line for line in css.splitlines() if line.startswith(".dash-panel {"))
        self.assertIn("min-width: 0", panel_rule)
        self.assertIn("grid-template-columns: minmax(0, 1fr)", panel_rule)

    def test_all_three_donuts_show_percentages_inside_and_use_hover_for_details(self):
        page = self.client.get("/").get_data(as_text=True)
        for name in ("completion", "pieces", "themes"):
            self.assertIn(f'data-chart="{name}"', page)
        self.assertNotIn("dash-theme-list", page)
        self.assertNotIn("dash-split-legend", page)
        charts = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertIn("function donutDataLabels", charts)
        self.assertIn("dataLabels: donutDataLabels(colors)", charts)
        self.assertIn("point.percentage", charts)
        self.assertIn("pointFormat: \"{point.name} · {point.y} ({point.percentage:.0f} %)\"", charts)
        self.assertNotIn("connectorShape", charts)
        self.assertNotIn("distance: 14", charts)
        self.assertIn("Math.min(element.clientWidth - 8, element.clientHeight - 8, 180)", charts)
        self.assertEqual(charts.count("= donutOptions(element, colors, animate);"), 3)

    def test_gathering_bar_keeps_a_true_small_segment_without_forcing_its_label(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 1, "pieces": 97},
            "inventory": {"pieces": 70, "references": 0, "stock_pieces": 0, "stock_refs": 0},
            "missing": {"pieces": 16, "references": 0},
            "building": {"instructions": 0, "minifigs": 0},
            "value": None,
        }
        details = {
            "completion": {"complete": 0, "total": 0}, "themes": [], "gathering": [],
            "categories": [], "gathering_found": 3, "gathering_total": 100,
            "gathering_pct": 3, "notice_pct": 0, "with_notice": 0,
        }
        visuals = {"pieces": {
            "owned": 70, "to_gather": 14, "to_buy": 16,
            "owned_pct": 70, "to_gather_pct": 14, "to_buy_pct": 16,
        }}
        data = dashboard.chart_data(summary, details, visuals, [])
        self.assertEqual([item["label"] for item in data["gathering_segments"]], ["97 %", ""])
        self.assertEqual([item["width"] for item in data["gathering_segments"]], [970, 30])

    def test_gathering_bar_legend_stays_on_one_line_per_source(self):
        gathering = self.create_gathering_set("31145")
        self.insert_set_part(gathering, "3003", quantity=4, missing_quantity=1)
        card = self.client.get("/").get_data(as_text=True).split('data-tint="gathering"', 1)[1].split("</a>", 1)[0]
        self.assertIn("Déjà réunies : 3 · 75 %", card)
        self.assertIn("À trouver : 1 · 25 %", card)
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        self.assertIn(".dash-card-split-legend { grid-template-columns: 1fr;", css)
        self.assertIn(".dash-card-split-legend li { white-space: nowrap; }", css)

    def test_build_card_uses_horizontal_notice_progress(self):
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('class="dash-notice-progress"', page)
        self.assertIn('dash-notice-track', page)
        self.assertIn('dash-bar dash-native-progress', page)
        self.assertNotIn('data-chart="build-card"', page)
        self.assertNotIn("dash-chart-center-mini", page)

    def test_sets_note_keeps_gathering_out_of_the_owned_denominator(self):
        self.create_collected_set("75192")
        self.create_gathering_set("31145")
        page = self.client.get("/").get_data(as_text=True)
        card = page.split('data-tint="sets"')[1].split("</a>")[0]
        self.assertIn("à finaliser", card)
        self.assertNotIn("en cours", card)

    def test_notice_count_ignores_duplicate_rows_and_foreign_sets(self):
        from brickbuddy import dashboard
        self.create_collected_set("75192")
        with legolist.database() as connection:
            connection.executemany(
                "INSERT INTO set_instructions (id, set_num, filename) VALUES (?, ?, ?)",
                [
                    ("notice-a", "75192-1", "a.pdf"),
                    ("notice-b", "75192-1", "b.pdf"),
                    ("notice-etrangere", "99999-1", "hors-collection.pdf"),
                ],
            )
        with legolist.database() as connection:
            details = dashboard.collection_details(connection)
        self.assertEqual(details["with_notice"], 1)
        self.assertEqual(details["notice_pct"], 100)
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("<strong>1 / 1</strong><span>notices sur les sets</span>", page)

    def test_donut_center_shows_real_theme_count_when_grouped(self):
        themes = ("Star Wars", "Technic", "City", "Ideas", "Architecture", "Harbor")
        for index, theme in enumerate(themes, start=1):
            self.client.post(
                "/sets",
                data={"set_num": f"7600{index}", "theme_name": theme, "return_to": "sets"},
            )
        page = self.client.get("/").get_data(as_text=True)
        payload = page.split('id="dash-chart-data">')[1].split("</script>")[0]
        data = json.loads(payload)
        self.assertEqual(len(data["themes"]), 5)
        self.assertIn("<strong>6</strong><small>thèmes</small>", page)

    def test_piece_percentages_travel_in_the_payload(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 0, "pieces": 1},
            "inventory": {"pieces": 1, "references": 0, "stock_pieces": 0, "stock_refs": 0},
            "missing": {"pieces": 1, "references": 0},
            "building": {"instructions": 0, "minifigs": 0},
            "value": None,
        }
        details = {
            "completion": {"complete": 0, "total": 0},
            "themes": [], "gathering": [], "categories": [],
            "gathering_found": 0, "gathering_total": 0, "gathering_pct": 0,
            "notice_pct": 0, "with_notice": 0,
        }
        visuals = dashboard.collection_visuals(summary)
        data = dashboard.chart_data(summary, details, visuals, [])
        self.assertEqual(data["pieces"]["percents"], [34, 33, 33])
        self.assertEqual(data["pieces"]["percents"], [
            visuals["pieces"]["owned_pct"],
            visuals["pieces"]["to_gather_pct"],
            visuals["pieces"]["to_buy_pct"],
        ])

    def test_category_percentages_use_full_totals_and_reference_denominator(self):
        from brickbuddy import dashboard
        summary = {
            "sets": {"copies": 0, "numbers": 0, "themes": 0},
            "gathering": {"sets": 0, "pieces": 0},
            "inventory": {
                "pieces": 1000, "references": 0, "stock_pieces": 0, "stock_refs": 0,
                "colors": [
                    {"name": "Rouge", "count": 100},
                    {"name": "Blanc", "count": 10},
                ],
            },
            "missing": {"pieces": 200, "references": 100},
            "building": {"instructions": 0, "minifigs": 0},
            "value": None,
        }
        details = {
            "completion": {"complete": 0, "total": 0},
            "themes": [], "gathering": [],
            "categories": [
                {"name": "Plates", "count": 20},
                {"name": "Bricks", "count": 10},
            ],
            "gathering_found": 0, "gathering_total": 0, "gathering_pct": 0,
            "notice_pct": 0, "with_notice": 0,
        }
        visuals = dashboard.collection_visuals(summary)
        data = dashboard.chart_data(summary, details, visuals, [])
        self.assertEqual(data["inventory_card"][0]["pct"], 10)
        self.assertEqual(data["inventory_card"][0]["bar_pct"], 100)
        self.assertEqual(data["inventory_card"][1]["pct"], 1)
        self.assertEqual(data["inventory_card"][1]["bar_pct"], 10)
        self.assertEqual(data["missing_card"][0]["pct"], 20)
        self.assertEqual(data["missing_card"][0]["bar_pct"], 100)
        self.assertEqual(data["missing_card"][1]["bar_pct"], 50)

    def test_missing_categories_use_references_not_units(self):
        from brickbuddy import dashboard
        set_id = self.create_collected_set("75192")
        self.insert_set_part(set_id, "3001", color_id=4, quantity=2, missing_quantity=2)
        self.insert_set_part(set_id, "3001", color_id=1, quantity=3, missing_quantity=3)
        self.insert_set_part(set_id, "3002", color_id=4, quantity=1, missing_quantity=1)
        self.insert_set_part(set_id, "3003", color_id=4, quantity=1, missing_quantity=1)
        with legolist.database() as connection:
            connection.executemany(
                """INSERT INTO part_categories (part_num, category_id, category_name)
                   VALUES (?, ?, ?)""",
                [("3001", 1, "Plates"), ("3002", 2, "Bricks"), ("3003", 1, "Plates")],
            )
            connection.execute(
                "INSERT OR REPLACE INTO part_category_state (id, fetched_at) VALUES (1, ?)",
                (time.time(),),
            )
        summary = dashboard.collection_summary()
        with legolist.database() as connection:
            details = dashboard.collection_details(connection)
        data = dashboard.chart_data(
            summary, details, dashboard.collection_visuals(summary),
            dashboard.theme_slices(details["themes"]),
        )
        self.assertEqual(summary["missing"]["references"], 3)
        self.assertEqual(summary["missing"]["pieces"], 7)
        self.assertEqual(
            [(item["name"], item["pct"]) for item in data["missing_card"]],
            [("Plates", 67), ("Bricks", 33)],
        )
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('aria-label="Catégories des références à acheter"', page)
        self.assertIn('aria-label="Plates : 2 références, 67 %"', page)
        self.assertNotIn('data-unit="Références"', page)

    def test_css_does_not_replay_entrance_animations_on_page_swap(self):
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        self.assertNotIn("@keyframes dash-rise", css)
        self.assertNotIn("animation: dash-rise", css)
        responsive = self.client.get("/static/css/responsive.css").get_data(as_text=True)
        self.assertNotIn(".dash-panel, .dash-card { animation: none; }", responsive)

    def test_small_category_values_stay_next_to_their_native_progress_bar(self):
        set_id = self.create_collected_set("75192")
        self.insert_set_part(set_id, "3001", color_id=4, quantity=100, missing_quantity=0)
        self.insert_set_part(set_id, "3002", color_id=1, color_name="Blanc", quantity=1, missing_quantity=0)
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('aria-label="White : 1 pièce, 1 %"', page)
        self.assertIn("White", page)
        self.assertIn("1 (1 %)", page)
        self.assertIn('class="dash-category-row"', page)
        self.assertNotIn("dash-mini-legend", page)

    def test_piece_distribution_is_a_donut_without_a_duplicate_legend(self):
        owned = self.create_collected_set("75192")
        self.insert_set_part(owned, "3001", quantity=70, missing_quantity=0)
        self.insert_set_part(owned, "3002", quantity=16, missing_quantity=16)
        gathering = self.create_gathering_set("31145")
        self.insert_set_part(gathering, "3003", quantity=14, missing_quantity=14)
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('data-chart="pieces"', page)
        self.assertIn("répartition des pièces", page.lower())
        self.assertIn("pièces", page)
        self.assertNotIn("dash-split-legend", page)

    def test_dashboard_chart_typography_is_twelve_pixels_and_donut_tooltip_is_clear(self):
        charts = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertNotIn('fontSize: "10px"', charts)
        self.assertNotIn('fontSize: "11px"', charts)
        self.assertIn('fontSize: "12px"', charts)
        self.assertIn("dash-chart-center", charts)
        self.assertIn('classList.add("is-hidden")', charts)
        self.assertIn('classList.remove("is-hidden")', charts)
        css = self.client.get("/static/css/dashboard.css").get_data(as_text=True)
        self.assertIn("font-size: var(--fs-12)", css)
        self.assertIn(".dash-chart-center.is-hidden", css)
