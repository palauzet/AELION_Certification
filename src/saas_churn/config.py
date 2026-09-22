"""Chemins et constantes du projet (cas d'usage 01 — churn SaaS)."""

from __future__ import annotations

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

# API de scoring (esquisse, C6).
SERVE_HOST = "127.0.0.1"
SERVE_PORT = 8000
