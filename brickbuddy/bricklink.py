"""Inventaire BrickLink : la solution sans clé Rebrickable.

BrickLink publie l'inventaire de chaque set sur
`v2.bricklink.com/catalog/set/<numéro>-<variante>/inventory`. Avec l'en-tête
`RSC: 1` (flux de données de Next.js App Router), le serveur renvoie les
lignes d'inventaire au lieu du HTML : `itemNo` (numéro LEGO de la pièce),
`itemColorId`, `itemQty`, `itemName`, `itemType`. Le même flux embarque la
table des couleurs BrickLink (`id` → `name`), donc un seul appel par set
suffit pour nommer les couleurs — aucune clé, aucun site à scraper.

C'est la même base que BrickLink Studio. L'inventaire du catalogue est
**plat** : ni sachets, ni étapes de montage, ni groupes de construction —
cette source remplace l'inventaire Rebrickable quand la clé manque, pas les
sachets (`.operator/specs/sachets.md`).
"""
from . import config
import re
import urllib.error
import urllib.request

INVENTORY_URL = "https://v2.bricklink.com/catalog/set/{set_num}/inventory"
HEADERS = {
    "User-Agent": "BrickBuddy/1.0 (collection LEGO personnelle)",
    # En-tête Next.js App Router : renvoie le flux de données (RSC) avec les
    # lignes d'inventaire, au lieu du HTML où elles sont chargées au clic.
    "RSC": "1",
    "Accept-Encoding": "identity",
}
# Le serveur renvoie parfois une variante courte (inventaire pas encore
# embarqué) : on relance jusqu'à obtenir le flux complet.
_FETCH_ATTEMPTS = 4
# Une ligne d'inventaire du flux : les clés peuvent venir dans n'importe quel
# ordre, on regroupe par `itemNo` à la lecture.
_ROW_KEY = re.compile(
    r'"(itemNo|itemName|itemType|itemQty|itemColorId)"'
    r'\s*:\s*("(?:[^"\\]|\\.)*"|\d+)'
)
# Table des couleurs embarquée : {"id":11,…,"legoName":"Black - 26","name":"Black",…}
_COLOR_ENTRY = re.compile(
    r'"id":(\d+),"imgUrl":"[^"]*","isActive":\w+,"isExotic":\w+,'
    r'"legoName":"((?:[^"\\]|\\.)*)","name":"((?:[^"\\]|\\.)*)"'
)


def normalize_set_num(set_num):
    """BrickLink identifie un set par numéro + variante (`75273-1`)."""
    text = str(set_num).strip()
    return text if re.fullmatch(r"\d+-\d+", text) else f"{text}-1"


def _fetch(set_num):
    url = INVENTORY_URL.format(set_num=normalize_set_num(set_num))
    body = b""
    for _ in range(_FETCH_ATTEMPTS):
        request = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 404:
                raise ValueError(
                    f"Set {set_num} introuvable sur BrickLink."
                ) from error
            raise RuntimeError(
                f"BrickLink a répondu avec l'erreur {error.code}."
            ) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise RuntimeError(
                "Impossible de joindre BrickLink. Vérifiez votre connexion puis réessayez."
            ) from error
        if b"itemQty" in body:
            return body.decode("utf-8", errors="replace")
    return body.decode("utf-8", errors="replace")


def _unescape(raw):
    """Défait les niveaux d'échappement du flux RSC pour retrouver le JSON brut."""
    return raw.replace('\\"', '"').replace("\\\\", "\\")


def parse_color_table(flight):
    """Flux RSC → {identifiant de couleur BrickLink : nom affiché}."""
    return {
        int(match.group(1)): match.group(3)
        for match in _COLOR_ENTRY.finditer(flight)
    }


def parse_items(flight):
    """Flux RSC → lignes d'inventaire brutes, regroupées par `itemNo`."""
    items = []
    current = None
    for match in _ROW_KEY.finditer(flight):
        key, value = match.group(1), match.group(2)
        if key == "itemNo":
            if current and current.get("itemNo"):
                items.append(current)
            current = {"itemNo": value.strip('"')}
        elif current is not None:
            if key in ("itemName", "itemType"):
                current[key] = value.strip('"')
            else:
                current[key] = int(value)
    if current and current.get("itemNo"):
        items.append(current)
    return items


def fetch_set_items(set_num):
    """Inventaire d'un set depuis BrickLink, au format des pièces Rebrickable.

    Renvoie une liste de dictionnaires `part_num`, `part_name`, `color_id`,
    `color_name`, `quantity`, `image_url`, `item_type`, `brickowl_boid` — les
    mêmes clés que `rebrickable.fetch_set_inventory`, pour alimenter
    `set_parts` sans distinction. Les doublons (même pièce, même couleur)
    sont fusionnés ; les lignes « Set » sont écartées et les figurines
    deviennent des lignes `minifig` comme chez Rebrickable.
    """
    if not config.external_requests_enabled():
        raise RuntimeError(
            "Les requêtes externes sont désactivées : BrickLink ne peut pas être consulté."
        )
    flight = _unescape(_fetch(set_num))
    colors = parse_color_table(flight)
    merged = {}
    for row in parse_items(flight):
        part_num = str(row.get("itemNo") or "").strip()
        if not part_num:
            continue
        item_type = row.get("itemType") or "Part"
        quantity = int(row.get("itemQty") or 0)
        if quantity <= 0:
            continue
        color_id = int(row.get("itemColorId") or 0)
        if item_type == "Set":
            continue
        if item_type == "Minifigure":
            key = (part_num, 0)
            entry = merged.setdefault(key, {
                "part_num": part_num,
                "part_name": row.get("itemName") or part_num,
                "color_id": 0,
                "color_name": "Figurine",
                "quantity": 0,
                "image_url": "",
                "item_type": "minifig",
                "brickowl_boid": "",
            })
            entry["quantity"] += quantity
            continue
        key = (part_num, color_id)
        entry = merged.setdefault(key, {
            "part_num": part_num,
            "part_name": row.get("itemName") or part_num,
            "color_id": color_id,
            "color_name": colors.get(color_id) or "Unknown",
            "quantity": 0,
            "image_url": "",
            "item_type": "part",
            "brickowl_boid": "",
        })
        entry["quantity"] += quantity
    return list(merged.values())