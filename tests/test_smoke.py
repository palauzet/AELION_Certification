"""Test de fumée : le package s'importe et l'arborescence de données existe."""

from __future__ import annotations

import saas_churn
from saas_churn import config


def test_package_importable():
    assert saas_churn.__version__


def test_arborescence_donnees():
    assert config.DATA_BRONZE.is_dir()
    assert config.BRONZE_CLIENTS.exists()
