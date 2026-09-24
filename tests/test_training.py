"""Tests saas_churn.ml.training — chaîne autonome de comparaison et de réglage."""

from __future__ import annotations

import pandas as pd
import pytest

from saas_churn import config
from saas_churn.ml import training


@pytest.fixture(scope="module")
def gold() -> pd.DataFrame:
    """Un extrait réel de gold/churn, restreint aux comptes d'entraînement du découpage réel."""
    return pd.read_parquet(config.GOLD_CHURN).head(400)


def test_comparer_rend_deux_references_et_trois_familles(gold: pd.DataFrame) -> None:
    resultats = training.comparer(n_plis=3, suivi=False, gold=gold)
    attendues = {"triviale", "regle_une_variable", "lineaire", "foret", "boosting"}
    assert set(resultats.index) == attendues
    assert resultats["precision_moyenne"].between(0, 1).all()


def test_regler_rend_une_ligne_par_famille(gold: pd.DataFrame) -> None:
    resultats = training.regler(n_essais=2, n_plis=3, suivi=False, gold=gold)
    assert set(resultats.index) == {"lineaire", "foret", "boosting"}
    assert "meilleure_precision_moyenne" in resultats.columns


def test_main_etape_comparaison_ecrit_le_fichier(gold: pd.DataFrame, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pd, "read_parquet", lambda *_a, **_k: gold)
    destination = tmp_path / "comparaison.csv"
    code = training.main(
        [
            "--etape",
            "comparaison",
            "--n-plis",
            "3",
            "--sans-suivi",
            "--destination",
            str(destination),
        ]
    )
    assert code == 0
    assert destination.exists()
    lu = pd.read_csv(destination, index_col=0)
    assert len(lu) == 5


def test_main_etape_reglage_ecrit_le_fichier(gold: pd.DataFrame, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pd, "read_parquet", lambda *_a, **_k: gold)
    destination = tmp_path / "reglage.csv"
    code = training.main(
        [
            "--etape",
            "reglage",
            "--n-essais",
            "2",
            "--n-plis",
            "3",
            "--sans-suivi",
            "--destination",
            str(destination),
        ]
    )
    assert code == 0
    lu = pd.read_csv(destination, index_col=0)
    assert len(lu) == 3


def test_comparer_avec_repetitions_garde_la_meme_forme(gold: pd.DataFrame) -> None:
    simple = training.comparer(n_plis=3, n_repetitions=1, suivi=False, gold=gold)
    repete = training.comparer(n_plis=3, n_repetitions=2, suivi=False, gold=gold)
    assert list(simple.columns) == list(repete.columns)
    assert set(simple.index) == set(repete.index)


# --- Régression, cible secondaire (8.7) --------------------------------------------------------


@pytest.fixture(scope="module")
def gold_clv() -> pd.DataFrame:
    """Un extrait réel de gold/clv, restreint aux comptes d'entraînement du découpage réel."""
    return pd.read_parquet(config.GOLD_CLV).head(400)


def test_comparer_clv_rend_une_reference_et_trois_familles(gold_clv: pd.DataFrame) -> None:
    resultats = training.comparer_clv(n_plis=3, suivi=False, gold=gold_clv)
    assert set(resultats.index) == {"moyenne", "lineaire", "foret", "boosting"}
    for colonne in ("rmse", "mae", "r2"):
        assert colonne in resultats.columns
    assert (resultats["rmse"] > 0).all()


def test_main_etape_comparaison_clv_ecrit_le_fichier(
    gold_clv: pd.DataFrame, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(pd, "read_parquet", lambda *_a, **_k: gold_clv)
    destination = tmp_path / "comparaison_clv.csv"
    code = training.main(
        [
            "--etape",
            "comparaison-clv",
            "--n-plis",
            "3",
            "--sans-suivi",
            "--destination",
            str(destination),
        ]
    )
    assert code == 0
    lu = pd.read_csv(destination, index_col=0)
    assert len(lu) == 4


# --- Modèle final (9.8) --------------------------------------------------------------------------


def test_entrainer_final_refuse_un_compte_de_test(gold: pd.DataFrame) -> None:
    from saas_churn.data.decoupage import TEST, charger_decoupage, extraire
    from saas_churn.ml import pipelines

    decoupage = charger_decoupage()
    intrus = extraire(gold, decoupage, TEST)
    assert len(intrus) > 0
    with pytest.raises(ValueError, match="jeu de test n'est pas ouvert"):
        training.entrainer_final(intrus, pipelines.pipeline_lineaire, suivi=False)


def test_entrainer_final_ajuste_sur_tous_les_comptes_d_entrainement(gold: pd.DataFrame) -> None:
    from saas_churn.data.decoupage import ENTRAINEMENT, charger_decoupage, extraire
    from saas_churn.ml import pipelines

    entrainement = extraire(gold, charger_decoupage(), ENTRAINEMENT)
    modele, suivi = training.entrainer_final(entrainement, pipelines.pipeline_lineaire, suivi=False)
    probabilites = modele.predict_proba(entrainement.drop(columns=[config.TARGET_CLASSIFICATION]))
    assert probabilites.shape[0] == len(entrainement)
    assert suivi.run_id is None
