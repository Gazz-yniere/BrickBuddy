# Changelog

Les changements notables apportés à Brick Buddy sont consignés ici.

## v1.1.0 — 2026-12-17

### Ajouté

- **L'accueil suit les sachets et les couleurs** : une carte « Sachets »
  (sets avec sachets, sachets enregistrés, pièces dans les sachets) vient
  rejoindre les sept cartes de l'accueil, et la carte Inventaire annonce
  le nombre de « couleurs suivies ».
- La **répartition des pièces par sachet** arrive dans la fiche du set, pour
  les sets qui en ont : un dossier par sachet numéroté (et un dossier
  « hors sachets » pour les pièces livrées sans sachet), avec quantité, numéro,
  couleur et nom de chaque pièce. La relève depuis Bricks Per Bag (icône `package-variant` sur
  la ligne de la bascule, ou « Récupérer les sachets » sur la rangée de la
  tuile) **garde la liste en base** : les écrans la relisent sans jamais
  rappeler le site, et les sachets sont partagés entre tous les exemplaires
  d'un même set, comme les notices.
- Les sachets repliés tiennent sur **une rangée** comme sur Bricks Per Bag :
  badge numéroté, bande de vignettes des pièces, comptants « n unique • n
  pièces » et chevron ; déplié, les tuiles empilent sous le visuel la **quantité
  en avant**, le nom, la référence et la couleur (pastille teinte + libellé).
  Un select « Trier par : Couleur / Type » sur la ligne de bascule ordonne les
  pièces de chaque sachet (groupe de couleurs, ou famille de la pièce), sans
  recharger la page. La saisie manuelle des pièces de sachet en icône + quitte
  l'interface ; la route reste disponible.
- **Sans clé Rebrickable**, l'inventaire d'un set vient maintenant de
  **BrickLink** (la même base que BrickLink Studio) : ajouter un set ou
  actualiser son inventaire importe pièces, couleurs et quantités en un seul
  appel, sans clé. BrickLink ne donne ni sachets ni étapes de montage ; cette
  source remplace l'inventaire Rebrickable, pas les sachets.
- « **Mes sets** » devient une **grille de tuiles** comme sur Bricks Per Bag :
  grand visuel carré avec les pastilles superposées (notices en haut à gauche,
  sachets en haut à droite), puces thème et année, comptages « n sachets •
  n pièces » et référence `#…`, titre, statut, jauge et actions — toutes les
  informations des cartes précédentes sont gardées. Toutes les actions
  tiennent sur une seule ligne sous le visuel ; le clic sur la tuile ouvre
  sa fiche (voir plus bas).
- Les sachets sont interrogés **à l'ajout de chaque set** et, pour les sets
  **déjà dans ta collection**, vérifiés automatiquement une fois par jour quand
  tu ouvres « Mes sets » : un set sans sachet dans la source est tracé pour ne
  pas être relancé en boucle. L'icône `package-variant` de chaque tuile
  garde le bouton **« Récupérer les sachets »** pour relancer la relève à la main.
- **Une popin d'info remplace le message discret** quand la relève des sachets
  ne trouve aucun sachet numéroté dans la source : « Aucun sachet pour ce set »
  s'affiche en dialogue, avec renvoi vers la vue « Pièces » ; le paramètre qui
  l'a ouverte est retiré de l'URL pour qu'un rechargement ne la rouvre pas. Le
  formulaire « Récupérer les sachets » de la rangée porte maintenant son jeton
  CSRF — c'est la seule route qui le vérifie, elle répondait 400 au
  clic.
- **La recherche des notices officielles se lance seule** à l'ouverture de
  l'onglet « Notices » d'un set qui n'a aucune notice enregistrée : plus
  besoin de cliquer pour voir ce que LEGO propose ; les sets qui ont déjà des
  notices en base ne sont pas relancés.
- La **fiche d'un set** (`/sets/<id>`, ouverte par un clic sur la tuile)
  réunit en un seul endroit les **pièces**, les **sachets** et les **notices**
  du set, derrière une bascule « Pièces / Sachets / Notices » ; l'onglet
  choisi survit aux actions (ajout de pièce, relève des sachets). La vue
  « Sachets » ajoute « n× dans ce sachet » sur chaque tuile ; les pièces des
  sachets que l'inventaire ne listait pas rejoignent la vue « Pièces » avec la
  puce « n× dans les sachets ». Les vues pièces et sachets montrent les
  **mêmes tuiles de pièces que le reste du site** — fini la simple liste de
  lignes.
- Une **API pour la machine de tri** (`/api/v1/…`) : la machine envoie les briques
  qu'elle identifie et elles rejoignent le vrac de l'inventaire, prêtes à être
  réparties avec « prendre dans le vrac ». Un jeton dédié
  (`BRICKBUDDY_API_TOKEN`, enregistrable sur « Paramètres » ou dans le `.env`)
  protège les appels ; sans jeton configuré, l'API reste éteinte. Chaque brique
  porte un identifiant qui rend son envoi idempotent : un renvoi ne double-compte
  jamais. L'API expose aussi le catalogue des références connues (catégorie
  Rebrickable comprise), une file des pièces non identifiées avec photo et
  dimensions, leur résolution vers le vrac, et une sonde de connectivité.

- **Le tri par type range les pièces comme les bacs de tri** : un dossier
  par **catégorie Rebrickable réelle** (nom tel quel), puis « Figurines »,
  « Hors inventaire » et « Autres » ; au sein d'un dossier, **une pièce
  réunit toutes ses couleurs côte à côte** avant de passer à la suivante —
  « toutes les cheese slopes, puis les autres ». Le tri se passe **de la
  même manière sur tous les écrans** (Pièces à réunir, Pièces manquantes,
  Inventaire, fiche du set, tri dans un sachet) : un seul ordre codé, la
  référence identifie la pièce.
- **Les planches de stickers forment leur groupe « Sticker »** : sans
  couleur réelle (« [No Color/Any Color] »), elles s'affichent sous ce nom
  plutôt que sous une couleur sans teinte — sur tous les écrans, dans le
  menu « Couleur » comme dans les dossiers.

### Sécurité

- **Audit complet** : aucun secret en base de données de version (`.env`,
  bases, `data/`, `instance/` ignorés ; `.env.example` sans valeur réelle),
  SQL 100 % paramétré, comparaisons en temps constant (mot de passe, CSRF,
  jeton API), cookies HttpOnly/SameSite, redirections verrouillées, routes
  média verrouillées par clé hexadécimale, hôtes allowlistés et tailles
  plafonnées, pas de mode debug.
