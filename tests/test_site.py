"""Site : routes, styles, couche dynamique.

Chaque test pilote l'app par son client de test, sur une base temporaire.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from brickbuddy.flask_app import app
import app as legolist
from testbase import SuiteTests

class SiteTests(SuiteTests):
    def test_pages_build_keeps_a_vitrine_and_moves_the_demo_under_demo(self):
        from scripts import build_demo

        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "_site"
            build_demo.build(output, "")
            vitrine = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="demo/"', vitrine)
            self.assertIn("Essaye l'atelier", vitrine)
            self.assertTrue((output / "site.css").exists())
            self.assertTrue((output / "screenshots/mes-sets.png").exists())
            self.assertTrue((output / "demo/index.html").exists())
            self.assertTrue((output / "demo/static/css/base.css").exists())
            self.assertTrue((output / "assets/runtime.js").exists())
            markup = (output / "demo/pieces/index.html").read_text(encoding="utf-8")
            self.assertIn("/assets/data.js", markup)
            self.assertIn("/demo/static/css/base.css", markup)
            self.assertNotIn("/demo/images/", markup)

    def test_home_shows_the_collection_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn("Ma collection", page)
        # L'accueil est la page d'entrée : il mène à chaque écran de la collection.
        for path in ("/sets", "/pieces", "/inventaire", "/manquantes", "/parametres"):
            self.assertIn(f'href="{path}"', page)
        self.assertEqual(self.client.get("/sets").status_code, 200)
        self.assertEqual(self.client.get("/inventaire").status_code, 200)
        self.assertEqual(self.client.get("/manquantes").status_code, 200)

    def test_sidebar_ends_with_settings_then_logout(self):
        page = self.client.get("/pieces").get_data(as_text=True)
        # La note et le profil du bas du menu ne servaient à rien : ils ont disparu.
        self.assertNotIn('class="sidebar-note"', page)
        self.assertNotIn('class="profile"', page)
        self.assertIn('class="sidebar-bottom"', page)
        self.assertLess(page.index('href="/parametres"'), page.index('action="/logout"'))

    def test_filters_are_collapsible_with_a_title(self):
        for path in ("/pieces", "/inventaire", "/manquantes"):
            page = self.client.get(path).get_data(as_text=True)
            self.assertIn('<details class="toolbar-card filters-panel"', page)
            self.assertIn("<summary>Filtres <span class=\"collection-set-chevron\"", page)
            self.assertNotIn('>Appliquer</button>', page)
            self.assertNotIn(">Effacer</a>", page)
        scripts = self.client.get("/static/js/core.js").get_data(as_text=True)
        self.assertIn("filter-form", scripts)
        self.assertIn("requestSubmit()", scripts)

    def test_topbar_carries_the_page_intro(self):
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn('class="topbar-intro"', page)
        self.assertIn("<h1 data-page-title>Pièces à réunir</h1>", page)
        self.assertIn("Choisis les sets dont tu recherches les pièces.", page)
        self.assertNotIn('class="page-intro"', page)
        self.assertNotIn("MON ATELIER", page)

    def test_buildable_page_and_routes_are_removed(self):
        for path in (
            "/sets-constructibles",
            "/sets-constructibles/recherche",
            "/sets-constructibles/analyser",
        ):
            response = (
                self.client.get(path)
                if path == "/sets-constructibles"
                else self.client.post(path)
            )
            self.assertEqual(response.status_code, 404, path)

        page = self.client.get("/pieces")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b"Sets constructibles", page.data)

        with legolist.database() as connection:
            cache_tables = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name LIKE 'buildable_%'
                """
            ).fetchall()
        self.assertEqual(cache_tables, [])

    def test_health_endpoint_checks_database_and_returns_json(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_pages_load_the_variables_then_the_shared_sheets_then_the_page(self):
        page = self.client.get("/pieces").get_data(as_text=True)
        # variables.css porte les couleurs, les feuilles partagées le layout et
        # les composants, la feuille de l'écran vient après, le responsive en dernier.
        for sheet in (
            "css/fonts.css",
            "css/variables.css",
            "css/critical.css",
            "css/base.css",
            "css/layout.css",
            "css/components.css",
            "css/pieces.css",
            "css/responsive.css",
        ):
            self.assertIn(f"static/{sheet}", page)
        self.assertLess(page.index("css/variables.css"), page.index("css/base.css"))
        self.assertLess(page.index("css/components.css"), page.index("css/pieces.css"))
        self.assertLess(page.index("css/pieces.css"), page.index("css/responsive.css"))
        # Les polices et les feuilles restent locales ; font-display gère leur chargement.
        self.assertNotIn('media="print"', page)
        self.assertNotIn("fonts.googleapis.com", page)
        self.assertNotIn("fonts.gstatic.com", page)
        # Aucun gabarit n'écrit de CSS : tout vit dans les feuilles.
        self.assertNotIn("<style", page)
        for script in (
            "js/core.js", "js/inventory.js", "js/instructions.js", "js/images.js",
            "js/highcharts.js", "js/dashboard.js",
        ):
            self.assertIn(f"static/{script}", page)
        # core.js est chargé en premier, Highcharts avant le module qui l'utilise.
        self.assertLess(page.index("js/core.js"), page.index("js/instructions.js"))
        self.assertLess(page.index("js/highcharts.js"), page.index("js/dashboard.js"))
        charts = self.client.get("/static/js/dashboard.js").get_data(as_text=True)
        self.assertIn('pointFormat: "{point.name} · {point.y} ({point.percentage:.0f} %)"', charts)
        self.assertIn('headerFormat: ""', charts)
        # L'écran de connexion charge les feuilles partagées et la sienne, pas celles des écrans.
        anonymous = app.test_client()
        login = anonymous.get("/login").get_data(as_text=True)
        for sheet in ("css/fonts.css", "css/variables.css", "css/base.css", "css/layout.css", "css/login.css"):
            self.assertIn(f"static/{sheet}", login)
        self.assertNotIn("css/pieces.css", login)
        self.assertNotIn("<style", login)
        self.assertNotIn("fonts.googleapis.com", login)
        self.assertNotIn("fonts.gstatic.com", login)

    def test_fonts_are_bundled_locally_with_latin_and_extended_latin_subsets(self):
        response = self.client.get("/static/css/fonts.css")
        self.assertEqual(response.status_code, 200)
        css = response.get_data(as_text=True)
        response.close()
        self.assertNotIn("fonts.googleapis.com", css)
        self.assertNotIn("fonts.gstatic.com", css)
        self.assertEqual(css.count("@font-face"), 4)
        self.assertEqual(css.count("font-weight: 400 800"), 2)
        self.assertEqual(css.count("font-weight: 500 700"), 2)
        self.assertEqual(css.count("font-display: swap"), 4)
        for family in ("dm-sans", "space-grotesk"):
            for subset in ("latin", "latin-ext"):
                path = f"../fonts/{family}-{subset}.woff2"
                self.assertIn(path, css)
                font = self.client.get(f"/static/fonts/{family}-{subset}.woff2")
                self.assertEqual(font.status_code, 200)
                self.assertTrue(font.data.startswith(b"wOF2"))
                font.close()
        self.assertEqual(css.count("unicode-range: U+0000-00FF"), 2)
        self.assertEqual(css.count("unicode-range: U+0100-02BA"), 2)

    def test_mobile_nav_is_a_burger_menu(self):
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('class="nav-toggle"', page)
        self.assertIn('aria-controls="main-nav"', page)
        scripts = self.client.get("/static/js/core.js").get_data(as_text=True)
        self.assertIn(".nav-toggle", scripts)
        self.assertIn("closeMobileNav", scripts)

    def test_verify_set_reachable_from_the_navigation(self):
        page = self.client.get("/inventaire").get_data(as_text=True)
        nav = page.split('class="main-nav"')[1].split("</nav>")[0]
        self.assertIn('href="/inventaire/verifier"', nav)
        self.assertIn("Vérifier un set", nav)
        main = page.split('class="content-area"')[1]
        self.assertNotIn("Vérifier un set", main)
        self.assertIn('class="stock-quick-row"', main)
        self.assertIn('class="stock-optional-row"', main)

    def test_filters_and_writes_update_without_reloading_the_page(self):
        self.add_set_and_part()
        pieces = self.client.get("/pieces").get_data(as_text=True)
        # La zone que la couche commune remplace, et la déconnexion qui reste
        # une navigation normale (elle doit vider la session).
        self.assertIn('class="content-area" data-page-results', pieces)
        self.assertIn('<form action="/logout" method="post" data-static>', pieces)
        inventory_page = self.client.get("/inventaire").get_data(as_text=True)
        self.assertIn('class="origin-chip is-active" data-dynamic', inventory_page)
        self.assertIn('class="filter-form" method="get" action="/manquantes"', self.client.get("/manquantes?sort=missing").get_data(as_text=True))
        scripts = self.client.get("/static/js/core.js").get_data(as_text=True)
        self.assertIn('[data-page-results]', scripts)
        self.assertIn('matches("[data-static]")', scripts)
        self.assertIn('a[data-dynamic]', scripts)
        # La popin de confirmation est son propre comportement : son formulaire
        # `method="dialog"` ferme le <dialog>, ce n'est pas une action sur la page.
        self.assertIn('matches("[method=\\"dialog\\"]")', scripts)
        self.assertIn('<form method="dialog"', pieces)
        # Une action en JSON redemande la page : les compteurs suivent, sans rechargement.
        self.assertIn("async function refreshCurrentPage()", scripts)
        self.assertIn("await refreshCurrentPage()", self.client.get("/static/js/inventory.js").get_data(as_text=True))
        # Rien ne recharge la page d'elle-même : aucune relève ne la redemande.
        self.assertNotIn("watchPriceRefresh", scripts)
        self.assertNotIn("watchBackgroundRefresh", scripts)
