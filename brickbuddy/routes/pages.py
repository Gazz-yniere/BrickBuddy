"""Écrans : accueil, pièces, sets, inventaire, manquantes, vérification, paramètres."""
from .. import auth
from .. import bags
from .. import categories
from .. import colors
from .. import dashboard
from .. import db
from .. import instructions
from .. import inventory
from .. import prices
from .. import rates
from .. import set_gallery
from .. import settings
from .. import verify
from ..flask_app import app
from flask import abort, flash, jsonify, redirect, render_template, request, session, url_for
import os
import re
import sqlite3

@app.get("/")
def index():
    # L'accueil est la page d'entrée de l'app : le taux du jour et la relève
    # quotidienne des prix partent d'ici, sans attendre l'ouverture de l'inventaire.
    rates.request_rate_refresh()
    prices.request_price_refresh()
    summary = dashboard.collection_summary()
    dashboard.record_value(summary)
    with db.database() as connection:
        details = dashboard.collection_details(connection)
    value_points = dashboard.value_points()
    theme_slices = dashboard.theme_slices(details["themes"])
    visuals = dashboard.collection_visuals(summary)
    return render_template(
        "dashboard.html",
        summary=summary,
        visuals=visuals,
        chart_data=dashboard.chart_data(summary, details, visuals, theme_slices),
        details=details,
        value_points=value_points,
        theme_slices=theme_slices,
        theme_donut=dashboard.theme_donut(theme_slices),
        fmt=dashboard.format_count,
        sparkline=dashboard.sparkline_points([point["amount"] for point in value_points]),
        sparkline_area=dashboard.sparkline_area([point["amount"] for point in value_points]),
        show_prices=prices.prices_enabled(),
    )



@app.get("/health")
def health():
    try:
        with db.database() as connection:
            connection.execute("SELECT 1").fetchone()
    except sqlite3.Error:
        app.logger.exception("Health check failed while accessing the database")
        return jsonify(status="unhealthy"), 503
    return jsonify(status="ok")



def _requested_set_ids():
    """Ids demandés dans `?set=12&set=20` (ou `?set=12,20`), dans l'ordre, sans doublon."""
    requested = []
    for value in request.args.getlist("set"):
        for chunk in value.split(","):
            chunk = chunk.strip()
            if chunk.isdigit() and int(chunk) not in requested:
                requested.append(int(chunk))
    return requested


@app.get("/pieces")
def pieces_page():
    search = request.args.get("q", "").strip()
    color_filter = request.args.get("color", "").strip()
    sort_by = request.args.get("sort", "color")
    copy_state = "in_gathering"
    with db.database() as connection:
        sets_to_assemble = [
            dict(row)
            for row in connection.execute(
                """
                SELECT s.id, s.set_num, s.title, s.set_image_url, s.year, s.theme_name,
                       s.in_collection,
                       (SELECT COUNT(*) FROM sets other
                        WHERE other.set_num = s.set_num AND other.id <= s.id
                          AND other.{copy_state} = 1) AS copy_number,
                       (SELECT COUNT(*) FROM sets other
                        WHERE other.set_num = s.set_num
                          AND other.{copy_state} = 1) AS copy_count,
                       COALESCE(SUM(p.quantity), 0) AS total,
                       COALESCE(SUM(p.missing_quantity), 0) AS missing,
                       COUNT(p.id) AS part_count
                FROM sets s LEFT JOIN set_parts p ON p.set_id = s.id
                WHERE s.in_gathering = 1
                GROUP BY s.id
                ORDER BY s.created_at DESC, s.set_num
                """.format(copy_state=copy_state)
            ).fetchall()
        ]

    # Filtre par set : un clic sur une carte l'ajoute ou la retire. Le choix est
    # gardé dans la session : il survit aux actions (qui redirigent vers
    # /pieces), au menu et aux filtres. `?set=` vide revient à « Tous les sets ».
    gathering_ids = [item["id"] for item in sets_to_assemble]
    if "set" in request.args:
        requested = set(_requested_set_ids())
    else:
        requested = set(session.get("pieces_set_ids") or [])
    active_set_ids = [set_id for set_id in gathering_ids if set_id in requested]
    if len(active_set_ids) == len(gathering_ids):
        active_set_ids = []
    session["pieces_set_ids"] = active_set_ids
    base_args = {
        key: value
        for key, value in (("q", search), ("color", color_filter), ("sort", sort_by))
        if value and not (key == "sort" and value == "color")
    }
    # Une teinte par set, dans l'ordre des cartes : deux sets affichés ne
    # partagent jamais la même couleur (six teintes, puis on recommence).
    set_tones = {set_id: index % 6 for index, set_id in enumerate(gathering_ids)}
    for item in sets_to_assemble:
        item["tone"] = set_tones[item["id"]]
        item["is_active"] = item["id"] in active_set_ids
        if not active_set_ids:
            selection = [item["id"]]
        elif item["is_active"]:
            selection = [set_id for set_id in active_set_ids if set_id != item["id"]]
        else:
            selection = active_set_ids + [item["id"]]
        item["filter_url"] = (
            url_for("pieces_page", **base_args, set=selection or "") if len(gathering_ids) > 1 else None
        )

    groups, menu_colors, parts = inventory.get_piece_groups(
        search, color_filter, sort_by, gathering_only=True, set_ids=active_set_ids or None
    )
    return render_template(
        "pieces.html",
        groups=groups,
        group_columns=inventory.split_color_groups(groups),
        colors=menu_colors,
        parts=parts,
        search=search,
        color_filter=colors.official_color_name(color_filter),
        sort_by=sort_by,
        sets_to_assemble=sets_to_assemble,
        active_set_ids=active_set_ids,
        active_sets=[item for item in sets_to_assemble if item["is_active"]],
        set_tones=set_tones,
        all_sets_url=url_for("pieces_page", **base_args, set=""),
        has_api_key=bool(settings.setting_value("REBRICKABLE_API_KEY")),
        minifig_parts_by_set=inventory.get_gathering_minifig_parts_map(),
    )



