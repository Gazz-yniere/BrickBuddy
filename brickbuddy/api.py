"""API de la machine de tri : jeton dédié, lots de briques, catalogue, inconnues.

La machine (démon d'identification) parle à l'application en JSON pur avec un
jeton séparé d'`APP_PASSWORD` : en-tête `X-API-Key`, comparé en temps constant.
Les briques triées rejoignent le vrac existant (`stock_parts`), jamais les sets :
la répartition se fait ensuite avec « prendre dans le vrac ». Un `scan_id` par
brique rend chaque envoi idempotent : un retry du robot ne double-compte jamais.
"""
from . import db
from . import settings
from .flask_app import app
from flask import jsonify, request
from pathlib import Path
import base64
import binascii
import hmac

# Un appel ne transporte jamais plus de briques que cela : la machine découpe.
MAX_SCAN_BRICKS = 500
# Une photo d'inconnue fait au plus comme une image Rebrickable en cache.
MAX_UNKNOWN_PHOTO_BYTES = 5 * 1024 * 1024
# Signatures des seules images acceptées pour une photo d'inconnue.
PHOTO_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
)


def api_token():
    """Jeton que la machine présente : la base locale d'abord, le .env ensuite."""
    return settings.setting_value("BRICKBUDDY_API_TOKEN")


def api_guard():
    """Garde commune des routes /api/v1 : None si la requête est acceptée.

    Sans jeton configuré, l'API est éteinte (503) plutôt que ouverte : une
    installation qui n'a pas encore de machine ne publie rien par accident.
    """
    token = api_token()
    if not token:
        return (
            jsonify(
                {
                    "error": (
                        "Aucun jeton API configuré : enregistrez BRICKBUDDY_API_TOKEN "
                        "sur « Paramètres » ou dans le fichier .env."
                    )
                }
            ),
            503,
        )
    provided = request.headers.get("X-API-Key", "")
    if not provided or not hmac.compare_digest(token, provided):
        return jsonify({"error": "Jeton API manquant ou invalide."}), 401
    return None


def unknown_photo_dir():
    """Dossier des photos d'inconnues, à côté de la base (comme les notices)."""
    return Path(db.DATABASE_PATH).parent / "unknown"


def _stock_quantity(connection, part_num, color_id):
    row = connection.execute(
        "SELECT quantity FROM stock_parts WHERE part_num = ? AND color_id = ?",
        (part_num, color_id),
    ).fetchone()
    return row["quantity"] if row else 0


def _upsert_stock(connection, part_num, color_id, part_name, color_name, quantity, item_type):
    """Même upsert que le formulaire « ajouter au vrac » de l'inventaire."""
    connection.execute(
        """
        INSERT INTO stock_parts
            (part_num, color_id, part_name, color_name, item_type, image_url, quantity)
        VALUES (?, ?, ?, ?, ?, '', ?)
        ON CONFLICT(part_num, color_id) DO UPDATE SET
            quantity = stock_parts.quantity + excluded.quantity,
            part_name = excluded.part_name,
            color_name = excluded.color_name,
            item_type = excluded.item_type
        """,
        (part_num, color_id, part_name, color_name, item_type, quantity),
    )


