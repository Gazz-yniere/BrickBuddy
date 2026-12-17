# Extrait la liste des pièces d'un set depuis l'inventaire BrickLink (v2).
#
# BrickLink expose la page d'inventaire d'un set
# (`v2.bricklink.com/catalog/set/<n>/inventory`) dont le flux RSC (en-tête
# `RSC: 1`) embarque chaque ligne : `itemNo` (n° de pièce), `itemColorId`,
# `itemQty`, `itemName`, `itemType`, plus la table des couleurs. C'est la
# même base que BrickLink Studio ; le module `brickbuddy/bricklink.py` fait
# le même travail pour l'application quand la clé Rebrickable manque.
#
# Usage : python scripts/extract_bricklink_inventory.py 75273 [--csv]
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from brickbuddy import bricklink  # noqa: E402


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    set_num = argv[0]
    as_csv = "--csv" in argv
    try:
        items = bricklink.fetch_set_items(set_num)
    except (RuntimeError, ValueError) as error:
        print(f"Erreur : {error}")
        return 1
    if as_csv:
        writer = csv.writer(sys.stdout)
        writer.writerow(["part_num", "part_name", "color_id", "color_name", "qty", "type"])
        for item in items:
            writer.writerow([
                item["part_num"], item["part_name"], item["color_id"],
                item["color_name"], item["quantity"], item["item_type"],
            ])
    else:
        print(f"{len(items)} références pour {bricklink.normalize_set_num(set_num)}")
        for item in items[:20]:
            print(f"  {item['quantity']:>3}× {item['part_num']:<10} "
                  f"{item['color_name']:<22} {item['part_name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))