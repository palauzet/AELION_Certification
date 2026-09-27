# AELION — Résiliation client SaaS (churn)

Certification « Concevoir et implémenter une solution d'intelligence artificielle », cas d'usage 01 : estimer la probabilité de résiliation (`churn`, classification binaire) d'un compte SaaS B2B, avec une cible secondaire de régression (`valeur_vie_client_eur`, CLV).

Énoncé complet : voir [`PROJECT.md`](PROJECT.md).

> **Règle de l'énoncé** : `valeur_vie_client_eur` est une cible (régression), jamais une variable explicative du modèle de churn.

## Livrables

| Livrable                                                                 | Emplacement                                                                            |
| ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------- |
| Notebook unique, exécutable (texte + code + résultats + journal de bord) | [`notebooks/churn_saas_certification.ipynb`](notebooks/churn_saas_certification.ipynb) |
| Support de présentation (soutenance orale 1h)                            | `reports/soutenance/`                                                                  |
| Données utilisées                                                        | `data/bronze/`                                                                         |

## Données

3 artefacts fournis, immuables (`data/bronze/`, encodage UTF-8 avec BOM — lire en `utf-8-sig`) :

| Fichier                      | Rôle                                                     |
| ---------------------------- | -------------------------------------------------------- |
| `churn_saas_complet.csv`     | jeu principal (~5000 lignes, 29 colonnes)                |
| `churn_saas_echantillon.csv` | extrait de contrôle (50 lignes)                          |
| `catalogue_plans.csv`        | référentiel des offres (Starter/Pro/Business/Enterprise) |

Dictionnaire de données complet : [`reports/dictionnaire_donnees.md`](reports/dictionnaire_donnees.md). Chemins exposés dans [`src/saas_churn/config.py`](src/saas_churn/config.py).

## Structure

```
.
├── PROJECT.md              # énoncé complet
├── pyproject.toml           # projet uv, Python 3.13
├── src/saas_churn/          # code source (package)
│   ├── config.py            # chemins & constantes
│   ├── data/                # chargement, nettoyage, anti-fuite, features (C3)
│   ├── ml/                  # entraînement, tuning, explicabilité (C4/C5/C8)
│   └── serving/              # sérialisation, scoring d'un lot, cycle mensuel, API et pages (C6, C7)
├── notebooks/
│   ├── churn_saas_certification.ipynb   # livrable noté (plan imposé 0→15)
│   └── bac_a_sable/          # brouillons d'itération (non versionnés)
├── data/
│   ├── bronze/               # artefacts fournis — immuables
│   ├── silver/               # source fidèle, formats corrigés — ignoré par git
│   └── gold/                 # une table par cas d'usage — ignoré par git
├── reports/                  # dictionnaire de données, figures, support de soutenance
└── tests/                    # pytest
```

## Mise en route

Environnement géré par **uv** (Python **3.13.x**, cf. `.python-version`).

```powershell
uv sync                 # crée .venv et installe tout (uv installe Python 3.13 au besoin)
uv run jupyter lab      # ouvre le notebook de rendu
uv run pytest           # tests des modules src/
uv run ruff check .     # lint
```

> Première installation de `uv` (si absent du poste) :
> `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

### Préparer les données sans le notebook

La chaîne bronze → silver → gold s'exécute seule. La date d'extraction est un paramètre : en
exploitation, elle est connue à l'ingestion et chaque lot porte la sienne.

```powershell
uv run churn-prepare --sortie churn   --date-extraction 2025-02-15
uv run churn-prepare --sortie clv     --date-extraction 2025-02-15
uv run churn-prepare --sortie scoring --date-extraction 2025-02-15 --clients data/bronze/churn_saas_echantillon.csv
```

`--sortie scoring` prépare un lot de comptes à scorer : il n'a pas de cible, et la table produite
porte exactement les variables de `gold/churn`, dans le même ordre. C'est ce qui garantit que le
modèle reçoit en exploitation ce sur quoi il a appris.

Les tables de `data/gold/` ne sont pas versionnées — elles se reconstruisent à l'identique depuis
`data/bronze/`, le code et la date d'extraction. Ce qui est versionné est
`reports/manifeste_gold.json` : empreintes des fichiers sources, révision du code, colonnes et
empreinte de contenu de chaque table. Il ne porte pas d'horodatage, si bien qu'un manifeste
inchangé signifie des tables inchangées.

### Exploitation : un cycle mensuel

Quatre commandes, dans l'ordre d'un cycle. Le notebook (section 10) montre les preuves ; ce sont
elles qui font le travail.

```powershell
# 1. Ajuster et sérialiser les deux modèles finaux (une fois, puis à chaque réentraînement)
uv run churn-train --etape final        # écrit models/churn.joblib, models/clv.joblib et leur fiche