def scan(payload):
    """Traite un lot de briques observées pendant une session de tri.

    Réponse : un état par brique (`added`, `updated`, `duplicate`, `unresolved`)
    et les compteurs du lot. `dry_run` simule sans écrire.
    """
    if not isinstance(payload, dict):
        return {"error": "Un objet JSON est attendu."}, 400
    bricks = payload.get("bricks")
    if not isinstance(bricks, list):
        return {"error": "La clé « bricks » doit être une liste de briques."}, 400
    if len(bricks) > MAX_SCAN_BRICKS:
        return (
            {
                "error": (
                    f"Un appel /api/v1/scan accepte {MAX_SCAN_BRICKS} briques au maximum."
                )
            },
            400,
        )
    session_name = str(payload.get("session", "")).strip()
    dry_run = bool(payload.get("dry_run", False))
    results = []
    counts = {"added": 0, "updated": 0, "duplicate": 0, "unresolved": 0}
    with db.database() as connection:
        for brick in bricks:
            result, status = _scan_brick(connection, brick, dry_run)
            results.append(result)
            counts[status] += 1
        if not dry_run:
            app.logger.info(
                "API scan : %d brique(s) traitée(s) · %d ajoutée(s) · %d mise(s) à jour "
                "· %d doublon(s) · %d rejetée(s)%s",
                len(bricks),
                counts["added"],
                counts["updated"],
                counts["duplicate"],
                counts["unresolved"],
                " · simulation" if dry_run else "",
            )
    return (
        {
            "session": session_name,
            "dry_run": dry_run,
            "counts": counts,
            "results": results,
        },
        200,
    )


def _scan_brick(connection, brick, dry_run):
    """Un état par brique ; écrit dans la connexion du lot quand rien ne la rejette."""
    if not isinstance(brick, dict):
        return {"status": "unresolved", "reason": "Une brique doit être un objet JSON."}, "unresolved"
    scan_id = str(brick.get("scan_id", "")).strip()
    part_num = str(brick.get("part_num", "")).strip()
    if not scan_id:
        return {"status": "unresolved", "reason": "scan_id manquant."}, "unresolved"
    if not part_num:
        return {"status": "unresolved", "reason": "part_num manquant."}, "unresolved"
    try:
        quantity = int(brick.get("quantity", 0))
    except (TypeError, ValueError):
        quantity = 0
    if quantity <= 0:
        return {"status": "unresolved", "reason": "Quantité invalide."}, "unresolved"
    try:
        color_id = int(brick.get("color_id", 0))
    except (TypeError, ValueError):
        return {"status": "unresolved", "reason": "Couleur invalide."}, "unresolved"
    if color_id < 0:
        return {"status": "unresolved", "reason": "Couleur invalide."}, "unresolved"
    part_name = str(brick.get("part_name", "")).strip() or part_num
    color_name = str(brick.get("color_name", "")).strip() or "Unknown"
    item_type = str(brick.get("item_type", "")).strip().lower() or "part"
    if item_type not in {"part", "minifig"}:
        item_type = "part"

    logged = connection.execute(
        "SELECT quantity FROM api_scan_log WHERE scan_id = ?", (scan_id,)
    ).fetchone()
    if logged is not None:
        return (
            {
                "scan_id": scan_id,
                "status": "duplicate",
                "part_num": part_num,
                "color_id": color_id,
                "quantity": logged["quantity"],
                "stock_quantity": _stock_quantity(connection, part_num, color_id),
            },
            "duplicate",
        )

    existed = _stock_quantity(connection, part_num, color_id) > 0
    if not dry_run:
        _upsert_stock(connection, part_num, color_id, part_name, color_name, quantity, item_type)
        connection.execute(
            """
            INSERT INTO api_scan_log (scan_id, part_num, color_id, quantity)
            VALUES (?, ?, ?, ?)
            """,
            (scan_id, part_num, color_id, quantity),
        )
    return (
        {
            "scan_id": scan_id,
            "status": "updated" if existed else "added",
            "part_num": part_num,
            "color_id": color_id,
            "quantity": quantity,
            "stock_quantity": _stock_quantity(connection, part_num, color_id),
        },
        "updated" if existed else "added",
    )


