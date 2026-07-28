"""Chemins et constantes du projet (cas d'usage 01 — churn SaaS)."""

from __future__ import annotations

from pathlib import Path

# Racine du dépôt = deux niveaux au-dessus de ce fichier (src/saas_churn/).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Architecture des données (convention Cookiecutter Data Science).
DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW = DATA_DIR / "raw"          # artefacts fournis, immuables (lecture seule)
DATA_INTERIM = DATA_DIR / "interim"
DATA_PROCESSED = DATA_DIR / "processed"

# Artefacts bruts fournis (cf. PROJECT.md § Jeux de données).
RAW_CLIENTS = DATA_RAW / "churn_saas_complet.csv"
RAW_CLIENTS_SAMPLE = DATA_RAW / "churn_saas_echantillon.csv"
RAW_PLANS = DATA_RAW / "catalogue_plans.csv"
RAW_ENCODING = "utf-8-sig"           # les 3 CSV comportent un BOM UTF-8

# Sorties.
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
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

# API de scoring (esquisse, C6).
SERVE_HOST = "127.0.0.1"
SERVE_PORT = 8000