- **Faille XSS corrigée** : les attributs `data-*` et `title` des tuiles de
  pièces étaient concaténés sans échappement puis passés à `|safe` — un nom
  ou une référence externe contenant des guillemets ou des balises pouvait
  fermer un attribut. Chaque valeur passe maintenant par le filtre `attr`
  (`html.escape`, `str` natif) ; le piège de `|e` (propagation `Markup` qui
  échappe les guillemets littéraux de la concaténation) est documenté dans
  `.operator/specs/securite.md`, avec test de régression sur l'inventaire.

### Modifié

- **La démo tourne sur deux sets réels** (76428-1 et 75193-1) : inventaires,
  sachets, figurines et notice officielle avec sa couverture dérivée viennent
  de `docs/demo-data.json` et `docs/demo-images` ; le bandeau de la démo annonce
  désormais « deux sets réels, quantités et prix fictifs ».
- **README refait court** : une présentation d'une page ; captures régénérées
  (`docs/screenshots`) qui collent à l'interface actuelle.
- **Audit de code mort** : six règles CSS plus jamais référencées supprimées —
  pastilles de légende `.dot`, `.dot-found`, `.dot-missing` (remplacées par
  `.dash-swatch`), règle svg du bouton « tout trouvé » (devenu glyphe MDI),
  `.candidate-card .empty-parts` et `.verify-qty`. Rien d'autre de mort :
  tokens, fonctions JS, defs Python (routes, décorateurs Flask, fixture
  autouse, callbacks du parseur), templates, routes, macros et assets sont
  tous référencés.
- **Le site est réduit à une charte graphique simple** (charte réécrite le
  17/12/2026) : le système de tokens tombe de ~120 variables à 6 neutres
  (`--bg`, `--surface`, `--surface-2`, `--line`, `--ink`, `--muted`) + 4
  couleurs (`--accent` ambre, `--ok` vert, `--bad` rouge, `--accent-soft`),
  2 rayons (`--radius` 10 px + pilule) et 1 ombre ; les ~20 gris quasi
  identiques convergent, les 12 rayons et les 4 ombres disparaissent. Les
  couleurs de texte se réduisent : ambre pour les actions, comptes et
  liens, vert pour trouvé et prix, rouge pour les retraits et dangers, le
  reste en encre ou gris — les libellés colorés (chip « SETS », ligne
  « PRIX », eyebrows majuscules au-dessus des titres) deviennent neutres,
  seule la valeur garde sa teinte. Les 6 teintes par set restent en palette
  utilitaire. `components.css` devient la bibliothèque de composants
  unique (boutons, puces, cartes, chevrons, popins) ; les feuilles de vue
  ne gardent que la mise en page de leur écran ; `responsive.css` ne porte
  plus que les replis structurels.
- **`variables.css` devient le seul fichier à modifier pour changer
  l'allure du site** : tous les dérivés (survols, fonds teintés, contours)
  sont calculés une fois par `color-mix` (`--accent-line`, `--accent-tint`,
  `--ok-tint`, `--bad-ink`…) puis réutilisés sans recalcul ; la typographie
  se limite à cinq tailles tokenisées (`--fs-11/12/14/18/22`, plus aucun
  littéral `font-size` dans les feuilles) ; les tailles de composants sont
  tokenisées aussi (`--btn-h` 36 px, `--btn-h-sm` 29 px, `--icon-btn` 30 px,
  `--icon-btn-lg` 40 px, `--step-size` 26/34/22 px) ; les coques communes
  (surface, encastrée, bouton-icône rond) sont groupées en une règle par
  famille dans components.css ; le badge « en lecture » unique en 10 px
  rejoint l'échelle en 11 px et l'étincelle ✦ du topbar disparaît.
- **Toutes les icônes du site passent aux Material Design Icons** (charte
  §9) : police vendored dans `static/vendor/mdi`, plus aucun glyphe texte
  ni SVG inline — navigation, rangées de commandes, badges, flèches,
  placeholders et popins portent des glyphes MDI nommés. Le menu « ⋯ » des
  cartes de set disparaît : chaque action secondaire (suivi, tout trouvé,
  Rebrickable, exemplaire, sachets, inventaire, métadonnées, retraits)
  devient une icône directe sur la rangée, avec son titre et son
  aria-label nommés.
- **Une seule taille d'icône sur tout le site** : tous les glyphes MDI
  mesurent 18 px (`--icon-size`), posée par une règle globale qui l'emporte
  sur les formats disparates de chaque feuille ; les chevrons des blocs
  repliables deviennent des glyphes `mdi-chevron-down` pivotés à
  l'ouverture, et les placeholders d'image sans visuel passent de l'emoji
  🧱 au glyphe `package-variant`.