@app.get("/sets")
def sets_page():
    search = request.args.get("q", "").strip()
    # Les sets déjà en collection sans sachet enregistré sont vérifiés en
    # arrière-plan (une fois par set et par jour), comme la relève des prix.
    bags.request_bag_check()
    params = []
    # Le numéro d'exemplaire se calcule une fois par set, pas une fois par pièce :
    # deux sous-requêtes corrélées par ligne de pièce rendaient « Mes sets » lent.
    sql = """
        WITH collected AS (
            SELECT id AS set_id, set_num, title, set_image_url, year, theme_name,
                   in_gathering, created_at,
                   ROW_NUMBER() OVER (PARTITION BY set_num ORDER BY id) AS copy_number,
                   COUNT(*) OVER (PARTITION BY set_num) AS copy_count
            FROM sets
            WHERE in_collection = 1
        ), totals AS (
            SELECT set_id, SUM(quantity) AS total, SUM(missing_quantity) AS missing
            FROM set_parts GROUP BY set_id
        )
        SELECT c.set_id, c.set_num, c.title, c.set_image_url, c.year, c.theme_name,
               c.in_gathering, c.copy_number, c.copy_count,
               COALESCE(t.total, 0) AS total, COALESCE(t.missing, 0) AS missing
        FROM collected c LEFT JOIN totals t ON t.set_id = c.set_id
    """
    if search:
        sql += " WHERE (c.set_num LIKE ? OR c.title LIKE ?)"
        params.extend([f"%{search}%"] * 2)
    sql += " ORDER BY c.created_at DESC, c.set_num"
    with db.database() as connection:
        rows = connection.execute(sql, params).fetchall()
        # Les notices sont partagees par reference : un comptage pour tous les exemplaires.
        instruction_counts = {
            row["set_num"]: row["total"]
            for row in connection.execute(
                "SELECT set_num, COUNT(*) AS total FROM set_instructions GROUP BY set_num"
            ).fetchall()
        }
        # Idem pour les sachets : stockes par reference, partages entre exemplaires.
        bag_counts = {
            row["set_num"]: row["total"]
            for row in connection.execute(
                "SELECT set_num, COUNT(*) AS total FROM set_bags GROUP BY set_num"
            ).fetchall()
        }
    sets = {}
    for row in rows:
        # Les pièces sont chargées à l'ouverture de la carte (voir set_parts_fragment).
        sets[row["set_id"]] = {
            "id": row["set_id"],
            "set_num": row["set_num"],
            "copy_number": row["copy_number"],
            "copy_count": row["copy_count"],
            "title": row["title"],
            "set_image_url": row["set_image_url"],
            "year": row["year"],
            "theme_name": row["theme_name"],
            "in_gathering": row["in_gathering"],
            "total": row["total"],
            "missing": row["missing"],
        }
    theme_groups = {}
    for set_item in sets.values():
        set_item["instruction_count"] = instruction_counts.get(set_item["set_num"], 0)
        set_item["bag_count"] = bag_counts.get(set_item["set_num"], 0)
        theme_groups.setdefault(set_item["theme_name"], []).append(set_item)
    return render_template(
        "sets.html",
        theme_groups=[
            {"name": name, "sets": theme_sets}
            for name, theme_sets in sorted(
                theme_groups.items(),
                key=lambda item: (
                    item[0] == "Thème non renseigné",
                    item[0].casefold(),
                ),
            )
        ],
        set_count=len(sets),
        search=search,
        has_api_key=bool(settings.setting_value("REBRICKABLE_API_KEY")),
    )



def _part_family(part_num):
    """Famille d'une référence LEGO : la référence privée de ses lettres de
    variante. « 4079b » et « 4079 » partagent la famille « 4079 » ; les
    sources (Bricks Per Bag, Rebrickable, BrickLink) désignent la même pièce
    avec ou sans lettre de variante (« Seat / Chair 2 x 2 » contre « … with
    Center Sprue Mark », « Equipment Wand Sprue » contre « … [Individual] »)."""
    base = str(part_num)
    while len(base) > 1 and base[-1].isalpha():
        base = base[:-1]
    return base


