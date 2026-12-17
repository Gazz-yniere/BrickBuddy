"""Sachets des sets : pièces par sachet, relues depuis Bricks Per Bag et gardées en base."""

from unittest.mock import patch
from brickbuddy import bags
from brickbuddy import inventory
import app as legolist
from testbase import SuiteTests

PAYLOAD = {
    "bags": [
        {"bagNumber": "10", "leftover": False, "virtual": False, "parts": [
            {"part_ex_id": "3001", "color_id": 4, "colorName": "Red", "quantity": 2, "name": "Brick 2 x 4"},
        ]},
        {"bagNumber": "2", "leftover": False, "virtual": False, "parts": [
            {"part_ex_id": "3023", "color_id": 15, "colorName": "White", "quantity": 1, "name": "Plate 1 x 2"},
        ]},
        {"bagNumber": "Extra", "leftover": True, "virtual": False, "parts": [
            {"part_ex_id": "3065a", "color_id": 4, "colorName": "Red", "quantity": 1, "name": "Brick 1 x 2"},
        ]},
    ]
}

# Un sachet unique aux quatre pièces de comparaison du tri : deux pièces owned
# (rouge et bleu), une rouge hors inventaire, une blanche hors inventaire.
SORT_PAYLOAD = {
    "bags": [{"bagNumber": "1", "leftover": False, "virtual": False, "parts": [
        {"part_ex_id": "3001", "color_id": 4, "colorName": "Red", "quantity": 2, "name": "Brick 2 x 4"},
        {"part_ex_id": "3005", "color_id": 5, "colorName": "Blue", "quantity": 1, "name": "Brick 1 x 1"},
        {"part_ex_id": "3065a", "color_id": 4, "colorName": "Red", "quantity": 1, "name": "Brick 1 x 2"},
        {"part_ex_id": "3023", "color_id": 15, "colorName": "White", "quantity": 1, "name": "Plate 1 x 2"},
    ]}],
}


@patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true"})
class SachetsTests(SuiteTests):
    def test_parse_orders_numeric_bags_then_labels(self):
        parsed = bags.parse_bags_payload(PAYLOAD)
        self.assertEqual([bag["bag_number"] for bag in parsed], ["2", "10", "Extra"])
        self.assertTrue(parsed[2]["leftover"])
        self.assertEqual(parsed[0]["parts"][0]["part_num"], "3023")
        self.assertEqual(parsed[0]["parts"][0]["color_name"], "White")

    def test_refresh_saves_and_shows_bags_on_build_page(self):
        set_id = self.add_set_and_part()
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(PAYLOAD)):
            response = self.client.post(
                f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            count = connection.execute("SELECT COUNT(*) AS n FROM set_bags").fetchone()["n"]
            part = connection.execute(
                "SELECT part_num, color_name FROM set_bag_parts WHERE bag_number = '2'"
            ).fetchone()
        self.assertEqual(count, 3)
        self.assertEqual(part["part_num"], "3023")
        page = self.client.get(f"/sets/{set_id}/notices").get_data(as_text=True)
        self.assertIn("Sachet 2", page)
        self.assertIn("Sachet 10", page)
        self.assertIn("Hors sachets (Extra)", page)
        self.assertIn("3023", page)

    def test_refresh_without_bags_reports_no_sachets(self):
        set_id = self.add_set_and_part()
        with patch.object(bags, "fetch_set_bags", return_value=[]):
            response = self.client.post(
                f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        # La relève qui ne trouve rien renvoie la page avec ?sachets=absents :
        # la popin d'info le dit, le message discret de la pile ne suffit pas.
        self.assertIn("sachets=absents", response.headers["Location"])
        page = self.client.get(
            f"/sets/{set_id}/notices?sachets=absents"
        ).get_data(as_text=True)
        self.assertIn('id="info-dialog"', page)
        self.assertIn("Aucun sachet pour ce set", page)
        # La popin ne porte plus de carré décoratif sans rôle.
        self.assertNotIn("info-dialog-icon", page)
        # Sans le paramètre, la vue Sachets garde son état vide discret.
        plain = self.client.get(f"/sets/{set_id}/notices").get_data(as_text=True)
        self.assertIn("Aucun sachet enregistré", plain)

    def test_bags_are_shared_between_copies_of_a_set(self):
        set_id = self.add_set_and_part()
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(PAYLOAD)):
            self.client.post(f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"})
        self.client.post(f"/sets/{set_id}/duplicate", data={"return_to": "pieces"})
        with legolist.database() as connection:
            copy = connection.execute(
                "SELECT id FROM sets WHERE set_num = '10312-1' AND id != ?", (set_id,)
            ).fetchone()
        page = self.client.get(f"/sets/{copy['id']}/notices").get_data(as_text=True)
        self.assertIn("Sachet 2", page)

    def test_fetch_disabled_raises(self):
        # Le bouchon par défaut du socle est retiré : ce test appelle la vraie fonction.
        self.bags_patcher.stop()
        self.addCleanup(self.bags_patcher.start)
        with patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "false"}):
            with self.assertRaises(RuntimeError):
                bags.fetch_set_bags("10312-1")

    def test_manual_entry_creates_bag_and_part(self):
        set_id = self.add_set_and_part()
        self.client.post(
            f"/sets/{set_id}/bags/pieces/ajouter",
            data={"csrf_token": "test-csrf-token", "bag": "1", "part_num": "3001",
                  "color_name": "Red", "quantity": "2", "part_name": "Brick 2 x 4"},
        )
        with legolist.database() as connection:
            bag = connection.execute("SELECT bag_number FROM set_bags").fetchone()
            part = connection.execute(
                "SELECT part_num, quantity, color_name FROM set_bag_parts").fetchone()
        self.assertEqual(bag["bag_number"], "1")
        self.assertEqual(part["part_num"], "3001")
        self.assertEqual(part["quantity"], 2)
        page = self.client.get(f"/sets/{set_id}/notices").get_data(as_text=True)
        self.assertIn("Sachet 1", page)
        self.assertIn("3001", page)

    def test_manual_remove_part_and_bag(self):
        set_id = self.add_set_and_part()
        self.client.post(
            f"/sets/{set_id}/bags/pieces/ajouter",
            data={"csrf_token": "test-csrf-token", "bag": "2", "part_num": "3023",
                  "color_name": "White", "quantity": "1", "part_name": "Plate 1 x 2"},
        )
        self.client.post(
            f"/sets/{set_id}/bags/pieces/supprimer",
            data={"csrf_token": "test-csrf-token", "bag": "2", "part_num": "3023", "color_id": "0"},
        )
        with legolist.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) AS n FROM set_bag_parts").fetchone()["n"], 0)
        self.client.post(
            f"/sets/{set_id}/bags/supprimer",
            data={"csrf_token": "test-csrf-token", "bag": "2"},
        )
        with legolist.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) AS n FROM set_bags").fetchone()["n"], 0)

    # --- « Mes sets » : les sachets interrogés à l'ajout, affichés sur la carte ---

    def test_add_set_queries_bags(self):
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(PAYLOAD)):
            response = self.client.post("/sets", data={"set_num": "10312", "return_to": "sets"})
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            count = connection.execute("SELECT COUNT(*) AS n FROM set_bags").fetchone()["n"]
        self.assertEqual(count, 3)

    def test_add_set_survives_bags_failure(self):
        with patch.object(bags, "fetch_set_bags", side_effect=RuntimeError("injouable")):
            response = self.client.post("/sets", data={"set_num": "10312", "return_to": "sets"})
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) AS n FROM set_bags").fetchone()["n"], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) AS n FROM sets").fetchone()["n"], 1)

    def _collected_set_with_bags(self):
        set_id = self.add_set_and_part()
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(PAYLOAD)):
            self.client.post(
                f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        self.client.post(f"/sets/{set_id}/collect")
        return set_id

    def test_parts_view_groups_by_type_when_bags_sort_is_type(self):
        set_id = self._collected_set_with_bags()
        # Catégorie Rebrickable réelle pour la pièce du set : le dossier de tri
        # porte son nom, pas un nom inventé.
        self.seed_part_category("3001", 1, "Bricks")
        page = self.client.get(f"/sets/{set_id}?vue=parts&bag_sort=type").get_data(as_text=True)
        parts_html = page[page.index('<div data-set-view="parts"'):]
        # Dossiers de type : la catégorie des pièces du set puis les pièces
        # hors inventaire, glyphes à la place des pastilles de couleur.
        self.assertIn('<span class="group-glyph mdi mdi-package-variant" aria-hidden="true"></span>', parts_html)
        self.assertIn('<span class="group-glyph mdi mdi-package-off-outline" aria-hidden="true"></span>', parts_html)
        self.assertIn("<h3>Bricks</h3>", parts_html)
        self.assertIn("<h3>Hors inventaire</h3>", parts_html)
        self.assertLess(parts_html.index(">Brique 2 x 4<"), parts_html.index(">Plate 1 x 2<"))
        # Sans bag_sort, la vue Pièces garde ses dossiers de couleurs.
        color_html = self.client.get(f"/sets/{set_id}?vue=parts").get_data(as_text=True)
        color_html = color_html[color_html.index('<div data-set-view="parts"'):]
        self.assertNotIn("group-glyph", color_html)
        self.assertIn("<h3>Red</h3>", color_html)

    def test_set_card_shows_bag_badge(self):
        self._collected_set_with_bags()
        page = self.client.get("/sets").get_data(as_text=True)
        self.assertIn("set-tile-badge is-bags", page)
        self.assertIn("3 sachets", page)

    def test_fragment_switches_between_parts_and_bags(self):
        set_id = self._collected_set_with_bags()
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        self.assertIn("data-set-view-button", fragment)
        self.assertIn('data-set-view="parts"', fragment)
        self.assertIn('data-set-view="bags"', fragment)
        self.assertIn("Sachet 2", fragment)
        self.assertIn("Sachet 10", fragment)
        self.assertIn("Hors sachets (Extra)", fragment)
        self.assertIn("3023", fragment)

    def test_fragment_without_bags_has_no_switch(self):
        # 75273 n'est pas couvert par la source : aucun sachet, aucune bascule.
        response = self.client.post("/sets", data={"set_num": "75273", "return_to": "sets"})
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            set_id = connection.execute(
                "SELECT id FROM sets WHERE set_num = '75273-1'"
            ).fetchone()["id"]
        self.client.post(f"/sets/{set_id}/collect")
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        self.assertNotIn("data-set-view-button", fragment)
        self.assertNotIn('data-set-view="bags"', fragment)

    def test_set_tile_meta_line_counts_bags_and_pieces(self):
        self._collected_set_with_bags()  # 3 sachets, 3 pièces (10312-1)
        page = self.client.get("/sets").get_data(as_text=True)
        self.assertIn("<strong>3</strong> sachet", page)
        self.assertIn("<strong>3</strong> pièces", page)
        self.assertIn("#10312-1", page)

    def test_bags_view_renders_the_same_part_tiles_as_the_rest_of_the_site(self):
        set_id = self._collected_set_with_bags()
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        bags_html = fragment[fragment.index('<div class="set-bag-view" data-set-view="bags">'):]
        self.assertIn("part-tile bag-tile", bags_html)
        # Le squelette unique des tuiles : nom en bandeau sur le visuel, ligne
        # de titre (référence + quantité du sachet), ligne de couleur.
        self.assertIn("part-image-label", bags_html)
        self.assertIn("piece-card-heading", bags_html)
        self.assertIn("bag-tile-qty", bags_html)
        self.assertIn("part-tile-color", bags_html)
        self.assertIn(">2×<", bags_html)
        self.assertNotIn("bag-tile-label", bags_html)
        # Vue de tri en lecture seule : aucune pièce n'y est modifiée, le suivi
        # vit dans la vue « Pièces ».
        self.assertNotIn("set-status-form", bags_html)
        self.assertNotIn("minifig-part-status-form", bags_html)
        # Aucune tuile de sachet n'est grisée : la classe part-done (qui fonce
        # l'image des pièces trouvées) ne vit que dans la vue « Pièces ».
        self.assertNotIn("part-done", bags_html)
        self.assertNotIn("bag-parts", fragment)

    def test_detail_page_offers_parts_bags_and_notices_views(self):
        set_id = self._collected_set_with_bags()
        page = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        self.assertIn('data-set-view-button="parts"', page)
        self.assertIn('data-set-view-button="bags"', page)
        self.assertIn('data-set-view-button="notices"', page)
        self.assertIn('<div class="set-notices-view" data-set-view="notices" hidden>', page)
        self.assertIn("Notices du set", page)          # le panneau des notices
        self.assertIn("data-set-parts-id", page)       # la bascule survit aux actions

    def test_bag_parts_missing_from_the_inventory_join_the_pieces_view(self):
        set_id = self._collected_set_with_bags()
        # 3001 rouge est dans l'inventaire ; 3023 blanc n'y est pas (sachet 2).
        detail = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        parts_view = detail[detail.index('<div data-set-view="parts"'):]
        parts_view = parts_view[:parts_view.index('<div class="set-bag-view"')]
        self.assertIn("3023", parts_view)
        # Charte : la tuile ne porte plus la puce « n× dans les sachets » ;
        # la référence vient du titre de la tuile unifiée.
        self.assertIn(">3023</strong>", parts_view)
        self.assertNotIn("dans les sachets", parts_view)
        # La pièce appariée garde ses boutons ; la pièce absente n'en a pas.
        self.assertIn("set-status-form collection-part-controls", parts_view)
        self.assertEqual(parts_view.count("set-status-form collection-part-controls"), 1)

    def test_bag_part_that_is_a_minifig_component_does_not_duplicate_the_pieces_view(self):
        # Les cheveux d'une figurine livrés dans un sachet : la pièce de sachet
        # retrouve le composant déjà suivi dans le panneau de la figurine, au
        # lieu de dupliquer la pièce dans la liste des pièces du set.
        set_id = self._collected_set_with_bags()
        payload = {"bags": [{"bagNumber": "1", "leftover": False, "virtual": False, "parts": [
            {"part_ex_id": "62711", "color_id": 4, "colorName": "Red", "quantity": 1,
             "name": "Hair Short Bob Cut"},
        ]}]}
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(payload)):
            self.client.post(
                f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        with legolist.database() as connection:
            connection.execute(
                """
                INSERT INTO set_parts
                    (set_id, part_num, part_name, color_id, color_name,
                     quantity, missing_quantity, item_type)
                VALUES (?, 'fig-000123', 'Figurine test', 0, 'Figurine', 1, 1, 'minifig')
                """,
                (set_id,),
            )
            inventory.replace_set_minifig_parts(
                connection,
                set_id,
                [{"fig_num": "fig-000123", "part_num": "62711",
                  "part_name": "Hair Short Bob Cut",
                  "color_id": 4, "color_name": "Red", "quantity": 1}],
            )
            comp_id = connection.execute(
                "SELECT id FROM minifig_parts WHERE set_id = ?", (set_id,)
            ).fetchone()["id"]
        detail = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        parts_view = detail[detail.index('<div data-set-view="parts"'):]
        parts_view = parts_view[:parts_view.index('<div class="set-bag-view"')]
        # La vue « Pièces » suit les cheveux dans le panneau de la figurine…
        self.assertIn(f"/minifig-parts/{comp_id}/status", parts_view)
        # …et aucune carte isolée « dans les sachets » ne les duplique.
        self.assertNotIn("dans les sachets", parts_view)
        # La vue « Sachets » montre la tuile du composant, en lecture seule :
        # le suivi du composant vit dans le panneau de la figurine.
        bags_view = detail[detail.index('<div class="set-bag-view"'):]
        self.assertIn("62711", bags_view)
        self.assertIn(">1×<", bags_view)
        self.assertNotIn("minifig-part-status-form", bags_view)

    def test_bag_part_matching_an_inventory_variant_does_not_duplicate(self):
        # Bricks Per Bag désigne la « Seat / Chair 2 x 2 » par 4079 ; l'inventaire
        # du set la porte sous sa variante 4079b. La pièce de sachet retrouve la
        # carte de l'inventaire (même famille de référence), sans carte isolée.
        set_id = self.add_set_and_part()
        with legolist.database() as connection:
            connection.execute(
                """
                INSERT INTO set_parts
                    (set_id, part_num, part_name, color_id, color_name,
                     quantity, missing_quantity, image_url, item_type)
                VALUES (?, '4079b', 'Seat / Chair 2 x 2 with Center Sprue Mark', 138,
                        'Reddish Brown', 2, 2, '', 'part')
                """,
                (set_id,),
            )
            connection.execute(
                "INSERT INTO set_bags (set_num, bag_number, leftover, virtual,"
                " fetched_at) VALUES ('10312-1', '1', 0, 0, 0)",
            )
            connection.execute(
                "INSERT INTO set_bag_parts (set_num, bag_number, part_num, color_id,"
                " color_name, quantity, part_name)"
                " VALUES ('10312-1', '1', '4079', 138, 'Reddish Brown', 2,"
                " 'Seat / Chair 2 x 2')",
            )
        detail = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        parts_view = detail[detail.index('<div data-set-view="parts"'):]
        parts_view = parts_view[:parts_view.index('<div class="set-bag-view"')]
        # La variante de l'inventaire garde sa carte et son suivi…
        self.assertIn("4079b", parts_view)
        self.assertIn("set-status-form collection-part-controls", parts_view)
        # …et aucune carte isolée « dans les sachets » ne la duplique.
        self.assertNotIn("dans les sachets", parts_view)
        # La vue « Sachets » montre la tuile du sachet, en lecture seule.
        bags_view = detail[detail.index('<div class="set-bag-view"'):]
        self.assertIn("4079", bags_view)
        self.assertIn(">2×<", bags_view)
        self.assertNotIn("set-status-form", bags_view)

    def test_detail_page_forms_return_to_the_detail_page(self):
        set_id = self._collected_set_with_bags()
        response = self.client.post(
            f"/sets/{set_id}/parts",
            data={"return_to": "set", "part_num": "3001", "part_name": "Brique",
                  "color_id": "4", "color_name": "Red", "quantity": "1"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith(f"/sets/{set_id}"))
        response = self.client.post(
            f"/sets/{set_id}/bags/pieces/ajouter",
            data={"csrf_token": "test-csrf-token", "return_to": "set", "bag": "7",
                  "part_num": "3001", "quantity": "1"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith(f"/sets/{set_id}"))

    def test_fragment_opens_on_the_bags_view_when_bags_exist(self):
        set_id = self._collected_set_with_bags()
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        self.assertIn('<div data-set-view="parts" hidden>', fragment)
        self.assertIn('<div class="set-bag-view" data-set-view="bags">', fragment)
        self.assertIn('data-set-view-button="bags" aria-pressed="true"', fragment)

    # --- Tour de la fiche : bandeau compact, gestion des sachets, alias ---

    def test_detail_page_banner_is_compact_and_has_no_image_carousel(self):
        set_id = self._collected_set_with_bags()
        page = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        # Bandeau compact : visuel réduit, référence collée au titre.
        self.assertIn("set-detail-head", page)
        self.assertIn("set-detail-media", page)
        self.assertIn('set-tile-ref" title="Référence 10312-1">#10312-1', page)
        # « n à trouver » partage la ligne de la jauge, pas une colonne isolée.
        self.assertIn("collection-progress-missing", page)
        # Plus de carrousel d'images sur la fiche du set (le dialogue d'agrandissement
        # global de base.html subsiste, mais la piste de vignes non).
        self.assertNotIn("set-gallery-track", page)

    def test_bag_management_lives_in_the_switcher_not_the_bag_view(self):
        set_id = self._collected_set_with_bags()
        page = self.client.get(f"/sets/{set_id}").get_data(as_text=True)
        # La relève et le tri sont sur la ligne de bascule ; la saisie manuelle
        # en icône + a disparu de l'interface.
        self.assertIn("set-view-tools", page)
        self.assertIn(f"/sets/{set_id}/bags/rafraichir", page)
        self.assertIn('name="bag_sort"', page)
        self.assertNotIn("bag-manual-toggle", page)
        # La vue « Sachets » n'a plus de rangée de gestion ni de « Retirer ».
        bags_html = page[page.index('<div class="set-bag-view"'):]
        self.assertNotIn("bag-manage", bags_html)
        self.assertNotIn(">Retirer</button>", bags_html)

    # --- Rangée repliée, tuiles de tri et choix du tri ---

    def _set_with_sortable_bag(self):
        set_id = self.add_set_and_part()          # 3001 rouge dans l'inventaire
        self.client.post(
            f"/sets/{set_id}/parts",
            data={"return_to": "set", "part_num": "3005", "part_name": "Brique 1 x 1",
                  "color_id": "5", "color_name": "Bleu", "quantity": "1"},
        )
        with patch.object(bags, "fetch_set_bags", return_value=bags.parse_bags_payload(SORT_PAYLOAD)):
            self.client.post(
                f"/sets/{set_id}/bags/rafraichir", data={"csrf_token": "test-csrf-token"}
            )
        return set_id

    def test_bag_row_shows_counts_and_thumbnail_strip(self):
        set_id = self._set_with_sortable_bag()
        page = self.client.get(f"/sets/{set_id}?vue=bags").get_data(as_text=True)
        bags_html = page[page.index('<div class="set-bag-view"'):]
        # Comptants de la rangée : références uniques et pièces du sachet.
        self.assertIn("<strong>4</strong> unique", bags_html)
        self.assertIn("<strong>5</strong> pièces", bags_html)
        # Bande de vignettes : une par pièce tant qu'elles tiennent en sept.
        thumbs = (bags_html.count('<img class="bag-row-thumb"')
                  + bags_html.count('<span class="bag-row-thumb'))
        self.assertEqual(thumbs, 4)
        self.assertNotIn("bag-row-more", bags_html)

    def test_bag_sort_select_lives_on_the_detail_page_only(self):
        set_id = self._set_with_sortable_bag()
        page = self.client.get(f"/sets/{set_id}?vue=bags").get_data(as_text=True)
        self.assertIn('<select name="bag_sort"', page)
        self.assertIn('<option value="color"', page)
        self.assertIn('<option value="type"', page)
        # Le fragment déplié dans « Mes sets » suit le tri par défaut, sans contrôle.
        fragment = self.client.get(f"/sets/{set_id}/pieces").get_data(as_text=True)
        self.assertNotIn("bag_sort", fragment)

    def test_bag_sort_groups_by_color_or_by_type(self):
        set_id = self._set_with_sortable_bag()
        color_html = self.client.get(f"/sets/{set_id}?vue=bags").get_data(as_text=True)
        color_html = color_html[color_html.index('<div class="set-bag-view"'):]
        type_html = self.client.get(
            f"/sets/{set_id}?vue=bags&bag_sort=type").get_data(as_text=True)
        type_html = type_html[type_html.index('<div class="set-bag-view"'):]
        # Tri par couleur : les deux rouges groupés, la référence identifie la
        # pièce dans le groupe (3001 avant 3065a).
        self.assertLess(color_html.index(">3001<"), color_html.index(">3065a<"))
        # Tri type : les pièces owned d'abord, par référence (3001 avant
        # 3005), puis les pièces hors inventaire.
        self.assertLess(type_html.index(">3001<"), type_html.index(">3005<"))
        self.assertLess(type_html.index(">3005<"), type_html.index(">3065a<"))

    def test_notices_alias_forces_the_notices_view_on_the_detail_page(self):
        set_id = self._collected_set_with_bags()
        page = self.client.get(f"/sets/{set_id}/notices").get_data(as_text=True)
        self.assertIn('data-set-initial-view="notices"', page)
        self.assertIn('<div class="set-notices-view" data-set-view="notices">', page)
        self.assertNotIn('<div class="set-notices-view" data-set-view="notices" hidden>', page)

    def test_detail_page_serves_a_set_only_being_gathered(self):
        # Le bouton « Construire » de « Pièces à réunir » mène à la fiche d'un
        # set seulement recherchés : elle sert, avec son retour vers /pieces.
        set_id = self.create_gathering_set("31145")
        page = self.client.get(f"/sets/{set_id}/notices?construire=1").get_data(as_text=True)
        self.assertIn('data-set-initial-view="notices"', page)
        self.assertIn('href="/pieces"', page)
        self.assertNotIn("← Mes sets", page)

    # --- Sets déjà en collection : vérification automatique des sachets ---

    def test_set_card_menu_offers_a_bag_refresh(self):
        set_id = self._collected_set_with_bags()
        page = self.client.get("/sets").get_data(as_text=True)
        self.assertIn("Récupérer les sachets", page)
        self.assertIn(f"/sets/{set_id}/bags/rafraichir", page)
        self.assertIn('name="return_to" value="sets"', page)

    def test_refresh_bags_from_sets_page_returns_to_sets(self):
        set_id = self._collected_set_with_bags()
        response = self.client.post(
            f"/sets/{set_id}/bags/rafraichir",
            data={"csrf_token": "test-csrf-token", "return_to": "sets"},
        )
        self.assertEqual(response.status_code, 302)
        location = response.headers["Location"]
        self.assertTrue(location.split("?")[0].endswith("/sets"))
        # Le bouchon du socle ne trouve aucun sachet : la popin d'info est
        # annoncée sur la page de retour.
        self.assertIn("sachets=absents", location)

    def test_bag_check_covers_collected_sets_without_bags(self):
        self._collected_set_with_bags()          # 10312-1 : a déjà des sachets
        self.create_collected_set("75192")       # collectionné, sans sachet
        self.client.post("/sets", data={"set_num": "21065"})  # pas collectionné
        calls = []

        def fake_fetch(set_num):
            calls.append(set_num)
            return []

        with patch.object(bags, "fetch_set_bags", side_effect=fake_fetch):
            bags.run_bag_check()
        self.assertEqual(calls, ["75192-1"])
        with legolist.database() as connection:
            checked = [row["set_num"] for row in connection.execute(
                "SELECT set_num FROM set_bag_checks"
            )]
        self.assertEqual(checked, ["75192-1"])

    def test_bag_check_does_not_recheck_a_set_checked_today(self):
        self.create_collected_set("75192")
        bags.run_bag_check()  # bouchon par défaut : aucune pièce, mais tracé
        calls = []
        with patch.object(bags, "fetch_set_bags", side_effect=lambda n: calls.append(n) or []):
            bags.run_bag_check()
        self.assertEqual(calls, [])

    def test_bag_check_traces_a_set_even_when_the_source_fails(self):
        self.create_collected_set("75192")
        with patch.object(bags, "fetch_set_bags", side_effect=RuntimeError("injouable")):
            bags.run_bag_check()
        with legolist.database() as connection:
            checked = connection.execute("SELECT set_num FROM set_bag_checks").fetchone()
        self.assertEqual(checked["set_num"], "75192-1")

    def test_sets_page_starts_the_bag_check(self):
        with patch.object(bags, "request_bag_check") as request:
            self.client.get("/sets")
        request.assert_called_once_with()