- **La zone de boutons d'une carte de set vit toujours sur deux rangées** :
  la rangée principale ne porte que la recherche (« Rechercher » /
  « Voir les pièces »), son slot réservé même vide ; la rangée secondaire
  les actions en icônes alignées à droite — retrait de l'exemplaire en
  corbeille rouge en bout de rangée, repliable sur plusieurs rangées
  faute de place — plus aucun débordement de la tuile ; le doublon
  « Voir la fiche » disparaît (l'icône Rebrickable y pourvoit déjà).
- **La vue « Pièces » d'un set range les pièces trouvées après celles à
  trouver** : comme « Pièces à réunir », les pièces déjà trouvées (grisées)
  glissent en fin de dossier au tri couleur, tri stable qui garde l'ordre du
  tri défini dans chaque bloc ; au tri type, aucune pièce ne quitte son rang.
- **Une échelle de padding et de marges gouverne tout le site** (charte
  §4 bis) : boutons normal `0 14px` / petit `0 11px`, icônes rondes `30px`
  partout (la rangée de commandes de « Mes sets » n'a plus de pastille de
  32 px isolée), écart de rangée `6px`, groupe pas à pas `3px`, puces et
  pastilles `8px` horizontaux, rayon `8px` sur tout ce qui est rectangulaire,
  popins à leurs mesures figées ; les rangées de commandes de
  « Mes sets » se tiennent désormais au gabarit du reste du site.
- **Audit du site entier contre cette échelle** : toutes les rangées de
  boutons respirent à `6px` (formulaire de filtres, de vérification, ajout
  manuel, ajout de vrac, export de collection, actions des popins, barre du
  haut) ; la rangée d'une pièce garde `5px` entre ses groupes logiques et
  `3px` entre ses boutons pas à pas, regroupés dans `.set-step-group` ; le
  pas compact suit `--step-size` jusque dans le vrac de l'inventaire ;
  déconnexion et bouton de connexion reviennent au `36px` de la charte ;
  flèches du carrousel à `40px` (30 px sous 560 px) et bouton menu du
  portable à `40px` rond ; pas compacts à `34px` au tactile — seule hauteur
  dérogatoire, documentée ; règles mortes et écarts inventés (9, 7, 8, 10, 16 px) supprimés.
- **Les cartes de notice montrent la vraie couverture LEGO** : pour les PDF
  hébergés sur le CDN « dbix », la couverture est le PNG portant le même
  chemin que le PDF (vérifié 200 image/png) — plus de carré vide sur ces
  notices ; les tuiles de téléchargement en profitent aussi.
- **La popin d'info n'a plus de carré décoratif** : le dialogue « Aucun
  sachet pour ce set » ne garde que son titre, son texte et le bouton
  « Compris » ; la popin de confirmation garde son icône ronde.
- **Une charte graphique gouverne désormais tout le site** : tous les badges
  et puces deviennent des pilules d'une seule famille (la couleur porte seule
  le sens : ambre pour les quantités, sarcelle pour les notices, vert trouvé,
  rouge manquant, gris neutre) ; rayons et paddings suivent une échelle par
  niveau (tuiles 10 px, panneaux 12 px, visuels internes 7 px) ; la
  typographie est arrondie à cinq pas (11/12/14/18/22 px) ; les boutons se
  figent en trois tailles (36 px, 29 px, icônes rondes) et les champs
  partagent le gabarit des boutons (36 px, rayon 8 px) ; les états vides
  deviennent un composant unique (glyphe, titre, une ligne) ; survol, focus
  clavier (contour violet 2 px) et désactivé sont unifiés ; les camemberts et
  barres gardent leur palette figée.
- **Une seule tuile de pièce pour tout le site** : « Pièces à réunir »,
  « Pièces manquantes », l'Inventaire et la fiche du set (vues « Pièces » et
  « Sachets ») partagent le même squelette — nom en bandeau superposé au
  visuel, puis ligne de titre avec la **référence en gras** et le comptant de
  l'écran (manquant/total, « ×n », « n× »), puis ligne de couleur avec
  **pastille teinte + libellé** : la référence et la couleur sont toujours
  visibles, plus jamais gardées au survol. Les tuiles des quatre écrans ont
  **la même taille et le même comportement** selon la largeur de la fenêtre
  (grille identique : six colonnes sur grand écran, deux sur petit écran).
  Les visuels arrondis coupent maintenant nettement leur contenu : plus de
  pixels blancs aux coins. **La puce du numéro d'un set reprend la
  teinte du set en recherche** (fond teinté, encre contrastée) : on voit
  d'un coup d'œil à quel set une pièce est assignée.
- **Les tuiles de pièces ne se cliquent plus** : sur « Pièces à réunir »
  comme sur tous les écrans, un clic sur une tuile ne change aucun compteur
  — seuls les boutons ✓/−/+ de chaque ligne agissent ; plus de curseur
  pointeur ni de bordure renforcée au survol.
- **Toutes les zones dépliables du site partagent le gabarit de
  « Pièces à réunir »** : mêmes cartes, mêmes en-têtes teintés (hauteur
  70 px, titre 18 px + comptant), mêmes chevrons, même écart de 14 px entre
  dossiers — thèmes de « Mes sets », groupes de la fiche du set et
  dossiers de sachets rejoignent les groupes de pièces ; l'état ouvert de
  chaque dossier survit aux remplacements de page.
- **Retirer un exemplaire devient un bouton visible** : la rangée de
  commandes de chaque tuile de « Mes sets » porte un bouton étiqueté
  « Retirer » (glyphe corbeille, teinte de retrait) avec sa popin de
  confirmation — plus d'icône ronde isolée difficile à repérer.
- La page **« Construire » a disparu** : tout vit dans la fiche du set. Le
  bouton « Construire » des tuiles et son entrée de menu « ⋯ » sont retirés ;
  les notices s'ouvrent dans l'onglet « Notices » de la fiche, atteint par la
  bascule qui suit le bandeau. Les anciens liens (`/sets/<id>/notices`, flèches
  du carrousel, bouton « Construire » de « Pièces à réunir ») ouvrent cette
  fiche sur l'onglet des notices.
- Le **bandeau de la fiche** est compact : le visuel est réduit, la référence
  `#…` est collée au titre, et « n à trouver » partage la ligne de la jauge au
  lieu d'une colonne isolée. Le carrousel d'images de la fiche est supprimé.
- La **gestion des sachets** quitte la vue « Sachets » : la relève et la saisie
  manuelle deviennent des icônes (▦ et +) sur la ligne de la bascule, et le
  bouton « Retirer » de chaque sachet est retiré.
- Le **lecteur de notice** se charge à l'ouverture de l'onglet « Notices » :
  tant que l'onglet est fermé, le PDF n'est pas téléchargé, et le bandeau du
  lecteur est plus court.
- La vue **« Sachets »** est une vue de tri **en lecture seule** : plus de
  comptage ni de boutons ✓/−/+ sur ses tuiles, le suivi des pièces vit dans la
  vue « Pièces », qui garde la même fonction de base (compteur, ✓, −, +). Le
  nombre de pièces par tuile devient une **pastille ambre** qui affiche juste
  le nombre, à côté du nom de la pièce (« 2× ») : le dossier est déjà un
  sachet, écrire « dans ce sachet » n'apporte rien.
- Le grisage des pièces **entièrement trouvées** est gardé dans la vue
  « Pièces » et le reste du site : seule l'image se fonce, les textes et les
  boutons restent actifs. En revanche la vue « Sachets », qui sert à trier les
  sachets, n'est **jamais grisée** : ses tuiles montrent les couleurs réelles.

### Corrigé

- **Les champs de clé des paramètres s'alignent sur la même verticale** :
  chaque ligne était un flex avec un libellé de largeur variable, si bien que
  les trois champs de saisie démarraient à des x différents (447/430/458 px).
  La colonne de libellés fait maintenant 150 px fixes (le plus long des
  trois) ; la case à cocher garde sa ligne libre.