def _match_part(part, by_key, by_color, by_num, by_family):
    """Rapproche une pièce de sachet d'une pièce du set ou d'un composant.

    Trois étages stricts — référence + couleur, groupe de couleurs, référence
    seule quand elle est unique — puis un étage de famille : quand les deux
    sources désignent la même pièce avec des références de variante
    différentes, la famille (référence sans ses lettres de fin) les réunit,
    avec la même contrainte de couleur. Renvoie la pièce appariée ou None.
    """
    match = by_key.get((part["part_num"], part["color_id"]))
    if match is not None:
        return match
    candidates = by_color.get(
        (part["part_num"], colors.color_group_key(part["color_name"])), []
    )
    if len(candidates) == 1:
        return candidates[0]
    candidates = by_num.get(part["part_num"], [])
    if len(candidates) == 1:
        return candidates[0]
    family = _part_family(part["part_num"])
    candidates = [
        candidate for candidate in by_family.get(family, [])
        if candidate["color_id"] == part["color_id"]
    ]
    if len(candidates) == 1:
        return candidates[0]
    candidates = [
        candidate for candidate in by_family.get(family, [])
        if colors.color_group_key(candidate["color_name"])
        == colors.color_group_key(part["color_name"])
    ]
    if len(candidates) == 1:
        return candidates[0]
    candidates = by_family.get(family, [])
    if len(candidates) == 1:
        return candidates[0]
    return None


def _bag_part_sort_key(part, bag_sort):
    """Ordre des pièces d'un sachet : les mêmes règles que tous les écrans —
    la référence identifie la pièce, toutes ses couleurs restent côte à
    côte. Tri type : famille de la pièce (pièce du set, composant de
    figurine, hors inventaire) puis référence. Tri couleur : groupe de
    couleurs puis référence."""
    owned = part.get("set_part")
    component = part.get("minifig_component")
    source = owned or component or part
    name = str(part["part_name"]).casefold()
    reference = str(part["part_num"])
    color_key = colors.color_group_key(source.get("color_name") or "")
    if bag_sort == "type":
        if component is not None or (owned and owned.get("item_type") == "minifig"):
            rank = 1
        elif owned is not None:
            rank = 0
        else:
            rank = 2
        return (rank, reference, name, color_key)
    return (color_key, reference, name)





