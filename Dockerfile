# Image applicative unique (11.3) : le code, les deux modèles, leur fiche et le catalogue des plans.
# Une image est une version du modèle : elle ne se modifie pas. Changer de modèle, c'est construire
# et déployer une nouvelle image ; revenir en arrière, c'est relancer la précédente.
# Cinq usages, une seule image : l'API, le planificateur, le cycle à la demande (mêmes commandes).
FROM python:3.13-slim

# uv, à version épinglée (celle du poste de développement) : mêmes versions de dépendances qu'en dev.
COPY --from=ghcr.io/astral-sh/uv:0.11.21 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    CODECARBON_LOG_LEVEL=error

# Même disposition que le dépôt, sous /app : `config.PROJECT_ROOT` se déduit de l'emplacement du
# package, et les volumes sont montés là où `config` les attend.
WORKDIR /app

# Dépendances d'abord : cette couche ne change que si `pyproject.toml` ou `uv.lock` changent.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY models ./models
COPY data/bronze/catalogue_plans.csv ./data/bronze/catalogue_plans.csv
RUN uv sync --frozen --no-dev

# Un utilisateur sans privilège ; les dossiers écrits (dépôt, sorties, journaux) lui appartiennent,
# et les volumes nommés en héritent à leur première création.
RUN useradd --create-home --uid 1000 churn \
    && mkdir -p data/entree data/scores artifacts \
    && chown -R churn:churn data/entree data/scores artifacts
USER churn

ENV PATH="/app/.venv/bin:${PATH}"
EXPOSE 8000
CMD ["churn-serve"]
