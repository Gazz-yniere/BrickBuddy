"""« Pièces à réunir » : filtre par set et teinte de chaque set."""

from flask import template_rendered

from brickbuddy.flask_app import app
from testbase import SuiteTests


class PiecesSetFilterTests(SuiteTests):
    def pieces_page(self, query=None):
        contexts = []

        def capture(_sender, template, context, **_extra):
            if template.name == "pieces.html":
                contexts.append(context)

        with template_rendered.connected_to(capture, app):
            response = self.client.get("/pieces", query_string=query or {})
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True), contexts[-1]

    def three_sets(self):
        first = self.create_gathering_set("31145")
        second = self.create_gathering_set("10312")
        third = self.create_gathering_set("10313")
        self.insert_set_part(first, "3001", quantity=2)
        self.insert_set_part(first, "3002", quantity=1)
        self.insert_set_part(second, "3001", quantity=3)
        self.insert_set_part(second, "3003", color_id=1, quantity=4, color_name="Bleu")
        self.insert_set_part(third, "3004", quantity=1)
        return first, second, third

    @staticmethod
    def parts_by_num(context):
        return {part["part_num"]: part for part in context["parts"]}

    def test_filter_shows_only_parts_rows_and_totals_of_chosen_sets(self):
        first, second, third = self.three_sets()

        page, context = self.pieces_page({"set": second})
        self.assertEqual(context["active_set_ids"], [second])
        parts = self.parts_by_num(context)
        self.assertEqual(set(parts), {"3001", "3003"})
        # Seule la ligne du set choisi reste, et les totaux suivent.
        self.assertEqual([item["id"] for item in parts["3001"]["sets"]], [second])
        self.assertEqual((parts["3001"]["quantity"], parts["3001"]["missing"]), (3, 3))
        self.assertEqual(sum(group["quantity"] for group in context["groups"]), 7)
        self.assertIn("is-active", page)
        self.assertIn("is-inactive", page)
        self.assertIn('class="set-chip"', page)
        self.assertNotIn(f'data-set-id="{first}" data-quantity', page)

        # Plusieurs sets à la fois, dans l'ordre des cartes.
        _, context = self.pieces_page({"set": [first, second]})
        self.assertEqual(sorted(context["active_set_ids"]), sorted([first, second]))
        self.assertEqual(set(self.parts_by_num(context)), {"3001", "3002", "3003"})
        self.assertEqual(self.parts_by_num(context)["3001"]["quantity"], 5)

    def test_card_links_toggle_sets_and_selection_is_remembered(self):
        first, second, third = self.three_sets()

        _, context = self.pieces_page()
        self.assertEqual(context["active_set_ids"], [])
        cards = {item["id"]: item for item in context["sets_to_assemble"]}
        # Sans filtre, un clic isole le set.
        self.assertTrue(cards[second]["filter_url"].endswith(f"?set={second}"))
        # Chaque set a sa teinte, distincte de celle des autres cartes.
        self.assertEqual(len({item["tone"] for item in cards.values()}), 3)

        self.pieces_page({"set": second})
        # La sélection survit à une visite sans paramètre (menu, redirection).
        _, context = self.pieces_page()
        self.assertEqual(context["active_set_ids"], [second])
        cards = {item["id"]: item for item in context["sets_to_assemble"]}
        self.assertIn(f"set={first}", cards[first]["filter_url"])
        self.assertIn(f"set={second}", cards[first]["filter_url"])
        # Retirer le dernier set choisi revient à « Tous les sets ».
        self.assertTrue(cards[second]["filter_url"].endswith("?set="))
        self.assertTrue(context["all_sets_url"].endswith("?set="))

        # Les filtres du panneau gardent la sélection.
        _, context = self.pieces_page({"q": "3001"})
        self.assertEqual(context["active_set_ids"], [second])
        self.assertEqual(set(self.parts_by_num(context)), {"3001"})

        # `?set=` vide efface la sélection, et c'est retenu aussi.
        _, context = self.pieces_page({"set": ""})
        self.assertEqual(context["active_set_ids"], [])
        _, context = self.pieces_page()
        self.assertEqual(context["active_set_ids"], [])
        self.assertEqual(set(self.parts_by_num(context)), {"3001", "3002", "3003", "3004"})

    def test_all_or_unknown_sets_mean_no_filter(self):
        first, second, third = self.three_sets()
        _, context = self.pieces_page({"set": [first, second, third]})
        self.assertEqual(context["active_set_ids"], [])
        _, context = self.pieces_page({"set": "999999"})
        self.assertEqual(context["active_set_ids"], [])
        self.assertEqual(len(context["parts"]), 4)

    def test_single_set_has_no_filter_link(self):
        set_id = self.create_gathering_set("31145")
        self.insert_set_part(set_id, "3001", quantity=1)
        page, context = self.pieces_page()
        self.assertIsNone(context["sets_to_assemble"][0]["filter_url"])
        self.assertNotIn("candidate-select", page)