def _set_piece_data(connection, set_id, only_collected=True, bag_sort="color"):
    """Pièces et sachets d'un set, résolus l'un contre l'autre.

    Renvoie (set_item, bags). Chaque pièce de sachet retrouve sa carte de set
    par référence + couleur, puis par groupe de couleurs, puis par référence
    seule quand elle est unique, puis par **famille de référence** (la
    référence privée de ses lettres de variante : « 4079 » contre « 4079b ») ;
    les pièces de sachet qui n'existent pas dans l'inventaire rejoignent la
    liste des pièces, sinon elles y manqueraient. Les composants des
    figurines vivent dans `minifig_parts`, pas dans `set_parts` : une pièce de
    sachet qui est un composant de figurine est donc rapprochée des
    composants du set (mêmes étages), sinon elle dupliquerait la tuile déjà
    suivie dans le panneau de la figurine.
    `only_collected=False` ouvre la fiche aux sets seulement recherchés (le
    bouton « Construire » de « Pièces à réunir » les mène à leur fiche).
    """
    collected_clause = " AND s.in_collection = 1" if only_collected else ""
    set_row = connection.execute(
        """
        SELECT s.id, s.set_num, s.title, s.set_image_url, s.year, s.theme_name,
               s.in_gathering, s.in_collection,
               (SELECT COUNT(*) FROM sets c WHERE c.set_num = s.set_num) AS copy_count,
               (SELECT COUNT(*) FROM sets c WHERE c.set_num = s.set_num AND c.id <= s.id) AS copy_number,
               COALESCE(SUM(p.quantity), 0) AS total,
               COALESCE(SUM(p.missing_quantity), 0) AS missing
        FROM sets s LEFT JOIN set_parts p ON p.set_id = s.id
        WHERE s.id = ?""" + collected_clause + """
        GROUP BY s.id
        """,
        (set_id,),
    ).fetchone()
    if set_row is None:
        return None, None
    part_rows = connection.execute(
        """
        SELECT id AS part_id, part_num, part_name, color_id, color_name,
               quantity, missing_quantity, image_url, item_type
        FROM set_parts WHERE set_id = ?
        ORDER BY color_name COLLATE NOCASE, part_name COLLATE NOCASE
        """,
        (set_id,),
    ).fetchall()
    set_item = dict(set_row)
    set_item["parts"] = []
    for row in part_rows:
        part = dict(row)
        # Sticker : sa couleur sans teinte devient le groupe « Sticker ».
        part["color_name"] = colors.effective_color_name(part["part_name"], part["color_name"])
        # Graphies multiples d'une même couleur : une seule carte dans la liste du set.
        part["color_label"] = colors.color_group_label(part["color_name"])
        part["color_key"] = colors.color_group_key(part["color_name"])
        set_item["parts"].append(part)
    set_bags = bags.load_bags(connection, set_row["set_num"])
    by_key = {}
    by_color = {}
    by_num = {}
    by_family = {}
    for part in set_item["parts"]:
        by_key[(part["part_num"], part["color_id"])] = part
        by_color.setdefault((part["part_num"], part["color_key"]), []).append(part)
        by_num.setdefault(part["part_num"], []).append(part)
        by_family.setdefault(_part_family(part["part_num"]), []).append(part)
    # Composants des figurines du set : la même chaîne de rapprochement que
    # pour les pièces de set, car une pièce de sachet peut être un cheveu, un
    # torse ou une jambe de figurine plutôt qu'une pièce de l'inventaire.
    comp_by_key = {}
    comp_by_color = {}
    comp_by_num = {}
    comp_by_family = {}
    for fig_parts in (
        inventory.get_gathering_minifig_parts_map(set_id).get(set_id) or {}
    ).values():
        for comp in fig_parts:
            comp["color_name"] = colors.effective_color_name(comp["part_name"], comp["color_name"])
            comp["color_label"] = colors.color_group_label(comp["color_name"])
            comp_by_key.setdefault((comp["part_num"], comp["color_id"]), comp)
            comp_by_color.setdefault(
                (comp["part_num"], colors.color_group_key(comp["color_name"])), []
            ).append(comp)
            comp_by_num.setdefault(comp["part_num"], []).append(comp)
            comp_by_family.setdefault(_part_family(comp["part_num"]), []).append(comp)
    missing_from_inventory = {}
    for bag in set_bags:
        resolved = []
        for row in bag["parts"]:
            part = dict(row)  # les lignes SQLite ne se modifient pas
            part["color_name"] = colors.effective_color_name(part["part_name"], part["color_name"])
            match = _match_part(
                part, by_key, by_color, by_num, by_family
            )
            component = None
            if match is None:
                component = _match_part(
                    part, comp_by_key, comp_by_color, comp_by_num, comp_by_family
                )
            part["set_part"] = match
            part["minifig_component"] = component
            if match is None and component is None:
                # Pièce connue des sachets mais absente de l'inventaire du set :
                # elle rejoint la liste des pièces avec la quantité des sachets.
                entry = missing_from_inventory.setdefault(
                    (part["part_num"], part["color_id"]),
                    {
                        "part_id": None,
                        "part_num": part["part_num"],
                        "part_name": part["part_name"],
                        "color_id": part["color_id"],
                        "color_name": part["color_name"],
                        "quantity": 0,
                        "missing_quantity": None,
                        "image_url": None,
                        "item_type": None,
                        "color_label": colors.color_group_label(part["color_name"]),
                        "color_key": colors.color_group_key(part["color_name"]),
                        "from_bags": True,
                    },
                )
                entry["quantity"] += part["quantity"]
            resolved.append(part)
        bag["parts"] = resolved
        bag["parts"].sort(key=lambda part: _bag_part_sort_key(part, bag_sort))
    for entry in missing_from_inventory.values():
        set_item["parts"].append(entry)
    # Charte tri-couleur-type : chaque pièce porte le dossier qui la reçoit,
    # quel que soit le tri — dossiers de couleurs, ou dossiers de types
    # (catégories Rebrickable réelles, puis Figurines, Hors inventaire,
    # Autres) quand le tri est « type ».
    category_types = categories.category_types(
        connection, [part["part_num"] for part in set_item["parts"]]
    )
    for part in set_item["parts"]:
        (
            part["type_key"],
            part["type_label"],
            part["type_glyph"],
            part["type_order"],
        ) = inventory.type_folder(part, category_types.get(part["part_num"]))
        if bag_sort == "type":
            part["group_key"] = part["type_key"]
            part["group_label"] = part["type_label"]
            part["group_glyph"] = part["type_glyph"]
            part["group_hex"] = ""
        else:
            part["group_key"] = part["color_key"]
            part["group_label"] = part["color_label"] or "Couleur inconnue"
            part["group_glyph"] = ""
            part["group_hex"] = colors.lego_color_hex(part["color_name"])
    # Un seul ordre de tri pour tous les écrans : la référence identifie la
    # pièce, toutes ses couleurs restent côte à côte.
    set_item["parts"].sort(key=lambda part: inventory.part_sort_key(part, bag_sort))
    # Charte tri-couleur-type : comme « Pièces à réunir », les pièces déjà
    # trouvées glissent en fin de dossier au tri couleur ; au tri type,
    # jamais — une pièce doit rester côte à côte toutes ses couleurs. Tri
    # stable : l'ordre du tri défini survit dans chaque bloc.
    if bag_sort != "type":
        set_item["parts"].sort(key=lambda part: part["missing_quantity"] == 0)
    # Dossiers dans l'ordre du tri : catégories Rebrickable par identifiant,
    # ou couleurs alphabétiques figurines en dernier — les mêmes dossiers que
    # les autres écrans. Jinja trierait les clés du groupby à la lettre, ce
    # qui mélange les types.
    grouped = {}
    for part in set_item["parts"]:
        grouped.setdefault(part["group_key"], []).append(part)
    if bag_sort == "type":
        keys = sorted(grouped, key=lambda key: grouped[key][0]["type_order"])
    else:
        keys = sorted(
            grouped,
            key=lambda key: (
                grouped[key][0]["group_label"] == "Figurine",
                grouped[key][0]["group_label"].casefold(),
            ),
        )
    set_item["part_groups"] = [
        {
            "key": key,
            "label": grouped[key][0]["group_label"],
            "glyph": grouped[key][0]["group_glyph"],
            "hex": grouped[key][0]["group_hex"],
            "parts": grouped[key],
        }
        for key in keys
    ]
    return set_item, set_bags