- **Les coins blancs des visuels de pièces ont disparu** : le cadre de
  l'image (`part-image-wrap`) clippe ses enfants à `var(--radius)` sur sa
  border-box, soit 9 px sur la boîte de l'image, alors que l'image et le
  libellé arrondissaient à 10 px ; les arcs décalés laissaient voir le fond
  blanc du cadre dans les coins — invisible sur une carte blanche, visible
  en gris sur les pièces trouvées. L'image et le libellé arrondissent
  maintenant à `calc(var(--radius) - 1px)`, arcs alignés sur le clip.
- **La proposition de notice affiche toujours sa miniature avant le
  téléchargement** : la page LEGO ne porte pas toujours la couverture du
  livret (76428 : seulement la boîte du set, rejetée par la liste des
  hôtes de couverture). Quand ni le parser ni le blob JSON ne rendent une
  couverture valide, `find_lego_instructions` la dérive du PDF avec la même
  règle que la carte enregistrée ; la tuile de téléchargement ne montre
  plus de carré vide.
- Le ✓ du bouton « valider » des cartes « Pièces à réunir » n'était pas
  centré dans sa pastille : le glyphe SVG reposait sur la ligne de base du
  texte, et l'espace réservé aux descendants le poussait au-dessus du centre.
  Le glyphe est maintenant un item de grille centré dans la pastille.
- Les pièces d'une figurine livrées dans un sachet (des cheveux, un torse…)
  apparaissaient **deux fois** sur la fiche du set : une carte isolée
  « dans les sachets » et la tuile déjà suivie dans le panneau de la figurine.
  Le rapprochement des sachets passe maintenant aussi par les composants des
  figurines du set : la pièce de sachet retrouve le composant — tuile dans la
  vue « Sachets », panneau dans la vue « Pièces » — sans carte dupliquée.
- L'onglet « Notices » de la fiche du set débordait de la page : le panneau
  des notices s'élargissait au-delà de la zone de contenu (la page défilait
  horizontalement et les cartes du carrousel sortaient de l'écran). Le
  carrousel défile maintenant à l'intérieur du panneau, comme avant.
- Une même pièce désignée par des **références de variante différentes**
  (Bricks Per Bag liste la référence base « 4079 », l'inventaire du set la
  porte sous sa variante « 4079b ») créait une carte isolée « dans les
  sachets » alors que la pièce était déjà suivie : le rapprochement compare
  maintenant les **familles de référence** (la référence privée de ses lettres
  de fin), avec la même contrainte de couleur, et réunit les deux sources
  sans doublon.
- Les pièces des sachets que l'inventaire du set ne listait pas
  s'affichaient sans image ni boutons et manquaient de la vue « Pièces » :
  elles rejoignent maintenant cette vue avec la puce « n× dans les sachets »,
  quantités sommées par pièce.
- La recherche de notices officielles trouvait « aucune notice » sur des sets que
  LEGO héberge désormais sur son nouveau CDN (`assets.prod.dbix.i.lego.com`,
  ex. 75273) : la recherche accepte maintenant les deux CDN officiels, l'ancien
  `www.lego.com/cdn/product-assets/product.bi.*` et le « dbix ».
- **La recherche de notices est passée d'une source à une chaîne** : page
  service LEGO en `fr-fr` puis en `en-us`, reprise une fois sur coupure
  réseau, repli sur le blob JSON intégré à la page quand LEGO rend la liste
  sans ancres cliquables, couvertures servies par le redimensionneur dbix
  acceptées comme miniatures, et recherche automatique qui se repasse une
  fois côté navigateur — un set comme 60197-1 (Passenger Train) retrouve ses
  cinq livrets même quand une des sources manque.

## 1.0.4

### Ajouté

- « **Vérifier un set** » propose **« Relever les prix de ce set »** quand le set
  vérifié contient des références BrickOwl sans prix à jour. Un clic enregistre
  ces références et lance leur relevé en arrière-plan, sans attendre la relève
  quotidienne de l'inventaire.
- « **Mes sets** » indique si chaque exemplaire est complet et montre la part de
  pièces trouvées. Un inventaire sans pièces est indiqué comme incomplet. Une
  seule action est mise en avant par set ; les autres sont regroupées dans un
  menu « ⋯ » ouvert au clic, accessible au clavier et sur écran tactile. Les
  boutons du bloc d'ajout sont alignés sur la taille du site.
- Une **jauge de progression** dans le bloc « Prix des pièces » de « Paramètres »
  indique combien de pièces ont été traitées pendant une relève, reste visible
  quelques secondes après une course courte, puis s'arrête d'elle-même.
- « **Vérifier un set** » affiche un camembert de possession, la répartition
  vrac / sets / manquant, et une liste ordonnée des sets de la collection à
  démonter pour récupérer le plus de pièces possible. Chaque pièce indique où la
  récupérer. Aucune quantité n'est modifiée.
- L'accueil affiche quatre panneaux « État de la collection » : donuts de
  complétion, répartition des pièces et thèmes, ainsi que l'avancement des sets à
  assembler. Les donuts affichent les pourcentages dans l'anneau et le détail au
  survol ; Highcharts est livré en local. Les cartes résument
  la collection avec des barres de catégories, de notices et une courbe de valeur.
  Tous les chiffres viennent des données réelles.

### Modifié

- Le site GitHub Pages affiche une **vitrine du projet** à la racine, avec un lien
  vers la démo réelle générée depuis les gabarits de l'application, sous `/demo/`.
- Dans « Vérifier un set », le choix « avec / sans sets à démonter » se fait
  depuis le résumé et change l'analyse instantanément : les quantités, les
  graphiques et le classement suivent le mode choisi sans nouvelle requête, ni
  nouvel appel à Rebrickable.
- Dans « Mes sets », « Voir les pièces » a sa propre teinte bleu/teal : elle se
  distingue du vert « Construire » et de l'orange « Rechercher » d'un coup d'œil.

### Corrigé

- Les boutons icône de « Mes sets » et « Pièces à réunir » n'affichent plus deux
  symboles pendant une action : la roue de chargement prend la place du glyphe
  au lieu de s'ajouter à côté, et le bouton garde sa taille.
- **Les photos des sets se téléchargent à nouveau** à l'ouverture d'une carte de
  « Mes sets » : LEGO refuse désormais l'accès automatique à ses pages produit,
  donc les images sont lues dans l'API officielle de LEGO. Le carrousel affiche
  la photo principale et une vue alternative, enregistrées dans les données
  locales. Une carte encore sans photo retente le téléchargement à la prochaine
  ouverture, sans recharger la page.
