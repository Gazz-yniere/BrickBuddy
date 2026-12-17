"""Pièces à réunir.

Chaque test pilote l'app par son client de test, sur une base temporaire.
"""

import re
from unittest.mock import patch
from brickbuddy import colors
import app as legolist
from testbase import SuiteTests

class PiecesTests(SuiteTests):
    def test_icon_buttons_replace_their_glyph_with_the_spinner_while_loading(self):
        self.add_set_and_part()
        page = self.client.get("/pieces").get_data(as_text=True)
        # La couche commune ajoute une roue au bouton : le glyphe doit être un
        # enfant distinct, sinon la roue et l'icône s'affichent l'une sur l'autre.
        self.assertIn(
            'class="icon-button set-list-remove" type="submit" title="Retirer ce set et ses pièces" '
            'aria-label="Retirer Set 10312-1 de la liste à réunir">'
            '<span class="button-glyph mdi mdi-close" aria-hidden="true"></span></button>',
            page,
        )
        self.assertIn(
            '><span class="button-glyph mdi mdi-content-copy" aria-hidden="true"></span></button>',
            page,
        )
        self.assertIn('<span class="button-glyph mdi mdi-check-all" aria-hidden="true"></span>', page)
        with patch.dict("os.environ", {"REBRICKABLE_API_KEY": "test-key"}):
            page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn(
            '><span class="button-glyph mdi mdi-refresh" aria-hidden="true"></span></button>',
            page,
        )
        css = self.client.get("/static/css/base.css").get_data(as_text=True)
        self.assertIn(".is-loading > .button-glyph { display: none; }", css)

    def test_set_and_parts_are_rendered_and_missing_quantity_can_be_updated(self):
        set_id = self.add_set_and_part()
        page = self.client.get("/pieces")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"3001", page.data)
        self.assertIn(b'class="part-image-label">Brique 2 x 4</span>', page.data)
        self.assertNotIn(b"10312-1", self.client.get("/sets").data)
        self.assertNotIn(b"Brique 2 x 4", self.client.get("/manquantes").data)
        with legolist.database() as connection:
            part_id = connection.execute("SELECT id FROM set_parts").fetchone()["id"]
        self.client.post(f"/parts/{part_id}/missing", data={"missing_quantity": "1"})
        with legolist.database() as connection:
            part = connection.execute(
                "SELECT quantity, missing_quantity FROM set_parts WHERE id = ?", (part_id,)
            ).fetchone()
        self.assertEqual((part["quantity"], part["missing_quantity"]), (3, 1))
        self.client.post(f"/sets/{set_id}/collect")
        self.assertIn(b"10312-1", self.client.get("/sets").data)
        self.assertIn(b"Brique 2 x 4", self.client.get("/manquantes").data)
        response = self.client.post(f"/sets/{set_id}/uncollect")
        self.assertEqual(response.headers["Location"], "/sets")
        self.assertIn(b"10312-1", self.client.get("/pieces").data)
        self.assertNotIn(b"Brique 2 x 4", self.client.get("/manquantes").data)
        with legolist.database() as connection:
            part = connection.execute(
                "SELECT missing_quantity FROM set_parts WHERE id = ?", (part_id,)
            ).fetchone()
        self.assertEqual(part["missing_quantity"], 1)

    def test_tile_click_does_nothing_only_the_buttons_act(self):
        # La tuile entière ne se clique plus (charte) : aucune zone
        # `data-tile-toggle` sur la page. Seuls les boutons ✓/−/+ de chaque
        # ligne agissent, via le endpoint de suivi.
        self.add_set_and_part()
        self.create_gathering_set("75273")
        with legolist.database() as connection:
            second = connection.execute(
                "SELECT id FROM sets WHERE set_num = '75273-1'"
            ).fetchone()["id"]
        self.insert_set_part(second, "3001", quantity=3, missing_quantity=3)
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertNotIn("data-tile-toggle", page)
        with legolist.database() as connection:
            part_ids = [
                row["id"]
                for row in connection.execute("SELECT id FROM set_parts ORDER BY id")
            ]
        headers = {"X-Requested-With": "XMLHttpRequest"}
        for part_id in part_ids:
            response = self.client.post(
                f"/parts/{part_id}/missing",
                data={"mark_complete": "1", "return_to": "pieces"},
                headers=headers,
            )
            self.assertEqual(response.get_json()["missing"], 0)
        with legolist.database() as connection:
            rows = connection.execute(
                """
                SELECT s.in_gathering, p.missing_quantity FROM set_parts p
                JOIN sets s ON s.id = p.set_id ORDER BY p.id
                """
            ).fetchall()
        self.assertEqual([row["missing_quantity"] for row in rows], [0, 0])
        # Les sets non collectionnés restent en recherche, et la page montre
        # bien les tuiles cochées avec leurs boutons.
        self.assertEqual([row["in_gathering"] for row in rows], [1, 1])
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn("piece-card is-found", page)
        self.assertIn('data-quantity="3"', page)
        for part_id in part_ids:
            response = self.client.post(
                f"/parts/{part_id}/missing",
                data={"missing_quantity": "3", "return_to": "pieces"},
                headers=headers,
            )
            self.assertEqual(response.get_json()["missing"], 3)

    def test_manual_part_entry_is_only_shown_in_collection(self):
        set_id = self.add_set_and_part()
        gathering_page = self.client.get("/pieces")
        self.assertNotIn("Ajouter des pièces manuellement".encode(), gathering_page.data)
        self.assertIn(b"Mes sets", gathering_page.data)

        self.client.post(f"/sets/{set_id}/collect")
        collection_page = self.client.get("/sets").get_data(as_text=True)
        self.assertIn(f'<a class="set-tile-link" href="/sets/{set_id}"', collection_page)
        detail = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        self.assertIn("Ajouter des pièces manuellement", detail)
        self.assertIn(f'action="/sets/{set_id}/parts"', detail)
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        self.assertIn("Ajouter des pièces manuellement", fragment)

    def test_collection_part_keeps_full_name_and_color_for_compact_display(self):
        set_id = self.add_set_and_part()
        with legolist.database() as connection:
            connection.execute(
                "UPDATE set_parts SET part_name = ?, color_name = ? WHERE set_id = ?",
                ("A very long brick name <special>", "A very long color", set_id),
            )
        self.client.post(f"/sets/{set_id}/collect")

        page = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        # Charte tuile unifiée : le nom complet vit dans le bandeau du visuel,
        # la référence et le comptant dans le titre, la couleur dans sa ligne.
        self.assertIn("A very long brick name &lt;special&gt;", page)
        self.assertIn(">3001</strong>", page)
        self.assertIn('<strong class="accent-missing">3</strong><span class="part-total">/3</span>', page)
        self.assertIn("A very long color", page)
        self.assertNotIn("×3 dans le set", page)
        self.assertIn('class="set-status-form collection-part-controls "', page)
        self.assertIn('name="mark_complete"', page)
        self.assertIn('name="change" value="-1"', page)
        self.assertIn('name="change" value="1"', page)

    def test_collection_parts_are_grouped_by_color_per_set(self):
        set_id = self.add_set_and_part()
        for part_num, color_id, color_name in (
            ("3002", "1", "Bleu"),
            ("3003", "4", "Rouge"),
            ("3004", "1", "Bleu"),
        ):
            response = self.client.post(
                f"/sets/{set_id}/parts",
                data={
                    "part_num": part_num,
                    "part_name": f"Pièce {part_num}",
                    "color_id": color_id,
                    "color_name": color_name,
                    "quantity": "1",
                },
            )
            self.assertEqual(response.status_code, 302)
        self.client.post(f"/sets/{set_id}/collect")

        page = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        groups = page.split('<details class="color-card collection-color-group"')[1:]
        self.assertEqual(len(groups), 2)
        self.assertIn("<h3>Blue</h3>", groups[0])
        self.assertIn('style="--brick: #0055BF"', groups[0])
        self.assertIn("2 références", groups[0])
        self.assertIn(">3002</strong>", groups[0])
        self.assertIn(">3004</strong>", groups[0])
        self.assertNotIn(">3001</strong>", groups[0])
        self.assertIn("<h3>Red</h3>", groups[1])
        self.assertIn('style="--brick: #C91A09"', groups[1])
        self.assertIn("2 références", groups[1])
        self.assertIn(">3001</strong>", groups[1])
        self.assertIn(">3003</strong>", groups[1])

    def test_a_color_is_listed_once_whatever_its_spelling(self):
        # Une couleur Rebrickable (« Red ») et la même couleur saisie à la main (« rouge »)
        # doivent faire une seule carte sur tous les écrans.
        gathering_id = self.create_gathering_set()
        collected_id = self.create_collected_set()
        for set_id in (gathering_id, collected_id):
            self.insert_set_part(set_id, "3001", color_id=4, color_name="Red", quantity=2)
            self.insert_set_part(set_id, "3002", color_id=4, color_name="rouge", quantity=2)
            self.insert_set_part(set_id, "3003", color_id=1, color_name="Bleu", quantity=1)

        titles = lambda page: re.findall(r'<div class="color-heading"><h3>([^<]+)</h3>', page)
        pieces_page = self.client.get("/pieces").get_data(as_text=True)
        self.assertEqual(titles(pieces_page), ["Blue", "Red"])
        self.assertEqual(pieces_page.count('class="color-card color-group"'), 2)
        self.assertIn('class="color-header" style="--brick: #C91A09"', pieces_page)
        self.assertIn("<h3>Red</h3>", pieces_page)

        missing_page = self.client.get("/manquantes").get_data(as_text=True)
        self.assertEqual(titles(missing_page), ["Blue", "Red"])
        collected_fragment = self.client.get(f"/sets/{collected_id}/pieces").get_data(as_text=True)
        # Tuile unifiée : la référence vient du titre, la couleur de sa ligne.
        self.assertIn(">3001</strong>", collected_fragment)
        self.assertIn(
            '<span class="color-swatch" aria-hidden="true"></span>Red</div>',
            collected_fragment,
        )

        # Le filtre et la recherche acceptent n'importe quelle graphie de la même couleur.
        for spelling in ("Rouge", "Red", "rouge"):
            filtered = self.client.get(f"/pieces?color={spelling}").get_data(as_text=True)
            self.assertEqual(filtered.count('class="color-card color-group"'), 1)
            self.assertIn(">3001</strong>", filtered)
            self.assertIn(">3002</strong>", filtered)
            self.assertNotIn(">3003</strong>", filtered)
        searched = self.client.get("/pieces?q=rouge").get_data(as_text=True)
        self.assertIn(">3001</strong>", searched)
        self.assertNotIn(">3003</strong>", searched)

    def test_a_sticker_part_forms_its_own_sticker_group(self):
        # Stickers : Rebrickable ne donne pas de couleur réelle — l'écran ne
        # montre plus « [No Color/Any Color] » mais un groupe « Sticker ».
        gathering_id = self.create_gathering_set()
        collected_id = self.create_collected_set()
        for set_id in (gathering_id, collected_id):
            self.insert_set_part(
                set_id, "10100766", color_id=0, quantity=1,
                part_name="Sticker Sheet for Set 75323-1",
                color_name="[No Color/Any Color]",
            )
        self.add_stock_part(
            "10100766", color_id=0, quantity=1,
            part_name="Sticker Sheet for Set 75323-1",
            color_name="[No Color/Any Color]",
        )

        titles = lambda page: re.findall(r'<div class="color-heading"><h3>([^<]+)</h3>', page)
        pieces_page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn("Sticker", titles(pieces_page))
        self.assertNotIn("[No Color/Any Color]", pieces_page)
        # La ligne de couleur de la tuile affiche Sticker, sans swatch teinté.
        self.assertIn(
            '<span class="color-swatch" aria-hidden="true"></span>Sticker</div>',
            pieces_page,
        )

        missing_page = self.client.get("/manquantes").get_data(as_text=True)
        self.assertIn("Sticker", titles(missing_page))
        self.assertNotIn("[No Color/Any Color]", missing_page)

        inventory_page = self.client.get("/inventaire").get_data(as_text=True)
        self.assertIn("Sticker", titles(inventory_page))
        self.assertNotIn("[No Color/Any Color]", inventory_page)

        # Le filtre couleur propose Sticker et trouve la planche de stickers.
        filtered = self.client.get("/pieces?color=Sticker").get_data(as_text=True)
        self.assertEqual(filtered.count('class="color-card color-group"'), 1)
        self.assertIn(">10100766</strong>", filtered)

    def test_color_gradients_use_known_colors_and_skip_unknown_colors(self):
        self.assertEqual(colors.lego_color_hex("Red"), "#C91A09")
        self.assertEqual(colors.lego_color_hex("rouge"), "#C91A09")
        self.assertIsNone(colors.lego_color_hex("Figurine"))
        self.assertIsNone(colors.lego_color_hex("Couleur inconnue"))
        # Une seule cle et un seul libellé par couleur, mais deux couleurs distinctes restent distinctes.
        self.assertEqual(colors.color_group_key("Red"), colors.color_group_key("rouge"))
        self.assertEqual(colors.color_group_label("Red"), "Red")
        self.assertNotEqual(colors.color_group_key("Blue"), colors.color_group_key("Dark Blue"))
        self.assertEqual(colors.color_group_label("Dark Blue"), "Dark Blue")

    def test_pages_aggregate_shared_pieces_and_filter_missing_parts(self):
        first_set_id = self.add_set_and_part()
        self.client.post("/sets", data={"set_num": "31145", "title": "Le dragon rouge"})
        with legolist.database() as connection:
            second_set_id = connection.execute(
                "SELECT id FROM sets WHERE set_num = '31145-1'"
            ).fetchone()["id"]
        self.client.post(
            f"/sets/{second_set_id}/parts",
            data={
                "part_num": "3001",
                "part_name": "Brique 2 x 4",
                "color_id": "4",
                "color_name": "Rouge",
                "quantity": "2",
            },
        )
        self.client.post(
            f"/sets/{first_set_id}/parts",
            data={
                "part_num": "3002",
                "part_name": "Brique 2 x 3",
                "color_id": "11",
                "color_name": "Noir",
                "quantity": "1",
            },
        )

        pieces_page = self.client.get("/pieces")
        self.assertEqual(pieces_page.status_code, 200)
        self.assertIn(b"31145-1", pieces_page.data)
        page_text = pieces_page.get_data(as_text=True)
        self.assertIn("×3", page_text)
        self.assertIn("×2", page_text)

        with legolist.database() as connection:
            complete_part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ? AND part_num = '3002'",
                (first_set_id,),
            ).fetchone()["id"]
        response = self.client.post(
            f"/parts/{complete_part_id}/missing",
            data={"missing_quantity": "0", "return_to": "pieces"},
        )
        self.assertEqual(response.headers["Location"], "/pieces")
        missing_page = self.client.get("/manquantes")
        self.assertEqual(missing_page.status_code, 200)
        self.assertNotIn(b"Brique 2 x 4", missing_page.data)
        self.client.post(f"/sets/{first_set_id}/collect")
        missing_page = self.client.get("/manquantes")
        self.assertIn(b"Brique 2 x 4", missing_page.data)
        self.assertNotIn(b"Brique 2 x 3", missing_page.data)
        remaining_to_gather = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn("31145-1", remaining_to_gather)
        self.assertIn("×2", remaining_to_gather)
        self.assertIn("×3", remaining_to_gather)

    def test_color_sections_show_total_missing_and_collapse_when_complete(self):
        set_id = self.add_set_and_part()
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn('data-color-missing>3</strong>', page)
        self.assertIn('data-color-group data-missing="3" open', page)
        self.assertIn('name="mark_complete"', page)

        with legolist.database() as connection:
            part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ?", (set_id,)
            ).fetchone()["id"]
        response = self.client.post(
            f"/parts/{part_id}/missing",
            data={"return_to": "pieces", "mark_complete": "1"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["missing"], 0)

    def test_gathering_parts_keep_sort_order_with_completed_parts_last(self):
        set_id = self.add_set_and_part()
        with legolist.database() as connection:
            connection.executemany(
                """
                INSERT INTO set_parts
                    (set_id, part_num, part_name, color_id, color_name, quantity, missing_quantity)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (set_id, "a", "Alpha", 4, "Rouge", 4, 0),
                    (set_id, "b", "Beta", 4, "Rouge", 2, 1),
                    (set_id, "c", "Charlie", 4, "Rouge", 1, 0),
                    (set_id, "d", "Delta", 4, "Rouge", 5, 2),
                    (set_id, "e", "Echo", 11, "Noir", 1, 1),
                ],
            )
            part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ? AND part_num = 'b'",
                (set_id,),
            ).fetchone()["id"]

        def red_cards(sort="color"):
            page = self.client.get(f"/pieces?color=Rouge&sort={sort}").get_data(as_text=True)
            return re.findall(
                r'<article class="part-tile piece-card[^"]*" data-gathering-order="(\d+)">'
                r'.*?<div class="piece-card-heading">\s*<strong>([^<]+)</strong>',
                page,
                re.DOTALL,
            )

        # Un seul ordre de tri pour tous les écrans : la référence identifie
        # la pièce. Tri couleur : manquantes d'abord (référence, puis nom),
        # puis trouvées en dernier — l'indice de rassemblement suit l'ordre
        # de tri, pas l'ordre affiché.
        self.assertEqual(
            red_cards(), [("0", "3001"), ("2", "b"), ("4", "d"), ("1", "a"), ("3", "c")]
        )
        # Charte tri type : au sein du dossier, la référence réunit toutes les
        # couleurs d'une même pièce — sans « trouvées en dernier », qui
        # écarterait les couleurs d'une même pièce.
        self.assertEqual(
            red_cards("type"),
            [("0", "3001"), ("1", "a"), ("2", "b"), ("3", "c"), ("4", "d")],
        )

        response = self.client.post(
            f"/parts/{part_id}/missing",
            data={"return_to": "pieces", "mark_complete": "1"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        self.assertEqual(response.get_json()["part_missing"], 0)
        self.assertEqual(
            red_cards(), [("0", "3001"), ("4", "d"), ("1", "a"), ("2", "b"), ("3", "c")]
        )
        self.client.post(
            f"/parts/{part_id}/missing",
            data={"return_to": "pieces", "change": "1"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        self.assertEqual(red_cards()[0], ("0", "3001"))

    def test_type_sort_groups_by_category_then_minifigs(self):
        set_id = self.add_set_and_part()          # 3001 rouge, pièce du set
        with legolist.database() as connection:
            connection.executemany(
                """
                INSERT INTO set_parts
                    (set_id, part_num, part_name, color_id, color_name,
                     quantity, missing_quantity, item_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (set_id, "a", "Alpha", 4, "Rouge", 4, 0, "part"),
                    (set_id, "f", "Torso", 4, "Rouge", 1, 0, "minifig"),
                    (set_id, "g", "Zed", 11, "Noir", 1, 0, "part"),
                ],
            )
        # Catégories Rebrickable réelles : 3001, Alpha et Zed sont des « Bricks ».
        self.seed_part_category("3001", 1, "Bricks")
        self.seed_part_category("a", 1, "Bricks")
        self.seed_part_category("g", 1, "Bricks")
        page = self.client.get("/pieces?sort=type").get_data(as_text=True)
        # Dossiers de type : la catégorie réelle puis Figurines, glyphes à la
        # place des pastilles de couleur.
        self.assertIn('<span class="group-glyph mdi mdi-package-variant" aria-hidden="true"></span>', page)
        self.assertIn('<span class="group-glyph mdi mdi-puzzle" aria-hidden="true"></span>', page)
        self.assertIn("<h3>Bricks</h3>", page)
        self.assertIn("<h3>Figurines</h3>", page)
        # Ordre : dossier Bricks (catégorie) avant Figurines. Au sein du
        # dossier, la référence identifie la pièce — 3001, Alpha, Zed —
        # quelle que soit sa couleur ou si elle est déjà trouvée.
        self.assertLess(page.index(">3001<"), page.index(">Alpha<"))
        self.assertLess(page.index(">Alpha<"), page.index(">Zed<"))
        self.assertLess(page.index(">Zed<"), page.index(">Torso<"))
        # Le compteur annonce des types, pas des couleurs.
        self.assertIn('data-group-word="type"', page)
        self.assertIn("2 types", page)

    def test_sort_select_offers_only_color_and_type(self):
        self.add_set_and_part()
        for url in ("/pieces", "/manquantes"):
            page = self.client.get(url).get_data(as_text=True)
            self.assertIn('<option value="type"', page)
            self.assertNotIn("Nom de la pièce", page)
            self.assertNotIn("À trouver d'abord", page)
            self.assertNotIn(">Quantité</option>", page)

    def test_missing_quantity_can_be_set_per_set_from_piece_list(self):
        first_set_id = self.add_set_and_part()
        self.client.post("/sets", data={"set_num": "31145", "title": "Le dragon rouge"})
        with legolist.database() as connection:
            second_set_id = connection.execute(
                "SELECT id FROM sets WHERE set_num = '31145-1'"
            ).fetchone()["id"]
        self.client.post(
            f"/sets/{second_set_id}/parts",
            data={
                "part_num": "3001",
                "part_name": "Brique 2 x 4",
                "color_id": "4",
                "color_name": "Rouge",
                "quantity": "2",
            },
        )
        with legolist.database() as connection:
            first_part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ?", (first_set_id,)
            ).fetchone()["id"]
            second_part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ?", (second_set_id,)
            ).fetchone()["id"]

        page = self.client.get("/pieces")
        self.assertIn(b"set-step-button", page.data)
        self.assertIn(b"part-missing-total", page.data)
        self.assertIn(b'class="parts-grid"', page.data)
        self.assertIn(b'class="part-tile piece-card"', page.data)
        self.assertIn(b'class="piece-card-heading"', page.data)
        self.assertIn(b'class="piece-set-list"', page.data)
        self.assertNotIn(b'class="piece-card-name"', page.data)
        self.assertIn(b"Le dragon rouge", page.data)
        self.assertNotIn(b"QUANTIT\xc3\x89 TOTALE", page.data)
        self.assertNotIn(b"\xc3\x80 TROUVER", page.data)
        response = self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "missing_quantity": "1"},
        )
        self.assertEqual(response.headers["Location"], "/pieces")
        with legolist.database() as connection:
            first_part = connection.execute(
                "SELECT quantity, missing_quantity FROM set_parts WHERE id = ?",
                (first_part_id,),
            ).fetchone()
            second_part = connection.execute(
                "SELECT quantity, missing_quantity FROM set_parts WHERE id = ?",
                (second_part_id,),
            ).fetchone()
        self.assertEqual(first_part["missing_quantity"], 1)
        self.assertEqual(second_part["missing_quantity"], 2)

        self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "missing_quantity": "0"},
        )
        with legolist.database() as connection:
            first_part = connection.execute(
                "SELECT quantity, missing_quantity FROM set_parts WHERE id = ?",
                (first_part_id,),
            ).fetchone()
        self.assertEqual(first_part["missing_quantity"], 0)
        completed_page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn('set-status-form is-complete', completed_page)

        self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "change": "-1"},
        )
        self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "change": "1"},
        )
        with legolist.database() as connection:
            first_part = connection.execute(
                "SELECT quantity, missing_quantity FROM set_parts WHERE id = ?",
                (first_part_id,),
            ).fetchone()
        self.assertEqual(first_part["missing_quantity"], 1)

        self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "change": "2"},
        )
        with legolist.database() as connection:
            first_part = connection.execute(
                "SELECT missing_quantity FROM set_parts WHERE id = ?",
                (first_part_id,),
            ).fetchone()
        self.assertEqual(first_part["missing_quantity"], 1)

        self.client.post(
            f"/parts/{first_part_id}/missing",
            data={"return_to": "pieces", "missing_quantity": "0"},
        )
        self.client.post(f"/sets/{first_set_id}/collect")
        self.assertNotIn(
            f'class="set-card" data-set-id="{first_set_id}"'.encode(),
            self.client.get("/pieces").data,
        )
        self.assertIn(b"10312-1", self.client.get("/sets").data)
        self.assertNotIn(b"Brique 2 x 4", self.client.get("/manquantes").data)

    def test_piece_quantity_button_request_returns_json_without_page_redirect(self):
        set_id = self.add_set_and_part()
        with legolist.database() as connection:
            part_id = connection.execute(
                "SELECT id FROM set_parts WHERE set_id = ?", (set_id,)
            ).fetchone()["id"]

        response = self.client.post(
            f"/parts/{part_id}/missing",
            data={"return_to": "pieces", "change": "-1"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.is_json)
        self.assertNotIn("Location", response.headers)
        self.assertEqual(
            response.get_json(),
            {
                "missing": 2,
                "quantity": 3,
                "part_missing": 2,
                "total_missing": 2,
                "set_id": set_id,
                "set_missing": 2,
                "gathering_complete": False,
            },
        )
