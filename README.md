<div align="center">

<h1><img src="docs/brickbuddy-logo.svg" alt="Brick Buddy" width="252" height="60"></h1>

### Moins de pièces perdues. Plus de sets terminés.

**Ta collection LEGO, ton vrac et tes prochaines constructions, dans un seul atelier.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/SQLite-donn%C3%A9es%20locales-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-22A06B)](LICENSE)

Application web en français · Auto-hébergée · Données en SQLite · API facultatives

**[🎮 Démo en ligne](https://gazz-yniere.github.io/BrickBuddy/demo/)** &nbsp; · &nbsp;
**[🚀 Installer](#-démarrage-rapide)** &nbsp; · &nbsp;
**[✨ Nouveautés](CHANGELOG.md)**

<a href="docs/screenshots/mes-sets.png"><img src="docs/screenshots/mes-sets.png" alt="Mes sets : tuiles des sets réels 76428-1 et 75193-1, badges, jauges et commandes" width="100%"></a>

</div>

## Ce que fait l'atelier

- **Accueil** — donuts de complétion, de répartition et de thèmes, tuile Avancement et valeur estimée quand les prix sont actifs.
- **Mes sets** — une tuile par exemplaire (visuel, pastilles notices et sachets, jauge) ; la fiche réunit les vues **Pièces / Sachets / Notices** : sachets Bricks Per Bag et notices officielles LEGO récupérés puis gardés en base.
- **Pièces à réunir et manquantes** — besoins regroupés par référence et par couleur, tri Couleur / Type, export **XML BrickLink** ou **CSV BrickOwl**.
- **Vérifier un set** — compare l'inventaire du set à ton vrac et à tes sets, suggère les sets à démonter, bilan d'achat avec les prix enregistrés.
- **Inventaire et prix** — vrac et pièces de sets groupés par couleur, prix BrickOwl en euros, taux de change relevé chaque jour.
- **Machine de tri** — API JSON `/api/v1/…` pour le projet séparé [BrickBuddy-Trieur](https://github.com/gazz-yniere/BrickBuddy-Trieur) ; sans jeton configuré, l'API reste éteinte.

> Sans clé Rebrickable, l'inventaire des sets vient de BrickLink. Tu gardes la main : mot de passe partagé, données dans ta base locale, requêtes externes coupables par `EXTERNAL_REQUESTS_ENABLED`.

## 🚀 Démarrage rapide

### Docker

```bash
cp .env.example .env   # renseigne SECRET_KEY et APP_PASSWORD
docker compose up -d --build brickbuddy
```

Ouvre **[http://localhost:8000](http://localhost:8000)** et connecte-toi avec le mot de passe choisi ; le dossier `data/` reste sur ta machine.

### Python

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

La base SQLite est créée dans `data/legolist.db`. Chaque variable du [.env.example](.env.example) est commentée : clés API facultatives, prix, taux de repli, port, coupe-circuit hors ligne.

## 💾 Données et sauvegardes

`data/` garde la base, les images mises en cache, les notices PDF et les photos de la machine de tri. Avant une mise à jour Docker : `docker compose run --rm backup` ; hors Docker : `python -m brickbuddy.backup`. Le point de contrôle **`/health`** vérifie que l'application et sa base répondent.

## 🧪 Tests

```bash
python -m pytest -q
```

Les dépendances doivent être installées ; les tests bloquent les requêtes externes. Contributions : [guide](CONTRIBUTING.md) · évolutions : [changelog](CHANGELOG.md) · versions publiées : [releases GitHub](https://github.com/gazz-yniere/BrickBuddy/releases).

## 📄 Licence

Code sous **[licence MIT](LICENSE)** ; projet de collection **non officiel**, sans affiliation ni approbation de LEGO® ou du groupe LEGO.

<div align="center">

**Une brique retrouvée, un set qui avance. 🧡**

</div>