def catalog():
    """Références déjà connues de l'application : vrac et pièces de sets réunis.

    Le robot charge cette bibliothèque de candidats avant de trier ; la catégorie
    Rebrickable guides le choix du bac physique.
    """
    parts = {}
    with db.database() as connection:
        categories = {
            row["part_num"]: (row["category_id"], row["category_name"])
            for row in connection.execute(
                "SELECT part_num, category_id, category_name FROM part_categories"
            )
        }
        for row in connection.execute(
            """
            SELECT part_num, color_id, part_name, color_name, image_url, item_type, quantity
            FROM stock_parts
            """
        ):
            key = (row["part_num"], row["color_id"])
            parts[key] = {
                "part_num": row["part_num"],
                "color_id": row["color_id"],
                "part_name": row["part_name"],
                "color_name": row["color_name"],
                "image_url": row["image_url"],
                "item_type": row["item_type"],
                "stock_quantity": row["quantity"],
                "sets_quantity": 0,
            }
        for row in connection.execute(
            """
            SELECT part_num, color_id, MAX(part_name) AS part_name,
                   MAX(color_name) AS color_name, MAX(image_url) AS image_url,
                   item_type, SUM(quantity) AS quantity
            FROM set_parts
            GROUP BY part_num, color_id, item_type
            """
        ):
            key = (row["part_num"], row["color_id"])
            entry = parts.get(key)
            if entry is None:
                entry = {
                    "part_num": row["part_num"],
                    "color_id": row["color_id"],
                    "part_name": row["part_name"],
                    "color_name": row["color_name"],
                    "image_url": row["image_url"],
                    "item_type": row["item_type"],
                    "stock_quantity": 0,
                    "sets_quantity": 0,
                }
                parts[key] = entry
            entry["sets_quantity"] += row["quantity"]
            if not entry["image_url"]:
                entry["image_url"] = row["image_url"]
    for entry in parts.values():
        category = categories.get(entry["part_num"])
        entry["category_id"] = category[0] if category else 0
        entry["category_name"] = category[1] if category else ""
    return sorted(parts.values(), key=lambda entry: (entry["part_num"], entry["color_id"]))