def _set_images(connection, set_num):
    """Photos officielles en cache ; sinon on tente la fiche LEGO, en silence."""
    images = set_gallery.load_images(connection, set_num)
    if not images:
        try:
            found = set_gallery.fetch_official_images(set_num)
        except RuntimeError:
            found = []
        if found:
            set_gallery.remember_images(connection, set_num, found)
            images = found
    return images


def _set_detail(set_id, forced_view=None):
    """Rend la fiche d'un set (pièces, sachets, notices sur la même page).

    `forced_view` force la vue initiale : l'alias « Construire »
    (`/sets/<id>/notices`) ouvre l'onglet des notices. Les paramètres
    `vue`, `notice`, `construire` et `rechercher` viennent de l'URL.
    """
    view_param = request.args.get("vue", "")
    notice_id = request.args.get("notice", "")
    search_requested = request.args.get("rechercher") == "1"
    auto_search = request.args.get("construire") == "1"
    bag_sort = request.args.get("bag_sort", "color")
    with db.database() as connection:
        set_item, set_bags = _set_piece_data(
            connection, set_id, only_collected=False, bag_sort=bag_sort
        )
        if set_item is None:
            abort(404)
    manuals = instructions.saved_instructions(set_item["set_num"])
    # Un set sans notice enregistrée est cherché chez LEGO à l'ouverture de
    # l'onglet : l'utilisateur ne doit pas cliquer pour voir ce que LEGO a.
    auto_search = auto_search or not manuals
    selected = None
    if notice_id:
        selected = next((manual for manual in manuals if manual["id"] == notice_id), None)
        if selected is None:
            abort(404)
    elif manuals:
        selected = manuals[0]
    # Flèches du carrousel : elles désignent la notice voisine, en faisant le
    # tour du carrousel (la gauche ramène au dernier livre, la droite au premier).
    selected_index = next(
        (index for index, manual in enumerate(manuals) if manual == selected), 0
    )
    previous_manual = manuals[selected_index - 1] if len(manuals) > 1 else None
    next_manual = manuals[(selected_index + 1) % len(manuals)] if len(manuals) > 1 else None
    official = None
    error = None
    # La recherche LEGO n'est jamais appelée côté serveur sans demande : la
    # page s'affiche immédiatement puis le navigateur lance la recherche.
    if search_requested:
        try:
            official = instructions.find_lego_instructions(set_item["set_num"])
            saved_urls = {manual["source_url"] for manual in manuals if manual["source_url"]}
            for instruction in official:
                instruction["saved"] = instruction["url"] in saved_urls
        except (RuntimeError, ValueError) as exc:
            error = str(exc)
    with db.database() as connection:
        set_item["instruction_count"] = connection.execute(
            "SELECT COUNT(*) AS total FROM set_instructions WHERE set_num = ?",
            (set_item["set_num"],),
        ).fetchone()["total"]
    initial_view = forced_view or (view_param if view_param in ("parts", "bags", "notices") else None)
    open_view = initial_view or ("bags" if set_bags else "parts")
    return render_template(
        "set_detail.html",
        set=set_item,
        bags=set_bags,
        set_views=True,
        open_view=open_view,
        initial_view=initial_view,
        bag_sort=bag_sort,
        minifig_parts=inventory.get_minifig_parts_map(),
        minifig_parts_by_set=inventory.get_gathering_minifig_parts_map(set_id),
        manuals=manuals,
        selected=selected,
        previous_manual=previous_manual,
        next_manual=next_manual,
        official=official,
        search_error=error,
        auto_search=auto_search,
    )


@app.get("/sets/<int:set_id>")
def set_page(set_id):
    """Fiche d'un set : pièces, sachets et notices sur la même page."""
    return _set_detail(set_id)


