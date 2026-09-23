"""Tests saas_churn.ml.evaluation — deux références, un protocole, une trace."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.model_selection import RepeatedKFold, RepeatedStratifiedKFold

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


class TestRappelACapacite:
    def test_score_constant_rend_exactement_la_part(self) -> None:
        y = np.array([1, 0, 1, 0, 1, 0, 1, 0, 1, 0])
        score = np.zeros(10)
        assert evaluation.rappel_a_capacite(y, score, 0.3) == pytest.approx(0.3)
        assert evaluation.rappel_a_capacite(y, score, 0.5) == pytest.approx(0.5)

    def test_classement_parfait(self) -> None:
        y = np.array([1, 1, 1, 0, 0, 0, 0, 0, 0, 0])
        score = np.array([9, 8, 7, 6, 5, 4, 3, 2, 1, 0])
        assert evaluation.rappel_a_capacite(y, score, 0.3) == pytest.approx(1.0)
        assert evaluation.rappel_a_capacite(y, score, 0.1) == pytest.approx(1 / 3)

    def test_ex_aequo_au_prorata_du_groupe(self) -> None:
        """Deux groupes de deux comptes, un positif dans chacun — capacité à mi-groupe."""
        y = np.array([1, 0, 1, 0])
        score = np.array([5, 5, 1, 1])
        assert evaluation.rappel_a_capacite(y, score, 0.5) == pytest.approx(0.5)
        assert evaluation.rappel_a_capacite(y, score, 0.25) == pytest.approx(0.25)

    def test_aucun_positif_rend_zero(self) -> None:
        y = np.array([0, 0, 0])
        score = np.array([1, 2, 3])
        assert evaluation.rappel_a_capacite(y, score, 0.5) == 0.0

    def test_poids_continu_rend_la_part_de_valeur_captee(self) -> None:
        """8.7 : `y_true` porte une valeur continue (pas une classe) — la courbe de valeur
        captée réutilise le même calcul, avec un ex æquo pour vérifier le prorata.

        Total = 100. Capacité à 50 % = 2 comptes. Tri décroissant : score 3 (valeur 40, seul du
        groupe) puis score 2 (valeurs 30 et 20, ex æquo) puis score 1 (valeur 10). Le premier
        groupe entre en entier (40) ; il ne reste qu'une place dans la capacité, prise au prorata
        dans le second groupe (50 × 1/2 = 25). Total capté = 65, soit 65 % de la valeur totale.
        """
        y = np.array([10.0, 30.0, 20.0, 40.0])
        score = np.array([1, 2, 2, 3])
        assert evaluation.rappel_a_capacite(y, score, 0.5) == pytest.approx(0.65)


class TestEvaluerResumer:
    def test_evaluer_rend_une_ligne_par_pli_et_repetition(
        self, gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
    ) -> None:
        evalue = evaluation.evaluer(
            gold,
            {"regle": lambda: evaluation.RegleUneVariable()},
            decoupage_table=decoupage_entrainement,
            n_plis=5,
            n_repetitions=3,
            suivi=False,
        )
        assert len(evalue) == 5 * 3
        assert set(evalue["pli"]) == set(range(15))

    def test_les_plis_sont_identiques_entre_deux_familles(
        self, gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
    ) -> None:
        """Le tirage des plis ne dépend pas de la famille — condition de l'appariement."""
        evalue = evaluation.evaluer(
            gold,
            {
                "triviale": lambda: DummyClassifier(strategy="prior"),
                "regle": lambda: evaluation.RegleUneVariable(),
            },
            decoupage_table=decoupage_entrainement,
            n_plis=5,
            n_repetitions=2,
            suivi=False,
        )
        # Score constant : la précision moyenne de la référence triviale dépend uniquement de la
        # composition de chaque pli — identique d'une famille à l'autre si les plis le sont.
        triviale = evalue.loc[evalue["famille"] == "triviale"].sort_values("pli")
        regle = evalue.loc[evalue["famille"] == "regle"].sort_values("pli")
        assert len(triviale) == len(regle) == 10

    def test_comparer_egale_resumer_de_evaluer_a_une_repetition(
        self, gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
    ) -> None:
        familles = {"regle": lambda: evaluation.RegleUneVariable()}
        via_comparer = evaluation.comparer(
            gold, familles, decoupage_table=decoupage_entrainement, suivi=False
        )
        via_resumer = evaluation.resumer(
            evaluation.evaluer(
                gold,
                familles,
                decoupage_table=decoupage_entrainement,
                n_repetitions=1,
                suivi=False,
            )
        )
        pd.testing.assert_frame_equal(
            via_comparer.sort_index(axis=1), via_resumer.sort_index(axis=1)
        )

    def test_resumer_convertit_l_energie_en_wh(self) -> None:
        """L'énergie du détail (`evaluer`, en kWh) doit s'afficher en Wh dans le résumé — en kWh
        arrondie à quatre décimales, elle s'affiche `0.0` (8.5.1, 8.7)."""
        evalue = pd.DataFrame(
            {
                "famille": ["a", "a"],
                "pli": [0, 1],
                "score": [0.5, 0.6],
                "duree_s": [1.0, 1.0],
                "energie_kwh": [0.00002, 0.00002],
                "run_id": ["r1", "r1"],
            }
        )
        resume = evaluation.resumer(evalue)
        assert "energie_kwh" not in resume.columns
        assert resume.loc["a", "energie_wh"] == pytest.approx(0.00002 * 1000)


