"""Tests saas_churn.ml.tuning — réglage à budget égal, par famille."""

from __future__ import annotations

import pandas as pd
import pytest

from saas_churn import config
from saas_churn.data.decoupage import ENTRAINEMENT, TEST
from saas_churn.ml import tuning

N_ESSAIS_TEST = 3


@pytest.fixture(scope="module")
def gold() -> pd.DataFrame:
    """Un extrait réel de gold/churn, assez grand pour cinq plis stratifiés."""
    return pd.read_parquet(config.GOLD_CHURN).head(150)


@pytest.fixture(scope="module")
def decoupage_entrainement(gold: pd.DataFrame) -> pd.DataFrame:
    ids = list(gold.index) + ["CLI-999901", "CLI-999902"]
    jeux = [ENTRAINEMENT] * len(gold) + [TEST, TEST]
    return pd.DataFrame({"client_id": pd.array(ids, dtype="string"), "jeu": jeux})


def test_famille_inconnue_rejetee(gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="famille inconnue"):
        tuning.regler(
            gold,
            "famille_qui_n_existe_pas",
            decoupage_table=decoupage_entrainement,
            n_essais=N_ESSAIS_TEST,
            suivi=False,
        )


def test_une_table_avec_un_compte_de_test_est_refusee(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    avec_intrus = pd.concat([gold, gold.tail(1).rename(index={gold.index[-1]: "CLI-999901"})])
    with pytest.raises(ValueError, match="jeu d'entraînement"):
        tuning.regler(
            avec_intrus,
            "lineaire",
            decoupage_table=decoupage_entrainement,
            n_essais=N_ESSAIS_TEST,
            suivi=False,
        )


@pytest.mark.parametrize("nom_famille", ["lineaire", "foret", "boosting"])
def test_budget_respecte(
    nom_famille: str, gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    etude = tuning.regler(
        gold,
        nom_famille,
        decoupage_table=decoupage_entrainement,
        n_essais=N_ESSAIS_TEST,
        suivi=False,
    )
    assert len(etude.trials) == N_ESSAIS_TEST
    assert 0.0 <= etude.best_value <= 1.0


def test_reproductible_a_graine_fixee(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    kwargs = dict(decoupage_table=decoupage_entrainement, n_essais=N_ESSAIS_TEST, suivi=False)
    premiere = tuning.regler(gold, "lineaire", **kwargs)
    seconde = tuning.regler(gold, "lineaire", **kwargs)
    assert premiere.best_params == seconde.best_params
    assert premiere.best_value == pytest.approx(seconde.best_value)


class TestFabriqueReglee:
    def test_applique_les_parametres_avec_le_prefixe_modele(self) -> None:
        fabrique = tuning.fabrique_reglee("lineaire", {"C": 3.5})
        pipeline = fabrique()
        assert pytest.approx(3.5) == pipeline.named_steps["modele"].C

    def test_famille_inconnue_rejetee(self) -> None:
        with pytest.raises(ValueError, match="famille inconnue"):
            tuning.fabrique_reglee("famille_qui_n_existe_pas", {})

    def test_pipeline_reglee_s_ajuste(self, gold: pd.DataFrame) -> None:
        X = gold.drop(columns=[config.TARGET_CLASSIFICATION])
        y = gold[config.TARGET_CLASSIFICATION]
        fabrique = tuning.fabrique_reglee("foret", {"n_estimators": 50, "max_depth": 4})
        pipeline = fabrique()
        pipeline.fit(X, y)
        probabilites = pipeline.predict_proba(X)[:, 1]
        assert ((probabilites >= 0) & (probabilites <= 1)).all()
        assert pipeline.named_steps["modele"].n_estimators == 50