@app.get("/sets/<int:set_id>/pieces")
def set_parts_fragment(set_id):
    """Pièces d'un set, chargées quand on déplie sa carte dans « Mes sets »."""
    bag_sort = request.args.get("bag_sort", "color")
    with db.database() as connection:
        set_item, set_bags = _set_piece_data(connection, set_id, bag_sort=bag_sort)
        if set_item is None:
            abort(404)
        images = _set_images(connection, set_item["set_num"])
    return render_template(
        "_set_parts.html",
        set=set_item,
        bags=set_bags,
        minifig_parts=inventory.get_minifig_parts_map(),
        # Pièces des figurines de ce set, avec leur reste à trouver : le même
        # composant que « Pièces à réunir ».
        minifig_parts_by_set=inventory.get_gathering_minifig_parts_map(set_id),
        images=images,
    )



@app.get("/inventaire")
def inventory_page():
    prices.request_price_refresh()
    search = request.args.get("q", "").strip()
    color_filter = request.args.get("color", "").strip()
    # Le filtre est comparé sur le nom officiel : « rouge » trouve les pièces « Red ».
    color_key = colors.color_group_key(color_filter) if color_filter else ""
    origin_filter = request.args.get("origin", "all").strip()
    if origin_filter not in {"all", "stock", "sets", "reserved", "mixed"}:
        origin_filter = "all"
    sort_by = request.args.get("sort", "color")
    if sort_by not in {"color", "type"}:
        sort_by = "color"

    with db.database() as connection:
        owned = inventory.get_owned_parts(connection)
        category_types = categories.category_types(
            connection, [part["part_num"] for part in owned.values()]
        )

        matched_keys = set()
        if search:
            like = f"%{search}%"
            matched_keys = {
                (row["part_num"], int(row["color_id"] or 0))
                for row in connection.execute(
                    """
                    SELECT DISTINCT p.part_num, p.color_id
                    FROM sets s JOIN set_parts p ON p.set_id = s.id
                    WHERE s.set_num LIKE ? OR s.title LIKE ?
                    """,
                    (like, like),
                ).fetchall()
            }

        # Une couleur saisie en français et une couleur Rebrickable sont la même ligne de menu.
        stock_colors = {}
        for row in connection.execute(
            """
            SELECT part_name, color_id, color_name FROM stock_parts
            UNION
            SELECT part_name, color_id, color_name FROM set_parts
            """
        ).fetchall():
            color_name = colors.effective_color_name(row["part_name"], row["color_name"])
            entry = stock_colors.setdefault(
                colors.color_group_key(color_name),
                {
                    "color_id": int(row["color_id"] or 0),
                    "color_name": colors.official_color_name(color_name),
                    "label": colors.color_group_label(color_name),
                },
            )
            # Un color_id connu prend le dessus sur une saisie manuelle sans identifiant.
            if not entry["color_id"] and row["color_id"]:
                entry["color_id"] = int(row["color_id"])
        stock_color_options = sorted(
            stock_colors.values(),
            key=lambda option: (option["label"].casefold(), option["color_id"]),
        )

    def matches_origin(part):
        if origin_filter == "stock":
            return part["stock_qty"] > 0
        if origin_filter == "sets":
            return part["set_qty"] > 0
        if origin_filter == "reserved":
            return part["reserved_qty"] > 0
        if origin_filter == "mixed":
            return (
                sum(
                    1
                    for quantity in (
                        part["stock_qty"],
                        part["set_qty"],
                        part["reserved_qty"],
                    )
                    if quantity > 0
                )
                >= 2
            )
        return True

    needle = search.casefold()
    parts = []
    for part in owned.values():
        part["color_name"] = colors.effective_color_name(part["part_name"], part["color_name"])
        if not matches_origin(part):
            continue
        if needle:
            haystack = " ".join(
                (
                    part["part_num"],
                    part["part_name"] or "",
                    *colors.search_terms(part["color_name"]),
                )
            ).casefold()
            if needle not in haystack and (part["part_num"], part["color_id"]) not in matched_keys:
                continue
        if color_key and colors.color_group_key(part["color_name"]) != color_key:
            continue
        part["color_label"] = colors.color_group_label(part["color_name"])
        part["color_key"] = colors.color_group_key(part["color_name"])
        (
            part["type_key"],
            part["type_label"],
            part["type_glyph"],
            part["type_order"],
        ) = inventory.type_folder(part, category_types.get(part["part_num"]))
        parts.append(part)

    # Charte tri-couleur-type : un seul ordre de tri pour tous les écrans —
    # la référence identifie la pièce, toutes ses couleurs restent côte à
    # côte ; dossiers de catégories Rebrickable réelles au tri type,
    # dossiers de couleurs (figurines en dernier) au tri couleur.
    parts.sort(key=lambda part: inventory.part_sort_key(part, sort_by))
    groups = inventory.group_parts(parts, sort_by, quantity_key="total")
    if sort_by == "color":
        groups.sort(key=lambda group: (group["name"] == "Figurine", group["name"].casefold()))

    menu_colors = colors.color_options(
        {part["color_name"] for part in owned.values()}
    )

    return render_template(
        "inventory.html",
        groups=groups,
        colors=menu_colors,
        color_filter=colors.official_color_name(color_filter),
        search=search,
        origin_filter=origin_filter,
        sort_by=sort_by,
        total_quantity=sum(part["total"] for part in parts),
        stock_quantity=sum(part["stock_qty"] for part in parts),
        set_quantity=sum(part["set_qty"] for part in parts),
        reserved_quantity=sum(part["reserved_qty"] for part in parts),
        part_count=len(parts),
        stock_color_options=stock_color_options,
        minifig_parts=inventory.get_minifig_parts_map(),
        show_prices=prices.prices_enabled(),
        total_price=round(
            sum(part["line_total"] for part in parts if part["line_total"]), 2
        ),
        priced_part_count=sum(1 for part in parts if part["line_total"]),
        price_refresh_date=prices.price_refresh_date() if prices.prices_enabled() else "",
        price_refresh_running=prices.price_refresh_running(),
    )



