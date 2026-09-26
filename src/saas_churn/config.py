"""Chemins et constantes du projet (cas d'usage 01 — churn SaaS)."""

from __future__ import annotations

import os
from pathlib import Path

# Racine du dépôt = deux niveaux au-dessus de ce fichier (src/saas_churn/).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Architecture des données en trois couches (bronze / silver / gold).
DATA_DIR = PROJECT_ROOT / "data"
DATA_BRONZE = DATA_DIR / "bronze"    # artefacts fournis, immuables (lecture seule)
DATA_SILVER = DATA_DIR / "silver"    # source fidèle, formats corrigés
DATA_GOLD = DATA_DIR / "gold"        # une table par cas d'usage

# Artefacts bruts fournis (cf. PROJECT.md § Jeux de données).
BRONZE_CLIENTS = DATA_BRONZE / "churn_saas_complet.csv"
BRONZE_CLIENTS_SAMPLE = DATA_BRONZE / "churn_saas_echantillon.csv"
BRONZE_PLANS = DATA_BRONZE / "catalogue_plans.csv"
BRONZE_ENCODING = "utf-8-sig"        # les 3 CSV comportent un BOM UTF-8

# Couches dérivées (régénérables depuis le notebook, non versionnées).
SILVER_CLIENTS = DATA_SILVER / "clients.parquet"
SILVER_PLANS = DATA_SILVER / "plans.parquet"
GOLD_CHURN = DATA_GOLD / "churn.parquet"
GOLD_CLV = DATA_GOLD / "clv.parquet"
GOLD_LOT_SCORING = DATA_GOLD / "lot_scoring.parquet"  # lot à scorer, sans cible

# Sorties.
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
MANIFESTE = REPORTS_DIR / "manifeste_gold.json"  # versionné : prouve quelle table a été produite
MODELS_DIR = PROJECT_ROOT / "models"
MODELE_CHURN = MODELS_DIR / "churn.joblib"    # versionnés, avec leur fiche (10.2)
MODELE_CLV = MODELS_DIR / "clv.joblib"
FICHE_MODELES = MODELS_DIR / "fiche_modeles.json"
SCORES_DIR = DATA_DIR / "scores"               # listes mensuelles par compte, non versionnées
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"

# Tracking MLflow local (backend SQLite, non versionné — cf. .gitignore).
MLFLOW_TRACKING_URI = f"sqlite:///{(ARTIFACTS_DIR / 'mlflow.db').as_posix()}"
MLFLOW_EXPERIMENT = "saas-churn"

# Cibles imposées par l'énoncé.
TARGET_CLASSIFICATION = "churn"                 # cible principale (binaire)
TARGET_REGRESSION = "valeur_vie_client_eur"     # cible secondaire — jamais en entrée du
                                                 # modèle de churn (règle de l'énoncé)
IDENTIFIER_COLS = ("client_id",)

# Découpage entraînement / test, fixé avant toute analyse liée à la cible (fichier versionné).
DECOUPAGE = DATA_DIR / "decoupage.csv"
PART_TEST = 0.2
GRAINE = 42

# Capacité de contact des responsables de comptes : part du portefeuille contactée chaque mois.
# Hypothèse de travail (8.6), à valider avec le métier. Le seuil de décision s'en déduit ; le
# modèle, lui, n'en dépend pas : changer cette valeur ne demande aucun réentraînement.
PART_CAPACITE = 0.20

# Coût d'un faux négatif, en multiples du coût d'un faux positif (4.2 : il est supérieur à 1, sans
# chiffre fourni). `None` tant que le métier n'a pas donné de ratio : le notebook n'en invente pas
# et se contente de sa grille de sensibilité (8.6.3). Renseigné, ce ratio s'ajoute à la grille et
# fait mesurer ce que coûte le plafond de capacité. Il ne pilote pas le seuil : la capacité, limite
# dure, reste la règle (8.6.4).
RATIO_COUT: float | None = None

# API de scoring (esquisse, C6). Hors conteneur, l'API n'écoute que sur la machine locale ; dans un
# conteneur elle doit écouter sur toutes les interfaces du conteneur (variable d'environnement),
# les ports n'étant publiés que sur `127.0.0.1` de l'hôte (11).
SERVE_HOST = os.environ.get("SAAS_CHURN_SERVE_HOST", "127.0.0.1")
SERVE_PORT = 8000

# Exploitation (11) : les exports mensuels du système d'information du client sont déposés ici, sous
# le nom `clients_AAAA-MM-JJ.csv` (la date d'extraction est dans le nom).
ENTREE_DIR = DATA_DIR / "entree"
MOTIF_ENTREE = r"^clients_(\d{4}-\d{2}-\d{2})\.csv$"
# Adresse de la Pushgateway (`hote:port`) où le cycle pousse ses métriques. `None` : aucune poussée.
PUSHGATEWAY = os.environ.get("SAAS_CHURN_PUSHGATEWAY") or None
