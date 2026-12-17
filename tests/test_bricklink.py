"""BrickLink : l'inventaire d'un set sans clé Rebrickable.

Le flux RSC de `v2.bricklink.com/catalog/set/<n>/inventory` embarque les
lignes d'inventaire et la table des couleurs ; ces tests bouchonnent la
requête réseau et vérifient l'analyse puis son branchement dans l'application.
"""

from unittest.mock import patch
from brickbuddy import bricklink
import app as legolist
from testbase import SuiteTests


def _color(color_id, name, lego_name, hex_code):
    return (
        f'{{"cntGear":0,"cntInventory":1,"cntParts":1,"cntSets":1,"cntWanted":0,'
        f'"colorFamily":1,"colorType":1,"hexCode":"{hex_code}","id":{color_id},'
        f'"imgUrl":"https://img.bricklink.com/ItemImage/PT/{color_id}/3024.t2.png",'
        f'"isActive":true,"isExotic":false,"legoName":"{lego_name}","name":"{name}",'
        f'"sortOrder":8,"yearFrom":1957,"yearTo":2026}}'
    )


RSC_BODY = "\n".join([
    '1:"$Sreact.fragment"',
    _color(11, "Black", "Black - 26", "#2E2E2E"),
    _color(4, "Red", "Red - 4", "#C91A09"),
    '9:{"itemNo":"3001","itemName":"Brick 2 x 4","itemType":"Part","itemQty":2,"itemColorId":4}',
    '9:{"itemNo":"3001","itemName":"Brick 2 x 4","itemType":"Part","itemQty":3,"itemColorId":4}',
    '9:{"itemNo":"3023","itemName":"Plate 1 x 2","itemType":"Part","itemQty":1,"itemColorId":11}',
    '9:{"itemNo":"3065a","itemName":"Brick 1 x 2","itemType":"Part","itemQty":1,"itemColorId":99}',
    '9:{"itemNo":"sw0001","itemName":"Poe Dameron","itemType":"Minifigure","itemQty":1,"itemColorId":0}',
    '9:{"itemNo":"75273-1","itemName":"Poe Dameron\'s X-wing Fighter","itemType":"Set","itemQty":1,"itemColorId":11}',
])


@patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "true"})
class BrickLinkTests(SuiteTests):
    def test_normalize_set_num_adds_variant(self):
        self.assertEqual(bricklink.normalize_set_num("75273"), "75273-1")
        self.assertEqual(bricklink.normalize_set_num("75273-1"), "75273-1")

    def test_parse_color_table(self):
        colors = bricklink.parse_color_table(bricklink._unescape(RSC_BODY))
        self.assertEqual(colors[11], "Black")
        self.assertEqual(colors[4], "Red")

    def test_fetch_merges_rows_and_names_colors(self):
        with patch.object(bricklink, "_fetch", return_value=RSC_BODY):
            items = bricklink.fetch_set_items("75273")
        by_num = {item["part_num"]: item for item in items}
        # Les deux lignes « 3001 » rouge sont fusionnées (2 + 3).
        self.assertEqual(by_num["3001"]["quantity"], 5)
        self.assertEqual(by_num["3001"]["color_name"], "Red")
        self.assertEqual(by_num["3023"]["color_name"], "Black")
        # Une couleur absente de la table reste nommée « Unknown ».
        self.assertEqual(by_num["3065a"]["color_name"], "Unknown")
        # La figurine devient une ligne minifig, le set lui-même est écarté.
        self.assertEqual(by_num["sw0001"]["item_type"], "minifig")
        self.assertEqual(by_num["sw0001"]["color_name"], "Figurine")
        self.assertNotIn("75273-1", by_num)
        self.assertEqual(len(items), 4)

    def test_fetch_disabled_raises(self):
        with patch.dict("os.environ", {"EXTERNAL_REQUESTS_ENABLED": "false"}):
            with self.assertRaises(RuntimeError):
                bricklink.fetch_set_items("75273")

    def test_add_set_without_key_imports_from_bricklink(self):
        parts = [
            {"part_num": "3001", "part_name": "Brick 2 x 4", "color_id": 4,
             "color_name": "Red", "quantity": 3, "image_url": "",
             "item_type": "part", "brickowl_boid": ""},
            {"part_num": "3023", "part_name": "Plate 1 x 2", "color_id": 11,
             "color_name": "Black", "quantity": 1, "image_url": "",
             "item_type": "part", "brickowl_boid": ""},
        ]
        with patch.object(bricklink, "fetch_set_items", return_value=parts) as fetch:
            response = self.client.post("/sets", data={"set_num": "75273"})
        self.assertEqual(response.status_code, 302)
        fetch.assert_called_once_with("75273-1")
        with legolist.database() as connection:
            rows = connection.execute(
                "SELECT part_num, color_name, quantity FROM set_parts ORDER BY part_num"
            ).fetchall()
        self.assertEqual([row["part_num"] for row in rows], ["3001", "3023"])
        self.assertEqual(rows[0]["color_name"], "Red")
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn("depuis BrickLink", page)

    def test_add_set_without_key_survives_bricklink_failure(self):
        with patch.object(
            bricklink, "fetch_set_items",
            side_effect=RuntimeError("Impossible de joindre BrickLink."),
        ):
            response = self.client.post("/sets", data={"set_num": "75273"})
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            self.assertEqual(
                connection.execute("SELECT COUNT(*) AS n FROM set_parts").fetchone()["n"], 0
            )
        page = self.client.get("/pieces").get_data(as_text=True)
        self.assertIn("Impossible de joindre BrickLink", page)

    def test_refresh_inventory_without_key_uses_bricklink(self):
        with legolist.database() as connection:
            connection.execute(
                """
                INSERT INTO sets
                    (set_num, title, theme_name, in_collection, in_gathering, all_parts_found)
                VALUES ('75273-1', 'Set 75273', 'Thème non renseigné', 0, 1, 0)
                """
            )
            set_id = connection.execute("SELECT id FROM sets").fetchone()["id"]
        parts = [
            {"part_num": "3001", "part_name": "Brick 2 x 4", "color_id": 4,
             "color_name": "Red", "quantity": 3, "image_url": "",
             "item_type": "part", "brickowl_boid": ""},
        ]
        with patch.object(bricklink, "fetch_set_items", return_value=parts):
            response = self.client.post(f"/sets/{set_id}/refresh-inventory")
        self.assertEqual(response.status_code, 302)
        with legolist.database() as connection:
            row = connection.execute(
                "SELECT part_num, color_name, quantity, missing_quantity FROM set_parts"
            ).fetchone()
        self.assertEqual(row["part_num"], "3001")
        self.assertEqual(row["color_name"], "Red")
        self.assertEqual(row["quantity"], 3)
        self.assertEqual(row["missing_quantity"], 3)