- Les donuts de complétion et de répartition des pièces affichent leurs parts
  sans légende extérieure, avec leur détail au survol. Les barres de catégories
  sont normalisées par rapport à la catégorie la plus représentée, sans modifier
  les pourcentages réels. La légende de « Pièces à réunir » reste sur une ligne par source.
- **Les prix se mettent à jour sur une collection déjà importée** : la recherche
  des références BrickOwl gardait la base verrouillée pendant ses requêtes. Dès
  que deux sets attendaient leurs références, la relève s'arrêtait avant le
  premier prix. Les écritures sont maintenant regroupées à la fin de la recherche.
- Le bouton **« Rafraîchir les prix »** relance la file sans redemander les prix
  déjà à jour : une course ne traite que les références absentes ou âgées de plus
  de 24 h, même quand on ajoute de nouveaux sets.
- **Les figurines ont aussi une valeur estimée** : calculée à partir des prix des
  composants déjà relevés, sans requête supplémentaire chez BrickOwl. Le prix de
  chaque composant s'affiche dans la liste « Pièces de cette figurine ».
- La relève quotidienne part de **l'accueil**, la page d'entrée, et pas seulement
  de l'inventaire : les prix sont mis à jour dès que l'application est ouverte.
- Une pièce dont la référence répond en erreur ne bloque plus la relève : elle est
  sautée, les suivantes continuent, et la course ne s'arrête qu'après cinq échecs
  de suite.
- **Les pièces noires ont un prix** : la couleur 0 de Rebrickable était prise
  pour un marqueur de figurine et écartée de BrickOwl. La table des couleurs et
  les références enregistrées sont corrigées, et une migration nettoie une seule
  fois les anciens marqueurs vides.
- Le décompte « prix connu pour … sur … » ne compte plus les figurines comme des
  références à prix ; il inclut les sets en recherche. Les pastilles d'origine des
  clés ont maintenant une largeur fixe et la case « Afficher les prix » prend
  l'accent du thème. Chaque clé tient sur une seule ligne (libellé, champ, note,
  pastille en fin de ligne) sur grand écran, et se répartit sur petit écran. La
  pastille est **verte pour le `.env`, orange pour la base**, grise sinon.
- **« Mes sets » s'ouvre vite** : le numéro d'exemplaire est calculé une fois par
  set, et les pièces ne sont plus envoyées d'un coup pour toute la collection —
  elles arrivent quand on déplie une carte. Sur 2400 pièces, la page passe de
  4,2 Mo / 220 ms à 197 Ko / 15 ms. Les actions restent une **grille structurée**
  à toute largeur : une ligne au-delà de 1080 px, deux lignes en dessous, trois
  sur mobile avec `+` et le retrait groupés en fin de grille.
- Les en-têtes de page (`page-intro`) sont **dans la topbar** : titre orange avec
  l'icône ✦, description, et compteurs ou statistiques à droite. La barre du haut
  et le pied sont alignés avec la zone de contenu, et un espace sépare le tout du
  haut de la page. Sur petit écran, la description est masquée.