def declare_unknown(payload):
    """Déclare une brique non identifiée : photo, dimensions, estimation de couleur."""
    if not isinstance(payload, dict):
        return {"error": "Un objet JSON est attendu."}, 400
    try:
        quantity = int(payload.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 0
    if quantity <= 0:
        return {"error": "Quantité invalide."}, 400
    color_id = payload.get("color_id")
    if color_id is not None:
        try:
            color_id = int(color_id)
        except (TypeError, ValueError):
            return {"error": "Couleur invalide."}, 400
        if color_id < 0:
            return {"error": "Couleur invalide."}, 400
    photo_data, photo_extension, photo_error = _decode_unknown_photo(payload.get("photo_base64"))
    if photo_error:
        return {"error": photo_error}, 400
    with db.database() as connection:
        cursor = connection.execute(
            """
            INSERT INTO api_unknown_parts
                (scan_id, part_guess, color_id, color_name, quantity,
                 dimensions_mm, notes, photo_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, '')
            """,
            (
                str(payload.get("scan_id", "")).strip(),
                str(payload.get("part_guess", "")).strip(),
                color_id,
                str(payload.get("color_name", "")).strip(),
                quantity,
                str(payload.get("dimensions_mm", "")).strip(),
                str(payload.get("notes", "")).strip(),
            ),
        )
        unknown_id = cursor.lastrowid
        photo_path = ""
        if photo_data:
            directory = unknown_photo_dir()
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"unknown-{unknown_id}{photo_extension}"
            path.write_bytes(photo_data)
            photo_path = str(path)
            connection.execute(
                "UPDATE api_unknown_parts SET photo_path = ? WHERE id = ?",
                (photo_path, unknown_id),
            )
    app.logger.info(
        "API inconnue : pièce n° %d déclarée (%s)", unknown_id, payload.get("part_guess") or "sans référence"
    )
    return (
        {
            "id": unknown_id,
            "status": "open",
            "photo": f"/api/v1/unknown/{unknown_id}/photo" if photo_path else None,
        },
        201,
    )


def _decode_unknown_photo(photo_base64):
    """Décode la photo d'une inconnue ; None si aucune, erreur sinon."""
    if not photo_base64:
        return None, "", None
    try:
        data = base64.b64decode(photo_base64, validate=True)
    except (binascii.Error, ValueError):
        return None, "", "Photo illisible : base64 invalide."
    if not data:
        return None, "", None
    if len(data) > MAX_UNKNOWN_PHOTO_BYTES:
        return None, "", "Photo trop lourde : 5 Mo au maximum."
    for signature, extension, _mime in PHOTO_SIGNATURES:
        if data.startswith(signature):
            return data, extension, None
    return None, "", "Photo non reconnue : JPEG ou PNG attendu."


def list_unknown(status="open"):
    """File des pièces non identifiées, par état (« open », « resolved », « all »)."""
    query = "SELECT * FROM api_unknown_parts"
    parameters = ()
    if status in {"open", "resolved"}:
        query += " WHERE status = ?"
        parameters = (status,)
    query += " ORDER BY id"
    with db.database() as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [
        {
            "id": row["id"],
            "scan_id": row["scan_id"],
            "part_guess": row["part_guess"],
            "color_id": row["color_id"],
            "color_name": row["color_name"],
            "quantity": row["quantity"],
            "dimensions_mm": row["dimensions_mm"],
            "notes": row["notes"],
            "photo": f"/api/v1/unknown/{row['id']}/photo" if row["photo_path"] else None,
            "status": row["status"],
            "resolved_part_num": row["resolved_part_num"],
            "resolved_color_id": row["resolved_color_id"],
            "created_at": row["created_at"],
            "resolved_at": row["resolved_at"],
        }
        for row in rows
    ]


def unknown_photo(unknown_id):
    """Chemin de la photo d'une inconnue, None si elle n'en a pas ou plus."""
    with db.database() as connection:
        row = connection.execute(
            "SELECT photo_path FROM api_unknown_parts WHERE id = ?", (unknown_id,)
        ).fetchone()
    if row is None or not row["photo_path"]:
        return None
    path = Path(row["photo_path"])
    return path if path.is_file() else None


def resolve_unknown(unknown_id, payload):
    """Résout une inconnue : la pièce rejoint le vrac, la file oubliera cette brique."""
    if not isinstance(payload, dict):
        return {"error": "Un objet JSON est attendu."}, 400
    part_num = str(payload.get("part_num", "")).strip()
    if not part_num:
        return {"error": "La référence résolue (part_num) est obligatoire."}, 400
    try:
        quantity = int(payload.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 0
    if quantity <= 0:
        return {"error": "Quantité invalide."}, 400
    try:
        color_id = int(payload.get("color_id", 0))
    except (TypeError, ValueError):
        return {"error": "Couleur invalide."}, 400
    if color_id < 0:
        return {"error": "Couleur invalide."}, 400
    part_name = str(payload.get("part_name", "")).strip() or part_num
    color_name = str(payload.get("color_name", "")).strip() or "Unknown"
    item_type = str(payload.get("item_type", "")).strip().lower() or "part"
    if item_type not in {"part", "minifig"}:
        item_type = "part"
    with db.database() as connection:
        row = connection.execute(
            "SELECT status FROM api_unknown_parts WHERE id = ?", (unknown_id,)
        ).fetchone()
        if row is None:
            return {"error": "Cette pièce non identifiée n'existe pas."}, 404
        if row["status"] != "open":
            return {"error": "Cette pièce non identifiée est déjà résolue."}, 404
        _upsert_stock(
            connection, part_num, color_id, part_name, color_name, quantity, item_type
        )
        connection.execute(
            """
            UPDATE api_unknown_parts
            SET status = 'resolved', resolved_part_num = ?, resolved_color_id = ?,
                resolved_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (part_num, color_id, unknown_id),
        )
        stock_quantity = _stock_quantity(connection, part_num, color_id)
    app.logger.info(
        "API inconnue : pièce n° %d résolue en %s (couleur %d)", unknown_id, part_num, color_id
    )
    return (
        {
            "id": unknown_id,
            "status": "resolved",
            "part_num": part_num,
            "color_id": color_id,
            "quantity": quantity,
            "stock_quantity": stock_quantity,
        },
        200,
    )