# 2. Préparer le lot du mois, sans cible
uv run churn-prepare --sortie scoring --date-extraction 2025-02-15 --clients <lot.csv> --sans-manifeste

# 3. Scorer le lot : la liste des CSM (rang, probabilité, centile, raisons, valeur vie client)
uv run churn-score --lot data/gold/lot_scoring.parquet --date-extraction 2025-02-15 --part 0.20

# 4. (esquisse) consulter un compte à la demande : http://127.0.0.1:8000/docs
uv run churn-serve
```

Les deux modèles et `models/fiche_modeles.json` (versions, SHA-256, révision du code, configuration,
règle de décision) sont versionnés. Le chargement vérifie l'empreinte et la version de scikit-learn
avant d'ouvrir le fichier. `--part` est la capacité de contact ; elle se change sans réentraînement.
Les listes écrites dans `data/scores/` ne sont pas versionnées.

### Déploiement Docker

Architecture cible (section 11) : un hôte unique, sans redondance, exécutable en Docker. Une image
applicative (code, modèles, fiche, catalogue des plans) sert cinq usages ; Prometheus et Grafana
supervisent.

```powershell
Copy-Item .env.example .env        # puis choisir GRAFANA_ADMIN_PASSWORD dans .env (jamais versionné)
docker compose build               # construit l'image applicative
docker tag churn-scoring:local churn-scoring:<version>   # la version du modèle (voir /sante)
docker compose up -d               # api, planificateur, pushgateway, prometheus, grafana
```

| Service | Rôle | Adresse (sur `127.0.0.1` de l'hôte uniquement) |
| --- | --- | --- |
| `api` | `/score`, `/sante`, `/metrics`, et les pages des CSM | `http://127.0.0.1:8000/liste`, `/docs` |
| `planificateur` | appelle `churn-cycle` à son démarrage puis toutes les 24 h (pas à heure fixe) ; seuls les fichiers en attente sont traités | — |
| `pushgateway`, `prometheus` | reçoivent et collectent les métriques (historique de 400 jours) | non publiés |
| `grafana` | tableau de bord de l'exploitation (Prometheus déjà branché) | `http://127.0.0.1:3000` |
| `cycle` | un cycle à la demande, profil `manuel` | — |

**Déposer un export** : un fichier `clients_AAAA-MM-JJ.csv` dans le volume `entree`, au format du
fichier source. Le planificateur le traite au passage suivant ; pour ne pas attendre :

```powershell
docker compose cp data/bronze/churn_saas_echantillon.csv planificateur:/app/data/entree/clients_2025-02-15.csv
docker compose run --rm cycle      # liste, lot préparé et rapport dans le volume `sorties`
docker compose logs planificateur  # une ligne par passage : traité, refusé, rien à faire
```

Le cycle est **idempotent** : un fichier déjà traité (même date, même contenu) est ignoré ; un
fichier refusé n'est pas retenté tant qu'il n'est pas remplacé ; un fichier déjà traité puis
remplacé est un *conflit*, à trancher par `docker compose run --rm cycle churn-cycle --remplacer
/app/data/entree/clients_AAAA-MM-JJ.csv` (chemin **dans le conteneur**). **Changer de modèle** : régénérer les artefacts (`uv run churn-train --etape final`),
relire la fiche, puis `docker compose build`, `docker tag churn-scoring:local
churn-scoring:<version>` et `docker compose up -d` — l'image est la version du modèle.
**Revenir en arrière** : `docker tag churn-scoring:<version précédente> churn-scoring:local`, puis
`docker compose up -d`, qui recrée les conteneurs sur l'image précédente. `<version>` : les douze
premiers caractères du SHA-256 du modèle, rendus par `/sante` (`version_modele`). L'entraînement et
MLflow (journal d'expérimentation) restent hors de l'architecture.

**En déploiement réel**, `entree` et `sorties` deviendraient des dossiers de l'hôte montés dans les
conteneurs (répertoire local ou partage réseau), pour que l'export du système d'information y soit
déposé et que l'import au CRM y lise la liste : un volume géré par Docker n'est pas accessible à un
outil extérieur, d'où `docker compose cp` pour la démonstration.

`docker compose down` arrête tout et conserve les volumes ; `docker compose down -v` les supprime.
**À sauvegarder** : le volume `sorties` (listes livrées, lots préparés, rapports) ; `prometheus` et
`grafana` pour garder l'historique de supervision ; `entree` se reconstitue à partir des exports.

## Stack

pandas · numpy · scipy · scikit-learn · XGBoost · Optuna · SHAP · MLflow (journal d'expérimentation) · matplotlib · seaborn · pyarrow · FastAPI · Jinja2 · Prometheus · Grafana · Docker — outillage dev : JupyterLab, pytest, ruff, mypy.