- Le bloc du lecteur PDF reprend **`--panel`** comme les autres cartes du thème
  (bandeau, cadre, fond d'attente). La barre d'outils interne au lecteur du
  navigateur reste sous le contrôle du navigateur et ne peut pas être recolorée
  par le site.
- Les compteurs de l'inventaire sont dans la topbar, avec « Prix relevés » sur la
  même ligne que la valeur estimée. Les filtres sont **repliés par défaut**,
  titrés « Filtres » avec le chevron des cartes de sets, et s'appliquent dès le
  changement d'une option : les boutons « Appliquer » et « Effacer » ont disparu.
- Le menu principal ne colle plus au logo sur grand écran. Les pastilles de
  notices des cartes gardent la **même taille et le même libellé** à toutes les
  largeurs (plus de libellé masqué sur petit écran).
- Le lien « Exporter la liste » du haut de « Pièces manquantes » a été retiré :
  les deux boutons du bas (BrickLink XML, BrickOwl CSV) suffisent.
- « Ajouter du vrac » est un **formulaire toujours visible** : une ligne courte
  (référence, quantité, couleur) et, juste dessous, les champs facultatifs (nom,
  image, type). Plus de panneau à déplier.
- « Vérifier un set » quitte le bas du panneau vrac et devient un lien de la
  barre latérale, juste après « Inventaire ». Son champ et son bouton restent
  sur la même ligne, même sur petit écran.
- Un set déplié affiche un **carrousel des photos officielles LEGO** (vignettes de
  270 px de haut, popin d'agrandissement unique). Les images sont téléchargées une
  fois dans `data/set-images/` puis servies localement. Les flèches ← → ne
  s'affichent que si les photos dépassent du cadre ; sinon les vignettes restent
  simplement cliquables pour les agrandir. Le zoom au survol de la photo du set
  passe de 4× à 1,8× (1,6× sur mobile).
- L'ancienne table du carrousel (avec sa colonne `url NOT NULL`) est reconstruite
  au démarrage : sans cette migration, ouvrir un set finissait en erreur 500.
- Sur petit écran, la barre horizontale est remplacée par un **bouton burger** en
  haut à droite : les liens et « Paramètres » / « Déconnexion » s'ouvrent en
  dessous et se referment au clic sur un lien.
- Le bouton de retrait d'un exemplaire reste **collé au bouton `+`** sur la même
  ligne, même sur petit écran.

## 1.0.3

### Ajouté

- HTML, CSS et JavaScript sont servis comprimés (gzip) : le premier affichage
  d'une page demande beaucoup moins d'octets.
- Pages jamais gardées en cache (`no-store`) et fichiers statiques versionnés
  gardés un an (`immutable`) : plus de mélange entre une vieille page et un CSS
  devenu étranger, et plus de rechargement du CSS à chaque navigation.
- Polices Google chargées sans bloquer l'affichage, y compris sur la page de
  connexion ; la page se structure avec le CSS critique pendant qu'elles
  arrivent.
- SQLite passe en mode WAL avec un délai d'attente des verrous, et gagne deux
  index (`sets.set_num`, `set_instructions.set_num`) : les pages restent
  rapides même pendant un téléchargement de notice.
- **Les pages de l'atelier se mettent à jour sans rechargement** : un filtre, une
  couleur, un compteur, un ajout de vrac ou un bouton d'actualisation remplacent
  la zone de résultats, les compteurs de la barre latérale suivent et les panneaux
  déjà ouverts le restent. Les chips d'origine et le lien « Effacer » travaillent
  de la même façon. La déconnexion et l'écran de connexion gardent une navigation
  normale.
- Dans « Mes sets », chaque carte affiche une pastille visible sans la déplier :
  `▤ 3 notices` quand des notices sont enregistrées pour la référence,
  `▤ Pas de notice` quand il n'y en a aucune. Les notices étant partagées entre
  les exemplaires d'un même set, la pastille est la même sur tous.
- **Les prix des pièces s'affichent dans l'inventaire**, quand l'option est
  activée sur la page « Paramètres » ou dans le fichier `.env` : chaque carte porte
  « prix · 0,14 € l'unité · 1,68 € » pour la pièce et pour sa quantité, et une tuile
  **« valeur estimée »** réunit le total de l'inventaire à côté des autres compteurs.
  Une ligne précise d'où viennent les prix et depuis quand.
- Les prix viennent de **BrickOwl** (l'API Rebrickable n'en fournit aucun) et
  sont **relevés une fois par jour**, en arrière-plan, au premier affichage de
  l'inventaire : la page reste immédiate, les prix affichés sont ceux de la
  dernière relève, et une coupure réseau ne casse rien. Les prix BrickOwl étant
  en livres, ils sont convertis en euros avec le taux relevé chaque jour.
- Un bouton **« Rafraîchir les prix »** est placé dans le bloc Prix de la page
  « Paramètres » : il relance la relève de toutes les références connues sur-le-champ,
  sans attendre le lendemain, et la page confirme ce qui s'est passé (« toutes tes
  pièces sont relevées une à une, en arrière-plan », ou bien « une relève est déjà en
  cours »). Les prix mis à jour apparaissent dès la page suivante. Pendant une relève,
  la tuile **« valeur estimée »** de l'inventaire annonce « relève en cours » et se met
  à jour quand tu reviens sur la page ; la page n'est jamais redemandée toute seule.
- **Les relevés de prix sont journalisés** : le journal affiche l'heure de départ,
  chaque appel envoyé à BrickOwl (référence concernée, jamais la clé API), la
  progression tous les 25 appels, puis le bilan (« 45 prix relevés, 10 références
  sans prix »). On voit enfin quand l'application interroge BrickOwl et ce
  qu'elle rapporte.
- **« Accueil » est la page d'entrée de l'application** : six cartes en deux colonnes,
  dans le style du thème, résument toute la collection — sets possédés, pièces à
  réunir, inventaire, pièces à acheter, notices disponibles et valeur estimée — et
  chaque carte mène directement à son écran.
- **Une page « Paramètres »** en bas du menu : elle enregistre la clé Rebrickable,
  la clé BrickOwl et la case « Afficher les prix » dans la base, sans toucher au
  fichier `.env`. Une clé enregistrée est remplacée par le message « Clé enregistrée
  dans l'application » et ne paraît jamais à l'écran ni dans le journal. Une pastille
  courte indique d'où vient la clé utilisée aujourd'hui : « Enregistrée dans l'app »,
  « Clé du fichier .env » ou « Aucune clé ».
- **Le taux livres → euros se relève tout seul**, une fois par jour, chez un
  service public de change, en arrière-plan : les prix sont convertis avec le taux
  du jour sans que tu aies à l'écrire. Le bouton « Mettre à jour maintenant » de la
  page « Paramètres » force un relevé et annonce le taux obtenu (« Taux mis à jour :
  1,240 € pour 1 £ ») ; si le service est injoignable, le taux connu reste utilisé et
  le message le dit.
- **Une sauvegarde de la base avant toute mise à jour** : `docker compose run --rm backup`
  (ou `python -m brickbuddy.backup` hors Docker) copie la base dans `data/bdd.bak`, à côté
  du fichier utilisé par l'application. La copie est faite par SQLite : elle est complète
  même si l'application écrit au même moment, et elle tient dans un seul fichier. Pour
  revenir en arrière, remplace `data/legolist.db` par cette copie puis redémarre.

### Modifié

- Dans « Mes sets », « Suivre » s'appelle maintenant **« Rechercher »** ; le lien
  Rebrickable devient la **seule icône `↗`** et le bouton d'actualisation la
  **flèche circulaire `↻`**, chacun gardant son libellé au survol.
- La page « Construire » tient dans **un seul panneau « Notices du set »** : le
  bloc « Recherche des notices LEGO » a disparu. Le compte rendu (« 2 notices
  enregistrées · 3 à télécharger ») et, s'il y a lieu, le bouton d'action
  tiennent sur la ligne du titre.
- Les notices trouvées chez LEGO et pas encore enregistrées **entrent dans le
  carrousel**, à la suite des notices enregistrées, avec leur bordure pointillée
  et un bouton « Télécharger » ; la tuile se clique aussi pour lancer le
  téléchargement.
- Les notices enregistrées sont affichées en tuiles, au format des résultats de
  recherche : badge « Livre n » en haut, couverture LEGO, intitulé, nom du
  fichier, puis **« Ouvrir » au-dessus de « Retirer »** : les boutons sont empilés,
  de même largeur, et ne sortent jamais de la carte.
- Les notices enregistrées forment un carrousel : les flèches `←` et `→` sont
  placées hors des tuiles, une avant la première et une après la dernière ;
  elles changent la notice lue, en faisant le tour de la liste, et ne
  **parcourent que les notices enregistrées**. La tuile elle-même se clique
  (image, titre, fond de la carte) pour choisir le livre ; « Ouvrir » et
  « Retirer » gardent leur rôle. Sans JavaScript, ce sont de simples liens ;
  avec un seul fichier, aucune flèche n'apparaît. Le livre lu est **toujours
  entier dans le carrousel**, placé une largeur et demie après le bord gauche :
  les livres d'avant restent visibles, et le premier est collé à gauche.
- Le lecteur de notice est un bloc de la page, **à la même largeur que les
  autres panneaux** : il ne déborde plus de la zone de contenu et ne crée aucun
  défilement horizontal. Son bandeau comme son fond reprennent la couleur
  sombre du thème. **Tant qu'aucune notice n'est enregistrée, il reste masqué** :
  la page ne montre qu'un cadre vide.
- Le bandeau « Chargement de la notice… » s'efface dès que le navigateur a
  affiché le PDF : il ne reste plus bloqué avec sa petite roue.
- Les notices enregistrées s'affichent **instantanément** : chaque fichier est
  servi sous une adresse immuable que le navigateur conserve, et les livres
  voisins sont préchargés pendant que la page est au repos (sauf fichier de
  plus de 25 Mo, jamais téléchargé en arrière-plan). Changer de notice ne
  demande plus d'attente.
- Une couverture LEGO qui ne se charge pas est remplacée par le visuel vide,
  sans icône d'image cassée.
- L'astuce « Si la notice ne s'affiche pas, utilise Ouvrir » est placée
  au-dessus du lecteur.
- La recherche LEGO se lance automatiquement à l'ouverture de la page, même
  quand des notices sont déjà enregistrées : le bouton « Rechercher les notices
  LEGO » et son texte d'introduction ont été supprimés. Le panneau garde un
  bouton « Rechercher les notices » tant qu'il n'y a rien à télécharger, et
  « Réessayer » après un échec.
- **Télécharger une notice ne recharge plus la page** : la proposition se
  transforme en carte de notice enregistrée, le lecteur affiche le PDF
  immédiatement, et le compte rendu se met à jour. Le bouton « Tout
  télécharger » enchaîne les téléchargements un par un, sans rechargement.
- Le bouton « Tout télécharger » n'apparaît qu'à partir de 2 notices à
  enregistrer ; avec une seule notice, seul le bouton de sa tuile reste proposé.
  Il apparaît et disparaît tout seul quand la liste change, sans rechargement.
- **Le numéro de chaque livre ne change plus jamais** : la tuile téléchargée, la
  carte enregistrée et la liste LEGO portent le même « Livre n », dans l'ordre où
  LEGO les présente. Les PDF ajoutés à la main sont numérotés à part,
  « Ajout 1 », « Ajout 2 », et n'empruntent pas les numéros des livres LEGO.
- L'ajout manuel d'une notice est une **zone de dépôt** : on clique dedans pour
  choisir un PDF, on peut aussi le glisser dessus ; le nom et la taille du
  fichier s'affichent, et le bouton « Ajouter » ne s'active qu'avec un PDF.
  L'ajout se fait sans recharger la page : les livres trouvés chez LEGO restent
  affichés et le lecteur bascule sur le fichier ajouté.
- La fenêtre de confirmation est **sobre et commune à toute l'application** :
  l'icône d'avertissement est alignée sur les boutons, et le titre, le message
  et le libellé du bouton s'adaptent à ce qui est demandé (« Retirer la notice »,
  « Retirer le set », « Supprimer ces pièces »).