def verify_rows(api_parts, stock, in_sets):
    """Lignes d'un set vérifié, avec ou sans les pièces trouvées dans les sets."""
    rows = []
    for part in api_parts:
        needed = int(part.get("quantity") or 0)
        if needed <= 0:
            continue
        key = (str(part.get("part_num") or ""), int(part.get("color_id") or 0))
        stock_qty = stock.get(key, 0)
        sets_qty = in_sets.get(key, 0)
        take = min(needed, stock_qty)
        rows.append({
            "part_num": key[0],
            "part_name": part.get("part_name") or key[0] or "",
            "color_id": key[1],
            "color_name": part.get("color_name") or "Unknown",
            "item_type": part.get("item_type") or "part",
            "image_url": part.get("image_url") or "",
            "needed": needed,
            "stock": stock_qty,
            "in_sets": min(sets_qty, needed - take),
            "take": take,
            "to_buy": max(0, needed - stock_qty - sets_qty),
        })
    rows.sort(key=lambda row: (row["color_name"].casefold(), row["part_name"].casefold()))
    return rows


def verify_counts(rows):
    """Compteurs des rubriques, pour les pastilles de filtre du résultat."""
    return {
        "buy": sum(1 for row in rows if row["to_buy"]),
        "sets": sum(1 for row in rows if row["in_sets"]),
        "stock": sum(1 for row in rows if row["take"]),
        "mixed": sum(1 for row in rows if row["origin_count"] > 1),
        "ready": sum(1 for row in rows if not row["to_buy"]),
    }


def verify_purchase(rows, price_map):
    """Bilan d'achat : seulement les prix déjà relevés en base, aucun appel réseau."""
    to_buy_rows = [row for row in rows if row["to_buy"] > 0]
    priced_rows = [
        row for row in to_buy_rows if price_map.get((row["part_num"], row["color_id"]))
    ]
    return {
        "references": len(to_buy_rows),
        "priced_references": len(priced_rows),
        "amount": round(
            sum(
                row["to_buy"] * price_map[(row["part_num"], row["color_id"])]
                for row in priced_rows
            ),
            2,
        ),
    }