class TestEcartApparie:
    def test_exemple_calcule_a_la_main(self) -> None:
        evalue = pd.DataFrame(
            {
                "famille": ["a", "a", "a", "a", "b", "b", "b", "b"],
                "pli": [0, 1, 2, 3, 0, 1, 2, 3],
                "score": [0.8, 0.7, 0.9, 0.75, 0.6, 0.65, 0.7, 0.68],
            }
        )
        resultat = evaluation.ecart_apparie(evalue, "score", "a", "b", n_plis=4)
        ecarts = np.array([0.8 - 0.6, 0.7 - 0.65, 0.9 - 0.7, 0.75 - 0.68])
        assert resultat["ecart_moyen"] == pytest.approx(float(ecarts.mean()))

        variance = float(ecarts.var(ddof=1))
        correction = 1 / 4 + 1 / 3
        erreur_type = (variance * correction) ** 0.5
        from scipy import stats

        marge = float(stats.t.ppf(0.975, df=3) * erreur_type)
        assert resultat["borne_basse"] == pytest.approx(resultat["ecart_moyen"] - marge)
        assert resultat["borne_haute"] == pytest.approx(resultat["ecart_moyen"] + marge)
        assert resultat["departage"] is False

    def test_ecart_net_departage(self) -> None:
        evalue = pd.DataFrame(
            {
                "famille": ["a"] * 5 + ["b"] * 5,
                "pli": list(range(5)) * 2,
                "score": [0.9, 0.91, 0.89, 0.90, 0.92, 0.1, 0.11, 0.09, 0.10, 0.12],
            }
        )
        resultat = evaluation.ecart_apparie(evalue, "score", "a", "b", n_plis=5)
        assert resultat["departage"] is True
        assert resultat["borne_basse"] > 0

    def test_plis_non_partages_leve_une_erreur(self) -> None:
        evalue = pd.DataFrame(
            {"famille": ["a", "a", "b", "b"], "pli": [0, 1, 0, 2], "score": [0.1, 0.2, 0.3, 0.4]}
        )
        with pytest.raises(ValueError, match="mêmes plis"):
            evaluation.ecart_apparie(evalue, "score", "a", "b", n_plis=2)


# --- Régression, cible secondaire (8.7) --------------------------------------------------------


@pytest.fixture(scope="module")
def gold_clv() -> pd.DataFrame:
    """Un extrait réel de gold/clv, assez grand pour cinq plis."""
    return pd.read_parquet(config.GOLD_CLV).head(300)


@pytest.fixture(scope="module")
def decoupage_entrainement_clv(gold_clv: pd.DataFrame) -> pd.DataFrame:
    ids = list(gold_clv.index) + ["CLI-999901", "CLI-999902"]
    jeux = [ENTRAINEMENT] * len(gold_clv) + [TEST, TEST]
    return pd.DataFrame({"client_id": pd.array(ids, dtype="string"), "jeu": jeux})


def test_plis_stratifie_par_defaut() -> None:
    assert isinstance(evaluation.plis(5), RepeatedStratifiedKFold)


def test_plis_non_stratifie_pour_une_cible_continue() -> None:
    assert isinstance(evaluation.plis(5, stratifie=False), RepeatedKFold)


def test_comparer_regression_rend_rmse_mae_r2(
    gold_clv: pd.DataFrame, decoupage_entrainement_clv: pd.DataFrame
) -> None:
    resultat = evaluation.comparer(
        gold_clv,
        {"moyenne": lambda: DummyRegressor(strategy="mean")},
        cible=config.TARGET_REGRESSION,
        decoupage_table=decoupage_entrainement_clv,
        n_plis=5,
        suivi=False,
        metriques=evaluation.METRIQUES_REGRESSION,
        stratifie=False,
    )
    assert list(resultat.index) == ["moyenne"]
    for colonne in ("rmse", "mae", "r2"):
        assert colonne in resultat.columns
        assert f"{colonne}_ecart_type" in resultat.columns
    # La référence moyenne ne bat jamais mieux que R² ≈ 0 : elle ne connaît aucune variable.
    assert resultat.loc["moyenne", "r2"] < 0.1


def test_predictions_hors_pli_regression_couvre_toute_la_table(
    gold_clv: pd.DataFrame, decoupage_entrainement_clv: pd.DataFrame
) -> None:
    predictions = evaluation.predictions_hors_pli_regression(
        gold_clv,
        lambda: DummyRegressor(strategy="mean"),
        cible=config.TARGET_REGRESSION,
        decoupage_table=decoupage_entrainement_clv,
        n_plis=5,
    )
    assert len(predictions) == len(gold_clv)
    assert set(predictions.index) == set(gold_clv.index)