- Le bouton **« Exporter la liste »** n'apparaît plus que dans **« Pièces
  manquantes »** : c'est là qu'on prépare une commande. Le panneau d'export de
  « Pièces à réunir » a été retiré.
- **Le CSS est refait de fond en comble** : les couleurs et les réglages généraux
  vivent dans un seul fichier de variables, puis quinze feuilles rangées par rôle
  (critique, socle, layout, composants, écran de connexion, accueil, pièces, sets,
  inventaire, pièces manquantes, vérification, notices, paramètres, responsive).
  Plus aucun CSS dans les fichiers de page : tout est dans les feuilles. Le
  JavaScript est découpé en quatre petits fichiers chargés l'un après l'autre, et le
  code de l'application est réparti en modules d'environ cinq cents lignes chacun :
  un fichier ne dépasse plus mille lignes.
- Les chips d'origine de l'inventaire (« Tout », « En vrac », …) reprennent les
  couleurs du thème : même bordure, même fond, même texte que les autres blocs.
- **Les noms de couleur restent en anglais, partout** : « Red » ne devient plus
  « Rouge » sur les cartes, les menus « Couleur » ni les pastilles. Le nom officiel
  de Rebrickable est le seul affiché ; une saisie en français (« rouge ») est
  toujours reconnue par le filtre et la recherche, mais jamais affichée.
- **Le menu de côté est épuré** : la note et le bloc profil du bas ont été retirés,
  « Déconnexion » descend tout en bas du menu et « Paramètres » vient juste au-dessus.
- **La barre du haut ne porte plus que le nom de l'écran** (« PIÈCES À RÉUNIR »,
  …), en orange avec son étoile `✦` ; « MON ATELIER » et la ligne d'introduction
  au-dessus du titre ont été supprimés sur chaque page.
- Les fichiers de tests sont regroupés dans le dossier `tests/`, avec un fichier de
  préparation commun.
- **Les flèches des panneaux repliables** (sets, couleurs, figurines) sont une simple
  flèche centrée, sans rond ; elles se colorent au survol et basculent quand le
  panneau est ouvert.
- **Le bouton « Déconnexion » occupe toute la largeur du menu de côté**, plus haut et
  centré ; il reste lisible sur petit écran.
- **Le panneau « Ajouter du vrac » de l'inventaire** est un vrai panneau déroulant,
  pleine largeur, avec des champs dont le fond se voit : il reste ouvert après un
  ajout, le message de succès paraît en haut de la page et les compteurs se mettent à
  jour sans recharger la page.

### Corrigé

- Les prix ne restaient plus coincés : une référence que BrickOwl ne connaît pas
  est maintenant marquée « sans prix » pour un mois au lieu d'être ignorée. Elle
  ne revient plus en tête de file, et les autres références de l'inventaire
  obtiennent leur prix au lieu d'attendre derrière elle. La relève n'a plus de
  plafond : elle traite toutes les références connues.
- Les pages ne restent plus bloquées en texte brut, sans feuille de style, avec
  des images géantes. Une adresse de CSS ou de JavaScript introuvable est
  désormais servie sans cache : le navigateur ne la répète plus pendant un an
  et recharge la feuille de style dès la page suivante.
- Le `?v=` des fichiers statiques est calculé sur leur contenu : il change tout
  seul quand le CSS ou le JavaScript change, la page de connexion et les pages
  de l'atelier utilisent la même version, et un numéro oublié ne peut plus
  pointer sur un fichier disparu.
- Le squelette de la page (barre latérale, en-tête, zone de contenu, images
  cadrées) est dans la feuille critique, chargée en premier : une page est
  structurée dès le premier tracé, même si les autres feuilles arrivent en retard.
- La page des notices ne provoque plus d'erreur à l'affichage à cause d'un
  argument `selected_index` jamais défini.
- **Retirer une notice ne recharge plus la page** : la carte disparaît, le livre
  retrouve sa place dans la liste des livres trouvés chez LEGO, avec son numéro,
  et les autres résultats restent affichés. Le lecteur passe sur la notice
  suivante, ou se masque s'il ne reste rien à lire.
- Le bouton « Télécharger » ne déborde plus de sa tuile, ni sur petit écran, ni
  quand le nom du fichier est long.
