"""Boutons de relève forcée des prix, sur Paramètres et Vérifier un set."""
from .. import instructions
from .. import prices
from .. import verify
from ..flask_app import app
from flask import flash, jsonify, redirect, request, url_for

@app.post("/parametres/prix/rafraichir")
def refresh_prices():
    """Relance la relève de toutes les pièces possédées, sans attendre le relevé du jour."""
    instructions.check_instruction_csrf()
    if not prices.prices_enabled():
        flash("L'affichage des prix est désactivé : activez « Afficher les prix », avec une clé BrickOwl.", "error")
        return redirect(url_for("settings_page"))
    if prices.price_refresh_running():
        flash("Une relève des prix est déjà en cours, elle se termine en arrière-plan.", "success")
        return redirect(url_for("settings_page"))
    if prices.claim_price_refresh(force=True):
        flash("Relève des prix lancée : seules les pièces sans prix ou périmées sont vérifiées, en arrière-plan.", "success")
    else:
        flash("La relève des prix n'a pas pu démarrer, réessayez dans quelques minutes.", "error")
    return redirect(url_for("settings_page"))



@app.post("/inventaire/verifier/prix")
def refresh_verify_prices():
    """Relève les prix des pièces du set vérifié, sans attendre la relève du jour."""
    instructions.check_instruction_csrf()
    set_num = (request.form.get("set_num") or "").strip()
    if not set_num:
        flash("Référence de set manquante.", "error")
        return redirect(url_for("verify_set_page"))
    if not prices.prices_enabled():
        flash(
            "L'affichage des prix est désactivé : activez « Afficher les prix », avec une clé BrickOwl.",
            "error",
        )
        return redirect(url_for("verify_set_page", set_num=set_num))
    try:
        _, parts = verify.set_inventory(set_num)
    except (RuntimeError, ValueError) as error:
        flash(str(error), "error")
        return redirect(url_for("verify_set_page", set_num=set_num))
    count = prices.refresh_set_prices(parts)
    if count:
        flash(f"Relève lancée pour {count} références de ce set, en arrière-plan.", "success")
    else:
        flash("Les prix disponibles de ce set sont déjà à jour.", "success")
    return redirect(
        url_for(
            "verify_set_page",
            set_num=set_num,
            sets="0" if request.form.get("sets") == "0" else "1",
        )
    )


@app.get("/parametres/prix/progression")
def price_progress():
    """Avancement de la relève, lu par la jauge tant qu'une course tourne."""
    return jsonify(prices.price_progress())
