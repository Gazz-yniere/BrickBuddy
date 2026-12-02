"""Photos officielles LEGO d'un set : téléchargées une fois dans `data/set-images`.

Les photos viennent de l'API GraphQL publique de la fiche produit, appelée par
numéro (`product(productCode: "75193")`). La page HTML de LEGO est protégée par
Cloudflare et répond 403 à un client qui n'exécute pas de JavaScript : elle
n'est plus lue. Seules les images du CDN officiel sont gardées, puis servies
depuis le dossier de données, sans nouvel appel à LEGO, même après redémarrage
du serveur.
"""
from . import config
from . import db
from . import images
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

GRAPHQL_URL = "https://www.lego.com/api/graphql/"
# L'API expose l'image principale et une image alternative ; le reste de la
# galerie de la page produit n'est pas publié.
PRODUCT_QUERY = (
    "query SetPhotos($code: String!) {"
    " product(productCode: $code) { primaryImage secondaryImage }"
    "}"
)
# LEGO refuse le User-Agent minimal de urllib : il faut se présenter comme un
# navigateur, sans accepter la compression (urllib ne décompresse pas).
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    "Accept-Encoding": "identity",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}
GRAPHQL_HEADERS = {
    "User-Agent": BROWSER_HEADERS["User-Agent"],
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Accept-Encoding": "identity",
}
IMAGE_QUERY = "?fit=bounds&format=webply&quality=80&width=800&height=800&dpr=1"
MAX_IMAGES = 8
SET_IMAGE_HOSTS = {"www.lego.com", "lego.com"}
SET_IMAGE_PREFIX = "/cdn/cs/set/assets/"


def set_images_path():
    """Dossier des photos de sets, à côté de la base (volume Docker `data/`)."""
    return Path(
        os.environ.get("SET_IMAGES_PATH", str(db.DATABASE_PATH.parent / "set-images"))
    )


def base_set_number(set_num):
    """`75193-1` → `75193` : LEGO ne connaît pas la variante Rebrickable."""
    match = re.match(r"\d+", str(set_num or ""))
    return match.group(0) if match else ""


def _valid_image_url(url):
    parsed = urllib.parse.urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in SET_IMAGE_HOSTS
        and parsed.port in (None, 443)
        and parsed.path.startswith(SET_IMAGE_PREFIX)
        and not parsed.username
        and not parsed.password
    )


def download_image(url):
    """Enregistre une photo LEGO dans `data/set-images` et rend sa clé."""
    if not config.external_requests_enabled():
        return None
    if not _valid_image_url(url):
        raise ValueError("URL d'image LEGO refusée.")
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    folder = set_images_path()
    folder.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers=BROWSER_HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = response.read(images.MAX_CACHED_IMAGE_BYTES + 1)
            content_type = response.headers.get_content_type()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError("Photo LEGO injoignable.") from error
    if len(data) > images.MAX_CACHED_IMAGE_BYTES:
        raise ValueError("Photo LEGO trop volumineuse.")
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    extension = images.IMAGE_TYPES.get(content_type)
    if not extension or not images.IMAGE_SIGNATURES[content_type](data):
        raise ValueError("Photo LEGO illisible.")
    (folder / f"{key}{extension}").write_bytes(data)
    return {"image_key": key, "content_type": content_type}


def fetch_official_images(set_num):
    """Photos officielles, déjà enregistrées sur le serveur."""
    if not config.external_requests_enabled():
        return []
    base = base_set_number(set_num)
    if not base:
        return []
    payload = json.dumps(
        {"query": PRODUCT_QUERY, "variables": {"code": base}}
    ).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers=GRAPHQL_HEADERS,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read(2_500_000)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError("La fiche LEGO est injoignable.") from error
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.decompress(raw)
    try:
        product = (json.loads(raw.decode("utf-8", errors="replace")).get("data") or {}).get(
            "product"
        )
    except (ValueError, AttributeError) as error:
        raise RuntimeError("La fiche LEGO est illisible.") from error
    if not isinstance(product, dict):
        return []  # référence inconnue de LEGO : aucune photo, sans erreur

    saved = []
    seen = set()
    for field in ("primaryImage", "secondaryImage"):
        raw_url = product.get(field)
        if not isinstance(raw_url, str) or not raw_url or raw_url in seen:
            continue
        seen.add(raw_url)
        if not _valid_image_url(raw_url):
            continue
        separator = "&" if "?" in raw_url else "?"
        try:
            image = download_image(raw_url + separator + IMAGE_QUERY[1:])
        except (RuntimeError, ValueError):
            continue  # une image cassée ne bloque pas les autres
        if image:
            saved.append(image)
        if len(saved) >= MAX_IMAGES:
            break
    return saved


def remember_images(connection, set_num, saved):
    """Remplace les photos enregistrées pour un set."""
    connection.execute("DELETE FROM set_images WHERE set_num = ?", (set_num,))
    connection.executemany(
        "INSERT INTO set_images (set_num, image_key, content_type, sort_order) "
        "VALUES (?, ?, ?, ?)",
        [
            (set_num, item["image_key"], item["content_type"], index)
            for index, item in enumerate(saved)
        ],
    )
    connection.commit()


def load_images(connection, set_num):
    return [
        {"image_key": row["image_key"], "content_type": row["content_type"]}
        for row in connection.execute(
            "SELECT image_key, content_type FROM set_images WHERE set_num = ? ORDER BY sort_order",
            (set_num,),
        ).fetchall()
    ]
