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
│   └── serving/              # esquisse d'API de scoring (C6)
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

## Stack

pandas · numpy · scipy · scikit-learn · XGBoost · Optuna · SHAP · MLflow · matplotlib · seaborn · pyarrow · FastAPI — outillage dev : JupyterLab, pytest, ruff, mypy.
