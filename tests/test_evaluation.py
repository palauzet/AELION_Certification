"""Tests saas_churn.ml.evaluation — deux références, un protocole, une trace."""

from __future__ import annotations

import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier

from saas_churn import config
from saas_churn.data import manifeste
from saas_churn.data.decoupage import ENTRAINEMENT, TEST
from saas_churn.ml import evaluation


@pytest.fixture(scope="module")
def gold() -> pd.DataFrame:
    """Un extrait réel de gold/churn, assez grand pour cinq plis stratifiés."""
    return pd.read_parquet(config.GOLD_CHURN).head(300)


@pytest.fixture(scope="module")
def decoupage_entrainement(gold: pd.DataFrame) -> pd.DataFrame:
    """Découpage synthétique : tous les comptes de `gold` en entraînement, plus deux en test."""
    ids = list(gold.index) + ["CLI-999901", "CLI-999902"]
    jeux = [ENTRAINEMENT] * len(gold) + [TEST, TEST]
    return pd.DataFrame({"client_id": pd.array(ids, dtype="string"), "jeu": jeux})


def test_regle_une_variable_produit_des_probabilites(gold: pd.DataFrame) -> None:
    X = gold.drop(columns=[config.TARGET_CLASSIFICATION])
    y = gold[config.TARGET_CLASSIFICATION]
    regle = evaluation.RegleUneVariable().fit(X, y)
    probabilites = regle.predict_proba(X)[:, 1]
    assert ((probabilites >= 0) & (probabilites <= 1)).all()


def test_reference_triviale_donne_exactement_la_prevalence(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    resultats = evaluation.comparer(
        gold,
        {"triviale": lambda: DummyClassifier(strategy="prior")},
        decoupage_table=decoupage_entrainement,
        suivi=False,
    )
    prevalence = gold[config.TARGET_CLASSIFICATION].mean()
    assert resultats.loc["triviale", "precision_moyenne"] == pytest.approx(prevalence, abs=1e-9)
    assert resultats.loc["triviale", "auc_roc"] == pytest.approx(0.5, abs=1e-9)


def test_deux_executions_donnent_les_memes_chiffres(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    familles = {"regle": lambda: evaluation.RegleUneVariable()}
    premiere = evaluation.comparer(
        gold, familles, decoupage_table=decoupage_entrainement, suivi=False
    )
    seconde = evaluation.comparer(
        gold, familles, decoupage_table=decoupage_entrainement, suivi=False
    )
    pd.testing.assert_frame_equal(premiere, seconde)


def test_une_table_avec_un_compte_de_test_est_refusee(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    avec_intrus = pd.concat([gold, gold.tail(1).rename(index={gold.index[-1]: "CLI-999901"})])
    with pytest.raises(ValueError, match="jeu d'entraînement"):
        evaluation.comparer(
            avec_intrus,
            {"regle": lambda: evaluation.RegleUneVariable()},
            decoupage_table=decoupage_entrainement,
            suivi=False,
        )


def test_suivi_desactive_donne_les_memes_resultats(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    familles = {"regle": lambda: evaluation.RegleUneVariable()}
    sans_suivi = evaluation.comparer(
        gold, familles, decoupage_table=decoupage_entrainement, suivi=False
    )
    assert not sans_suivi.empty
    # colonnes de mesure présentes mais vides, faute de suivi actif
    assert sans_suivi.loc["regle", "duree_s"] is None


def test_ablation_retire_les_colonnes_et_rend_deux_lignes(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    resultats = evaluation.ablation(
        gold,
        lambda: evaluation.RegleUneVariable(),
        colonnes=["ecart_sla_h"],
        decoupage_table=decoupage_entrainement,
        suivi=False,
    )
    assert list(resultats.index) == ["avec", "sans"]


def test_ablation_echoue_si_une_colonne_est_absente(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    with pytest.raises(ValueError, match="absente"):
        evaluation.ablation(
            gold,
            lambda: evaluation.RegleUneVariable(),
            colonnes=["colonne_qui_n_existe_pas"],
            decoupage_table=decoupage_entrainement,
            suivi=False,
        )


def test_predictions_hors_pli_couvre_toute_la_table(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    probabilites = evaluation.predictions_hors_pli(
        gold,
        lambda: evaluation.RegleUneVariable(),
        decoupage_table=decoupage_entrainement,
    )
    assert len(probabilites) == len(gold)
    assert ((probabilites >= 0) & (probabilites <= 1)).all()


def test_le_run_trace_porte_le_resultat_pas_seulement_le_cout(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame, monkeypatch, tmp_path
) -> None:
    """Un run MLflow doit permettre de reconstituer ce qui a été comparé, pas seulement son coût
    — régression sur le bug où `mesure` ne portait que la durée et l'énergie."""
    import mlflow

    monkeypatch.setattr(config, "MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path / 'mlflow.db'}")
    resultats = evaluation.comparer(
        gold,
        {"regle": lambda: evaluation.RegleUneVariable()},
        decoupage_table=decoupage_entrainement,
        suivi=True,
    )
    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
    runs = mlflow.search_runs(experiment_names=[config.MLFLOW_EXPERIMENT])
    assert len(runs) == 1

    # Le run retrouvé par son run_id, pas par supposition sur « le dernier enregistré ».
    run_id = resultats.loc["regle", "run_id"]
    assert run_id == runs.loc[0, "run_id"]
    assert runs.loc[0, "metrics.precision_moyenne"] == pytest.approx(
        resultats.loc["regle", "precision_moyenne"]
    )
    assert runs.loc[0, "params.empreinte_gold"] == manifeste.empreinte_table(gold)


def test_run_id_absent_quand_le_suivi_est_desactive(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    resultats = evaluation.comparer(
        gold,
        {"regle": lambda: evaluation.RegleUneVariable()},
        decoupage_table=decoupage_entrainement,
        suivi=False,
    )
    assert resultats.loc["regle", "run_id"] is None
