"""Tests saas_churn.data.preparation — chaîne autonome et lot de scoring."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from saas_churn import config
from saas_churn.data import cleaning, preparation
from saas_churn.data.loaders import charger_clients

DATE = "2025-02-15"


@pytest.fixture(scope="module")
def gold_churn():
    return preparation.construire("churn", DATE)


@pytest.fixture(scope="module")
def lot_scoring(tmp_path_factory):
    """Échantillon privé de ses colonnes de fin de période, comme un vrai lot à scorer."""
    chemin = tmp_path_factory.mktemp("lot") / "lot.csv"
    brut = pd.read_csv(config.BRONZE_CLIENTS_SAMPLE, dtype=str, encoding=config.BRONZE_ENCODING)
    brut.drop(columns=list(cleaning.COLONNES_FIN_DE_PERIODE)).to_csv(
        chemin, index=False, encoding=config.BRONZE_ENCODING
    )
    return preparation.construire("scoring", DATE, chemin_clients=chemin)


def test_chaine_reproduit_la_table_du_notebook(gold_churn):
    """La ligne de commande et le notebook passent par le même chemin de code."""
    from saas_churn.data import features
    from saas_churn.data.loaders import charger_plans

    silver = cleaning.ajouter_date_extraction(
        cleaning.construire_silver_clients(charger_clients()), DATE
    )
    plans = cleaning.construire_silver_plans(charger_plans())
    pd.testing.assert_frame_equal(gold_churn, features.construire_gold_churn(silver, plans))


def test_lot_de_scoring_porte_les_memes_variables(gold_churn, lot_scoring):
    """Garde-fou central : aucune dérive possible entre l'entraînement et l'exploitation."""
    assert list(lot_scoring.columns) == [
        colonne for colonne in gold_churn.columns if colonne != config.TARGET_CLASSIFICATION
    ]


def test_lot_de_scoring_na_pas_de_cible(lot_scoring):
    assert config.TARGET_CLASSIFICATION not in lot_scoring.columns
    assert len(lot_scoring) == 50


def test_cible_retiree_si_le_fichier_en_porte_une():
    """Un extrait passé rejoué en scoring donne la même table qu'un lot sans cible."""
    lot = preparation.construire("scoring", DATE, chemin_clients=config.BRONZE_CLIENTS_SAMPLE)
    assert config.TARGET_CLASSIFICATION not in lot.columns


def test_colonne_vraiment_absente_leve_une_erreur(tmp_path):
    chemin = tmp_path / "ampute.csv"
    brut = pd.read_csv(config.BRONZE_CLIENTS_SAMPLE, dtype=str, encoding=config.BRONZE_ENCODING)
    brut.drop(columns=["csat"]).to_csv(chemin, index=False, encoding=config.BRONZE_ENCODING)
    with pytest.raises(ValueError, match="absente"):
        preparation.construire("scoring", DATE, chemin_clients=chemin)


def test_sortie_inconnue_rejetee():
    with pytest.raises(ValueError, match="sortie inconnue"):
        preparation.construire("entrainement", DATE)


def test_main_ecrit_le_fichier(tmp_path):
    destination = tmp_path / "lot_scoring.parquet"
    code = preparation.main(
        [
            "--sortie",
            "scoring",
            "--date-extraction",
            DATE,
            "--clients",
            str(config.BRONZE_CLIENTS_SAMPLE),
            "--destination",
            str(destination),
            "--sans-manifeste",
        ]
    )
    assert code == 0
    assert len(pd.read_parquet(destination)) == 50


def test_main_inscrit_la_construction_au_manifeste(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MANIFESTE", tmp_path / "manifeste_gold.json")
    preparation.main(
        [
            "--sortie",
            "scoring",
            "--date-extraction",
            DATE,
            "--clients",
            str(config.BRONZE_CLIENTS_SAMPLE),
            "--destination",
            str(tmp_path / "lot.parquet"),
        ]
    )
    contenu = json.loads(config.MANIFESTE.read_text(encoding="utf-8"))
    assert contenu["scoring"]["lignes"] == 50
    assert contenu["scoring"]["date_extraction"] == DATE
    assert config.TARGET_CLASSIFICATION not in contenu["scoring"]["colonnes"]
