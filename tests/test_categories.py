"""Cache des catégories de pièces, sans appel réseau dans les tests."""

from unittest.mock import patch
from brickbuddy import categories
import app as legolist
from testbase import SuiteTests


@patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true"})
class CategoriesTests(SuiteTests):
    def setUp(self):
        super().setUp()
        self.categories_patcher.stop()
        self.addCleanup(self.categories_patcher.start)

    def test_categories_are_fetched_once_and_reused_from_the_cache(self):
        calls = []

        def fake_get(path):
            calls.append(path)
            if path.startswith("part_categories/"):
                return {"results": [{"id": 5, "name": "Plates"}, {"id": 9, "name": "Technic"}]}
            return {"results": [{"part_num": "3001", "part_cat_id": 5}]}

        with patch("brickbuddy.rebrickable.rebrickable_get", side_effect=fake_get):
            with legolist.database() as connection:
                names = categories.category_names(connection, ["3001"])
                again = categories.category_names(connection, ["3001"])
        self.assertEqual(names, {"3001": "Plates"})
        self.assertEqual(again, names)
        self.assertEqual(len([path for path in calls if path.startswith("parts/")]), 1)

    def test_unavailable_categories_fall_back_to_other(self):
        def fail(_path):
            raise RuntimeError("hors ligne")

        with patch("brickbuddy.rebrickable.rebrickable_get", side_effect=fail):
            with legolist.database() as connection:
                names = categories.category_names(connection, ["3001"])
        self.assertEqual(names, {"3001": "Autres"})
