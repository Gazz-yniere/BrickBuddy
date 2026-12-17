# Démo GitHub Pages

La racine du site est une **vitrine** (`docs/index.html`) qui présente le projet et
renvoie vers la démo générée sous `/demo/`. Le workflow `.github/workflows/pages.yml`
exécute `scripts/build_demo.py` puis publie uniquement `_site/`, dossier généré et
ignoré par Git.

## Construire et essayer

```sh
python -m pip install -r requirements.txt
python scripts/build_demo.py
python -m http.server 8765 --directory _site
```

Ouvrir <http://localhost:8765/>, lire la vitrine puis cliquer sur « Ouvrir la démo »
pour rejoindre `/demo/`. Dans la démo : Mes sets, Pièces à réunir, Inventaire,
Vérifier un set et Pièces manquantes ; la fiche d'un set (vues Pièces /
Sachets / Notices) est reachable en cliquant sur une tuile. La démo porte deux
sets réels : **76428-1** (huit sachets, notice officielle LEGO avec sa couverture
dérivée) et **75193-1** (figurine Chewbacca en composants). Tester les cartes de
sets comme filtres à bascule, les filtres de recherche/couleur/origine, les
boutons +/−/✓, « Tout trouvé », le transfert du vrac et les onglets de la fiche.
Pour vérifier un set, essayer `76428-1` ou `75193-1` ; une autre référence
affiche un message explicite. « Réinitialiser la démo » efface les quantités
locales.

Pour tester un préfixe de projet Pages, construire avec
`python scripts/build_demo.py --output _site/BrickBuddy --base-path /BrickBuddy`,
servir `_site/`, puis ouvrir <http://localhost:8765/BrickBuddy/> : la vitrine est à
la racine du préfixe et la démo sous `/BrickBuddy/demo/`.
En CI, le préfixe vient de `actions/configure-pages`, y compris avec un domaine personnalisé.

## Fonctionnement et limites

- Le client de test Flask rend les **templates actuels** et leurs variantes de
  sélection de sets. Les CSS, polices, scripts et images sont copiés localement.
  Aucune modification des templates ou du code statique de l'application n'est requise.
- La base SQLite est créée dans un répertoire temporaire, peuplée depuis
  `docs/demo-data.json`, puis supprimée. Le fichier `.env` n'est pas chargé ; les
  clés API sont vides, les connexions réseau bloquées et les tâches de relève
  neutralisées. Aucune base utilisateur, notice privée, clé ou cookie de session
  n'est publiée.
- Les inventaires des deux sets réels, les sachets, les figurines et la notice
  viennent de `docs/demo-data.json` ; les images de `docs/demo-images`. Les
  quantités suivies et les prix sont **illustratifs**.
- `scripts/demo_runtime.js`, injecté seulement dans l'export, intercepte les
  lectures Flask et gère les écritures prises en charge côté navigateur. Les
  scripts de l'application continuent de gérer menus, fragments différés, filtres
  et popins. Les quantités et la sélection sont conserves dans `localStorage`,
  sans serveur.
- Les graphiques du dashboard et les analyses de vérification sont des
  instantanés du jeu initial (indiqué dans la démo), pas des calculs temps réel
  après modification. Les autres compteurs sont recalculés après les actions
  locales.
- L'ajout de vrac est limité aux couples référence/couleur préchargés. Les
  imports/exports, ajouts/suppressions/duplications de sets, recherches/
  téléchargements de notices et réglages nécessitent l'application complète et
  affichent un message ; aucune requête externe ni sauvegarde de secret n'est
  tentée. Les liens externes explicites (Rebrickable, BrickLink) restent des
  liens ordinaires, jamais requis par la démo.
- Reconstruire après une modification de l'interface : les pages ne sont pas une
  copie HTML entretenue à la main. Le workflow se déclenche sur les sources de
  l'app.

`docs/index.html` est la source de la vitrine : elle est copiée dans `_site/` à
chaque construction avec `site.css`, le logo et les captures. La démo est la
génération complète des gabarits de l'application, sous `/demo/`.