- L'ascenseur du carrousel des notices ne touche plus les tuiles : un espace est
  ménagé entre les cartes et la barre de défilement, y compris sur petit écran.
- Le bilan du bouton « Tout télécharger » ne provoquait plus aucune action : sa
  phrase était mal écrite, le message « 3 notices enregistrées » s'affiche de
  nouveau.
- Le compte rendu n'affiche plus « 0 notice enregistrée » quand il n'y en a
  aucune : il ne garde que le nombre de livres à télécharger.
- **Une couleur ne se disperse plus en plusieurs cartes** : une couleur venue de
  Rebrickable (« Red ») et la même couleur saisie à la main (« rouge ») forment une
  seule carte, sur tous les écrans. Le menu « Couleur » ne propose plus deux lignes
  pour la même couleur, les cartes portent le nom officiel anglais de la couleur, et
  le filtre comme la recherche acceptent n'importe quelle graphie : taper « rouge »
  trouve les pièces enregistrées sous « Red ». Les nuances proches restent distinctes
  (« Blue » et « Dark Blue » restent deux cartes).
- **Les pastilles de couleur suivent enfin leur couleur** : une nuance peu courante
  (« Dark Bluish Gray », « Tan »…) affichait une pastille grise. Elles prennent
  maintenant la teinte officielle de la couleur, comme l'entête de la carte ; une
  figurine garde sa pastille dorée et une pièce « sans couleur » reste grise.
- **Un set que plus aucun écran ne montre est vraiment retiré** : « Retirer cet
  exemplaire vendu » dans « Mes sets », le `×` d'un set que tu ne possèdes plus dans
  « Pièces à réunir », et « Retirer de Mes sets » suppriment le set et ses pièces au
  lieu de laisser une ligne invisible en mémoire. Les pièces d'un set retiré ne
  comptent plus dans l'inventaire, et la notice reste disponible pour les autres
  exemplaires de la même référence. Les sets déjà stockés sans écran (reliquats
  d'anciennes ventes) sont nettoyés à la suppression. Le `×` d'un set ni possédé ni
  en recherche demande une confirmation, comme les autres actions qui détruisent
  des données.
- **La popin de confirmation fonctionne de nouveau** : « Retirer le set » et
  « Annuler » ne se fermaient plus et affichaient « La page n'a pas pu être mise à
  jour ». La confirmation ferme la popin, l'action est envoyée comme les autres,
  la carte disparaît sur-le-champ sans rechargement de la page.
- **Plus aucune couleur parasite au chargement** : la page ne se colorait pas d'un
  orange puis d'un vert avant l'arrivée des feuilles de style. Le chargement des
  feuilles est direct, et le squelette comme les couleurs sont garantis dès le
  premier tracé.
- **Les images des figurines ne débordent plus** de leur carte, ni dans « Pièces à
  réunir » ni dans le panneau des composants d'une figurine.
- **« Prendre dans le vrac » ne comptait plus deux fois** : la pièce était retirée du
  vrac une fois, puis une seconde fois par le renvoi du formulaire ; la quantité
  baissait deux fois.
- **Ajouter du vrac ne rechargait plus la page** et refermait le panneau ; un champ de
  couleur restait vide et le nom de la pièce se perdait. Le panneau reste ouvert, le
  message de succès paraît et les compteurs suivent.

## 1.0.2

### Modifié

- Dans « Mes sets », les pièces sont regroupées par couleur dans des sections
  repliables, avec une grille de sept pièces par ligne sur grand écran, des
  images de 100 pixels et un compteur « manquantes / total ».
- Les noms et les références longues sont tronqués avec leur texte complet
  accessible au survol. Les en-têtes de couleur de « Mes sets » et de
  l'inventaire reprennent les dégradés de l'application.
- Les commandes de suivi sont alignées à droite dans « Mes sets » ; le bouton
  de suppression du vrac a été retiré au profit des boutons `−` et `+`.
- La démonstration GitHub Pages intègre l'inventaire du set 75193-1 et les
  composants de Chewbacca, avec la grille par couleur et les commandes de
  suivi et de vrac. Les images du set et des pièces sont fournies localement
  depuis Rebrickable ; les états de suivi et le vrac sont fictifs et non persistés.

### Corrigé

- Les modifications des pièces de figurines mettent à jour les compteurs sans
  recharger toute la page ni les images.

## 1.0.1

### Ajouté

- Suivi des composants de figurines, avec quantités distinctes pour chaque set
  et prise en compte de plusieurs exemplaires d'une même figurine.
- Vérification d'un set à partir du vrac, aperçu des quantités et transfert
  des pièces disponibles.
- Site GitHub Pages de présentation et de documentation, avec démo interactive
  autonome : navigation entre les vues, recherche et suivi d'un set et d'une
  figurine fictifs, sans sauvegarde ni serveur.
- Guide de contribution et licence MIT.

### Modifié

- Synchronisation entre l'état d'une figurine et les quantités de ses
  composants ; les états sont conservés à l'actualisation de l'inventaire.
- Images et commandes des pièces de figurines agrandies et harmonisées avec les
  autres pièces, noms tronqués et couleurs affichées sur les images.
- Boutons des sets alignés dans « Mes sets » et prise depuis le vrac accessible
  par pièce dans « Pièces à réunir ».
- Suppression de l'ajout manuel sur les cartes « Sets à réunir » ; il reste
  disponible dans « Mes sets ».

## Première version publique

### Fonctionnalités

- Suivi séparé des sets possédés et des sets dont les pièces sont à réunir.
- Gestion de plusieurs exemplaires, avec état des pièces indépendant pour chaque copie.
- Inventaire des pièces trouvées, quantités manquantes et regroupement par couleur.
- Recherche, filtres, images en cache et métadonnées Rebrickable optionnelles.
- Export des listes au format XML BrickLink et CSV BrickOwl.
- Connexion par mot de passe partagé, protection CSRF et limitation des tentatives.
- Stockage SQLite persistant, utilisable en local ou avec Docker Compose.

### Publication et qualité

- Présentation et documentation de démarrage réorganisées.
- Tests automatisés sur GitHub Actions.
- Workflow de publication multi-architecture vers Docker Hub sur les tags de version.
- Validation Docker sans publication sur les pull requests et publication sur les releases.
- Logo Brick Buddy dans le README et captures détaillées des pièces réelles du set 75457-1.
- Exclusion des secrets, bases locales et caches du dépôt Git.
