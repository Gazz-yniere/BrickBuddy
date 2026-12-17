"""API de la machine de tri : JSON pur sous /api/v1/, jamais de page ni de flash.

Chaque route passe par la garde du jeton (`api.api_guard`) : sans `X-API-Key`
valide, rien ne répond. Ces routes échappent à la session web (voir
`routes/auth.py`) : la machine n'a pas de cookie de connexion.
"""
from .. import api
from ..flask_app import app
from flask import jsonify, send_file, request

PHOTO_MIME_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}


@app.get("/api/v1/health")
def api_health():
    """Contrôle de connectivité et de jeton avant une session de tri."""
    guard = api.api_guard()
    if guard:
        return guard
    return jsonify(status="ok")


@app.post("/api/v1/scan")
def api_scan():
    """Lot de briques triées : upsert idempotent dans le vrac."""
    guard = api.api_guard()
    if guard:
        return guard
    payload, status = api.scan(request.get_json(silent=True))
    return jsonify(payload), status


@app.get("/api/v1/catalog")
def api_catalog():
    """Bibliothèque des références déjà connues de l'application."""
    guard = api.api_guard()
    if guard:
        return guard
    return jsonify({"parts": api.catalog()})


@app.post("/api/v1/unknown")
def api_unknown_declare():
    """Déclare une brique non identifiée (photo, dimensions, couleur estimée)."""
    guard = api.api_guard()
    if guard:
        return guard
    payload, status = api.declare_unknown(request.get_json(silent=True))
    return jsonify(payload), status


@app.get("/api/v1/unknown")
def api_unknown_list():
    """File des pièces non identifiées (« open » par défaut)."""
    guard = api.api_guard()
    if guard:
        return guard
    status = request.args.get("status", "open").strip().lower()
    if status not in {"open", "resolved", "all"}:
        return jsonify({"error": "État invalide : open, resolved ou all."}), 400
    return jsonify({"parts": api.list_unknown(status)})


@app.get("/api/v1/unknown/<int:unknown_id>/photo")
def api_unknown_photo(unknown_id):
    """Photo d'une pièce non identifiée, servie avec le même jeton."""
    guard = api.api_guard()
    if guard:
        return guard
    path = api.unknown_photo(unknown_id)
    if path is None:
        return jsonify({"error": "Aucune photo pour cette pièce non identifiée."}), 404
    return send_file(path, mimetype=PHOTO_MIME_TYPES.get(path.suffix, "application/octet-stream"))


@app.post("/api/v1/unknown/<int:unknown_id>/resolve")
def api_unknown_resolve(unknown_id):
    """Résout une pièce non identifiée : elle rejoint le vrac."""
    guard = api.api_guard()
    if guard:
        return guard
    payload, status = api.resolve_unknown(unknown_id, request.get_json(silent=True))
    return jsonify(payload), status