@app.get("/inventaire/verifier")
def verify_set_page():
    raw_set_num = request.args.get("set_num", "").strip()
    include_sets = request.args.get("sets", "1") != "0"
    context = {
        "set_num": raw_set_num,
        "include_sets": include_sets,
        "rows": [],
        "summary": None,
        "error": None,
        "existing_set_id": None,
        "has_api_key": bool(settings.setting_value("REBRICKABLE_API_KEY")),
        "set_info": None,
        "checked": False,
        "price_target_count": 0,
        "minifig_parts": inventory.get_minifig_parts_map(),
    }
    if not raw_set_num:
        return render_template("verify_set.html", **context)

    set_num = raw_set_num
    if "-" not in set_num:
        set_num = f"{set_num}-1"
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)?", set_num):
        context["error"] = f"Numéro de set invalide : {raw_set_num}."
        return render_template("verify_set.html", **context)

    context["set_num"] = set_num
    try:
        set_info, api_parts = verify.set_inventory(set_num)
    except (RuntimeError, ValueError) as error:
        context["error"] = str(error)
        return render_template("verify_set.html", **context)
    context["price_target_count"] = (
        len(prices.set_price_targets(api_parts)) if prices.prices_enabled() else 0
    )

    with db.database() as connection:
        target = verify.target_set(connection, set_num)
        exclude_set_id = target["id"] if target else None
        stock, in_sets = verify.available_quantities(connection, exclude_set_id)
    # Les deux modes sont calculés dans la même requête : la bascule dans la page
    # ne redemande ni le serveur ni l'inventaire du set chez Rebrickable.
    rows = verify_rows(api_parts, stock, in_sets)
    without_rows = verify_rows(api_parts, stock, {})
    keys = [(row["part_num"], row["color_id"]) for row in rows]
    with db.database() as connection:
        sources = verify.set_sources(connection, keys, exclude_set_id)
        # Mêmes sets que le compte « dans tes sets » : rangés et à réunir.
        holders = verify.set_sources(connection, keys, exclude_set_id, everywhere=True)
        price_map = prices.load_price_map(connection) if prices.prices_enabled() else {}
    ranking = verify.rank_sets(rows, sources)
    for row in rows:
        row["sources"] = sources.get((row["part_num"], row["color_id"]), [])[:2]
    verify.explain_origins(rows, holders, ranking, price_map)
    verify.explain_origins(without_rows, {}, [], price_map)

    variants = {}
    for use_sets, current_rows, current_ranking in (
        (True, rows, ranking),
        (False, without_rows, []),
    ):
        summary = verify.shares(current_rows)
        summary["complete"] = summary["to_buy"] == 0
        variants[use_sets] = {
            "rows": current_rows,
            "sections": verify.origin_sections(current_rows),
            "summary": summary,
            "chart_data": verify.chart_data(summary),
            "ranking": current_ranking,
            "purchase": verify_purchase(current_rows, price_map),
            "counts": verify_counts(current_rows),
        }
    active = variants[include_sets]
    other = variants[not include_sets]
    context.update(
        rows=active["rows"],
        rows_other=other["rows"],
        sections=active["sections"],
        sections_other=other["sections"],
        summary=active["summary"],
        summary_other=other["summary"],
        verify_chart_data=active["chart_data"],
        verify_chart_data_other=other["chart_data"],
        ranking=active["ranking"],
        purchase=active["purchase"],
        purchase_other=other["purchase"],
        count_buy=active["counts"]["buy"],
        count_sets=active["counts"]["sets"],
        count_stock=active["counts"]["stock"],
        count_mixed=active["counts"]["mixed"],
        count_ready=active["counts"]["ready"],
        count_buy_other=other["counts"]["buy"],
        count_sets_other=other["counts"]["sets"],
        count_stock_other=other["counts"]["stock"],
        count_mixed_other=other["counts"]["mixed"],
        count_ready_other=other["counts"]["ready"],
        show_prices=prices.prices_enabled(),
        set_info=set_info,
        existing_set_id=target["id"] if target and target["in_gathering"] else None,
        checked=True,
    )
    return render_template("verify_set.html", **context)



@app.get("/manquantes")
def missing_page():
    search = request.args.get("q", "").strip()
    color_filter = request.args.get("color", "").strip()
    sort_by = request.args.get("sort", "color")
    groups, menu_colors, parts = inventory.get_piece_groups(
        search, color_filter, sort_by, missing_only=True, owned_only=True
    )
    return render_template(
        "missing.html",
        groups=groups,
        group_columns=inventory.split_color_groups(groups),
        colors=menu_colors,
        parts=parts,
        search=search,
        color_filter=colors.official_color_name(color_filter),
        sort_by=sort_by,
        minifig_parts=inventory.get_minifig_parts_map(),
    )


@app.get("/parametres")
def settings_page():
    price_info = None
    if prices.prices_enabled():
        with db.database() as connection:
            priceable = prices.priceable_references(connection)
            covered = prices.priced_references(connection)
        price_info = {
            "covered": covered,
            "total": priceable,
            "date": prices.price_refresh_date(),
            "running": prices.price_refresh_running(),
            "progress": prices.price_progress(),
        }
    return render_template(
        "settings.html",
        saved_names=[name for name in settings.SETTING_FIELDS if settings.setting(name)],
        env_names=[name for name in settings.SETTING_FIELDS if os.environ.get(name, "").strip()],
        show_prices=settings.flag("SHOW_PRICES"),
        price_info=price_info,
        rate_text=rates.format_rate(rates.current_rate()),
        rate_date=rates.rate_refresh_date(),
        rate_running=rates.rate_refresh_running(),
    )


@app.post("/parametres")
def settings_update():
    if not auth.form_csrf_ok():
        abort(400)
    values = {name: request.form.get(name, "") for name in settings.SETTING_FIELDS}
    values["SHOW_PRICES"] = request.form.get("SHOW_PRICES") == "on"
    settings.save_settings(values)
    # Le journal ne garde que les noms des options : une clé reste un secret.
    touched = [name for name in settings.SETTING_FIELDS if name in request.form]
    app.logger.info("Paramètres : options mises à jour · %s", " · ".join(touched))
    return redirect(url_for("settings_page"))


@app.post("/parametres/taux")
def settings_refresh_rate():
    if not auth.form_csrf_ok():
        abort(400)
    if rates.rate_refresh_running():
        flash("Un relevé du taux est déjà en cours, patientez un instant.", "error")
        return redirect(url_for("settings_page"))
    rate = rates.refresh_now()
    if rate:
        flash(f"Taux mis à jour : {rates.format_rate(rate)} € pour 1 £.", "success")
    else:
        flash("Le service de change n'a pas répondu : le taux connu est conservé.", "error")
    return redirect(url_for("settings_page"))
