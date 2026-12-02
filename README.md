<div align="center">

<h1><img src="docs/brickbuddy-logo.svg" alt="Brick Buddy" width="252" height="60"></h1>

### Moins de pièces perdues. Plus de sets terminés. 🧱

**Ta collection LEGO, ton vrac et tes prochaines constructions, dans un seul atelier.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/SQLite-donn%C3%A9es%20locales-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-22A06B)](LICENSE)

Application web en français · Auto-hébergée · Données en SQLite · API facultatives

**[🎮 Explorer la démo](https://gazz-yniere.github.io/BrickBuddy/)** &nbsp; · &nbsp;
**[🚀 Installer](#-démarrage-rapide)** &nbsp; · &nbsp;
**[✨ Découvrir les nouveautés](CHANGELOG.md)**

<br>

<a href="docs/screenshots/mes-sets.png"><img src="docs/screenshots/mes-sets.png" alt="Mes sets : la fiche d'un set et ses pièces regroupées par couleur" width="100%"></a>

<sub>Un aperçu de l'atelier avec des données de démonstration ; les quantités sont simulées.</sub>

</div>

---

## 🧱 Chaque brique retrouve sa place

Brick Buddy t'aide à répondre à trois questions : **qu'est-ce que je possède ? Qu'est-ce qu'il me manque ? Que puis-je construire avec ce que j'ai déjà ?**

### 📊 Une collection qui se lit d'un coup d'œil

L'accueil réunit les donuts de complétion, de répartition des pièces et des thèmes, une tuile **Avancement** et les indicateurs de ta collection. Les barres harmonisées facilitent les comparaisons ; le graphique en aires suit la valeur estimée lorsque les prix sont activés.

### 🗂️ Des sets suivis exemplaire par exemplaire

Dans **Mes sets**, chaque copie garde sa progression et son état complet ou incomplet. Les actions principales restent visibles ; le menu `⋯` rassemble les autres, dont **« Retirer de Mes sets, garder la recherche »**. Posséder un set et rechercher ses pièces restent deux suivis indépendants.

Déplie une fiche pour consulter ses pièces, ses photos et ses figurines. Les composants des figurines se règlent directement avec `✓`, `−` et `+`.

### 🎯 Plusieurs constructions, une seule recherche

**Pièces à réunir** regroupe les besoins par référence et par couleur. Chaque set possède son repère coloré : clique sur un set pour l'inclure ou l'exclure du filtre, et combine plusieurs sets. Les tuiles compactes et les quantités par origine aident à parcourir rapidement les pièces à retrouver.

Les boutons `−`, `+` et `✓` ajustent le suivi. Quand tu es prêt à commander, **Pièces manquantes** exporte ta liste en **XML BrickLink** ou en **CSV BrickOwl**.

### 🔎 Avant de construire, vérifie ce que tu as déjà

**Vérifier un set** compare son inventaire à tes pièces disponibles, sans modifier tes quantités :

- **Un filtre dans le résumé**, « Vrac, sets, acheter » ou « Vrac et acheter », bascule instantanément entre les deux analyses, sans nouvelle requête. En mode « Vrac et acheter », les sets à démonter et les pièces qu'ils fournissent sont écartés.
- **Un anneau de progression** et une répartition indiquent la part déjà disponible.
- **Des sets à démonter suggérés** montrent où récupérer les pièces utiles.
- **Trois groupes — Dans tes sets, En vrac, À acheter —** détaillent l'origine et les quantités de chaque référence.
- **Un bilan d'achat** utilise les prix déjà enregistrés, lorsqu'ils sont disponibles ; les références sans prix restent identifiées.
- **« Relever les prix de ce set »** demande les prix manquants du set vérifié, même si tu ne le possèdes pas encore. Les prix viennent de BrickOwl ; BrickLink ne sert qu'au lien d'achat et à l'export.
- **En mode hors ligne**, l'analyse utilise l'inventaire enregistré en base. Si la référence n'est pas disponible, elle propose des références locales lorsqu'il en existe.

### 📚 Le vrac, les notices et les prix, au même endroit

| Dans l'atelier | Ce que tu peux faire |
|---|---|
| **Inventaire** | Consulter les pièces disponibles dans les sets et le vrac, ajouter du vrac et transférer les quantités utiles vers les sets en recherche. |
| **Construire** | Rechercher les notices officielles LEGO, télécharger les PDF ou ajouter les tiens, puis lire les fichiers locaux dans l'application. |
| **Prix facultatifs** | Afficher les estimations BrickOwl en euros, la valeur de l'inventaire et les prix des composants des figurines. |
| **Paramètres** | Enregistrer les clés API, activer les prix, consulter la progression d'une relève et actualiser les prix ou le taux de change. |

> **Tu gardes la main.** Pas de compte cloud requis : un mot de passe partagé protège l'atelier, et les données restent dans ta base locale. Sans clé Rebrickable, tu peux créer tes sets et saisir leurs pièces manuellement.

## 📸 L'atelier en images

Captures disponibles dans le dépôt, réalisées avec une collection de démonstration.

<table>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/pieces-a-reunir.png"><img src="docs/screenshots/pieces-a-reunir.png" alt="Pièces à réunir regroupées par couleur et par référence" width="100%"></a>
<p align="center"><strong>🎯 Pièces à réunir</strong><br><sub>Du besoin global au détail de chaque brique.</sub></p>
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/inventaire.png"><img src="docs/screenshots/inventaire.png" alt="Inventaire des pièces disponibles" width="100%"></a>
<p align="center"><strong>📦 Inventaire</strong><br><sub>Ce qui est déjà chez toi.</sub></p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/mes-sets.png"><img src="docs/screenshots/mes-sets.png" alt="Fiche détaillée d'un set avec les images de ses pièces" width="100%"></a>
<p align="center"><strong>🗂️ Mes sets</strong><br><sub>Chaque exemplaire, chaque pièce, chaque progrès.</sub></p>
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/pieces-manquantes.png"><img src="docs/screenshots/pieces-manquantes.png" alt="Liste des pièces manquantes à retrouver ou à acheter" width="100%"></a>
<p align="center"><strong>🛒 Pièces manquantes</strong><br><sub>Une liste claire pour compléter tes constructions.</sub></p>
</td>
</tr>
</table>

La **[démo GitHub Pages](https://gazz-yniere.github.io/BrickBuddy/)** permet d'essayer l'interface sans installation. Elle est générée depuis les gabarits de l'application avec des données fictives ; elle ne se connecte ni à ta base ni aux API. Les quantités modifiées restent dans le navigateur jusqu'à « Réinitialiser la démo ↺ ».

## 🚀 Démarrage rapide

Depuis une copie du dépôt, commence par la configuration commune, puis choisis **Docker** ou **Python**.

### Configuration commune

Copie le modèle de configuration :

```bash
cp .env.example .env
```

Sous PowerShell, utilise `Copy-Item .env.example .env`.

Dans `.env`, renseigne **`SECRET_KEY`** avec une valeur aléatoire d'au moins **32 caractères**, et **`APP_PASSWORD`** avec un mot de passe personnel d'au moins **12 caractères**. Pour générer la clé avec Python :

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Ne publie jamais ce fichier. Les clés API sont facultatives pour commencer.

### 🐳 Avec Docker Compose

Prérequis : Docker et son extension Compose. Construis l'image depuis le dépôt et démarre uniquement l'application :

```bash
docker compose up -d --build brickbuddy
```

Ouvre **[http://localhost:8000](http://localhost:8000)** et connecte-toi avec le mot de passe choisi. Le dossier `data/` est conservé sur la machine hôte grâce au volume Docker.

Pour utiliser une image déjà publiée plutôt que construire localement, renseigne `DOCKERHUB_USERNAME`, `DOCKERHUB_REPOSITORY` et `IMAGE_TAG` pour cette image, puis lance :

```bash
docker compose pull brickbuddy
docker compose up -d --no-build brickbuddy
```

### 🐍 Avec Python en local

Prérequis : **Python 3.12**, utilisé par le projet et ses tests.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Sous PowerShell, remplace l'activation par `.\.venv\Scripts\Activate.ps1` ; `py -3.12` peut remplacer `python` pour créer l'environnement.

L'application est disponible sur **[http://localhost:8000](http://localhost:8000)**. La base SQLite est créée automatiquement dans `data/legolist.db`.

## ⚙️ Configuration

Toutes les variables du modèle [`.env.example`](.env.example) :

| Variable | Valeur par défaut / attente | Rôle |
|---|---|---|
| `SECRET_KEY` | À générer, au moins 32 caractères | Signature des sessions. |
| `APP_PASSWORD` | À choisir, au moins 12 caractères | Mot de passe partagé de l'atelier. |
| `PORT` | `8000` | Port du serveur local et port publié par Compose. |
| `SESSION_COOKIE_SECURE` | `false` | Mettre à `true` derrière HTTPS pour protéger le cookie de session. |
| `EXTERNAL_REQUESTS_ENABLED` | `true` | Mettre à `false` pour bloquer les requêtes sortantes de l'application en développement hors ligne. |
| `REBRICKABLE_API_KEY` | Vide, facultative | Import des sets, des pièces et des composants de figurines. |
| `BRICKOWL_API_KEY` | Vide, facultative | Accès aux prix BrickOwl. |
| `SHOW_PRICES` | `false` | Affichage des prix et des estimations. |
| `PRICE_GBP_EUR_RATE` | `1.18` | Taux de repli livres → euros tant qu'aucun taux n'a été relevé. |
| `DATABASE_PATH` | `data/legolist.db` en local | Chemin SQLite ; Compose le fixe à `/data/legolist.db`, monté depuis `./data`. |
| `DOCKERHUB_USERNAME` | À renseigner pour une image publiée | Espace de publication de l'image Docker ; le build local ne nécessite pas de connexion à Docker Hub. |
| `DOCKERHUB_REPOSITORY` | `brickbuddy` | Nom du dépôt de l'image Docker. |
| `IMAGE_TAG` | `latest` | Étiquette de l'image Docker. |

Les clés API et l'option d'affichage des prix peuvent aussi être enregistrées dans **Paramètres** : les valeurs enregistrées en base passent devant celles du `.env`. Le coupe-circuit `EXTERNAL_REQUESTS_ENABLED` reste, lui, une variable d'environnement et ne se règle pas en base.

### 📴 Développer sans appels externes

Ajoute ou modifie cette ligne dans `.env`, puis redémarre l'application :

```dotenv
EXTERNAL_REQUESTS_ENABLED=false
```

Les appels externes sont alors désactivés : Rebrickable, BrickOwl, taux de change, récupération d'images et recherche ou téléchargement de notices. Les données déjà enregistrées restent consultables ; **Vérifier un set** s'appuie sur les inventaires locaux. Les imports et les ressources absentes du cache nécessitent de réactiver les requêtes.

Les **polices sont livrées localement**, sans Google Fonts, et la bibliothèque de graphiques est incluse dans l'application. Ce réglage concerne l'application, pas les téléchargements de dépendances ni les liens externes que tu ouvres toi-même.

### 🌐 Services utilisés lorsque les requêtes sont activées

| Service | Usage | Clé requise |
|---|---|---|
| [Rebrickable](https://rebrickable.com/api/) | Inventaires, thèmes, figurines et images | Oui |
| [BrickOwl](https://www.brickowl.com/seller/api) | Prix et correspondances de références | Oui |
| [open.er-api.com](https://open.er-api.com/) | Taux de change livres → euros | Non |
| LEGO | Notices, couvertures et photos officielles | Non |

Les prix sont **indicatifs**, pas des offres garanties. Ils sont relevés en arrière-plan, avec une actualisation quotidienne ; « Rafraîchir les prix » traite les références absentes ou périmées. Les estimations déjà enregistrées restent disponibles hors ligne.

## 💾 Tes données, tes sauvegardes

| Emplacement par défaut | Contenu |
|---|---|
| `data/legolist.db` | Sets, pièces, vrac, figurines, réglages, clés API et prix. |
| `data/images/` et `data/set-images/` | Images mises en cache et photos des sets. |
| `data/instructions/` | Notices PDF enregistrées, partagées entre exemplaires d'une même référence. |
| `data/bdd.bak` | Sauvegarde SQLite créée à la demande avant une mise à jour. |

Les caches, les notices et la sauvegarde se placent à côté de la base si son chemin est personnalisé. Les PDF locaux sont limités à **200 Mo par fichier**.

Avant une mise à jour Docker :

```bash
docker compose run --rm backup
docker compose up -d --build brickbuddy
```

Pour une image publiée, remplace la seconde commande par `docker compose pull brickbuddy`, puis `docker compose up -d --no-build brickbuddy`.

Hors Docker, crée la copie de la base avec `python -m brickbuddy.backup`. Pour conserver aussi les images et les notices, sauvegarde le dossier `data/` complet ; il peut contenir des clés API et doit rester privé. Pour restaurer `bdd.bak`, arrête l'application et remplace la base par cette copie avant de redémarrer.

`docker compose down` arrête les conteneurs sans supprimer le dossier local `data/`. Le point de contrôle **`/health`** permet de vérifier que l'application et sa base répondent.

> 🔐 L'atelier utilise un mot de passe partagé, une protection CSRF et une limitation des tentatives de connexion ; il ne propose pas de comptes ou de collections séparés. Pour l'exposer sur Internet, utilise HTTPS et `SESSION_COOKIE_SECURE=true`.

## 🧪 Tests et contributions

Dans l'environnement Python activé :

```bash
python -m pip install pytest
python -m pytest -q
```

Les dépendances de l'application doivent avoir été installées auparavant. Les tests désactivent les requêtes externes et bloquent les connexions réseau hors boucle locale.

Une idée, un correctif ou une amélioration ? Consulte le **[guide de contribution](CONTRIBUTING.md)**. Le code Python est dans [`brickbuddy/`](brickbuddy/), les pages dans [`templates/`](templates/), les ressources dans [`static/`](static/) et le site de démonstration dans [`docs/`](docs/).

Retrouve les évolutions dans le **[changelog](CHANGELOG.md)** et, pour les versions publiées, dans les **[notes de version GitHub](https://github.com/gazz-yniere/BrickBuddy/releases)**.

## 📄 Licence et crédits

Le code du projet est distribué sous **[licence MIT](LICENSE)**. Les données, images, polices, bibliothèques et marques de tiers restent soumises à leurs licences et aux droits de leurs détenteurs.

Brick Buddy est un projet de collection **non officiel**, sans affiliation ni approbation de LEGO® ou du groupe LEGO.

<div align="center">

**Une brique retrouvée, un set qui avance. 🧡**

</div>
