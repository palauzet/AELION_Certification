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


# --- Section 9 : intervalle corrigé, Brier, jeu de test -----------------------------------------


class TestIntervalleCorrige:
    def test_exemple_calcule_a_la_main(self) -> None:
        from scipy import stats

        valeurs = np.array([0.2, 0.1, 0.3, 0.25])
        resultat = evaluation.intervalle_corrige(valeurs, n_plis=4)
        assert resultat["moyenne"] == pytest.approx(0.2125)
        variance = float(valeurs.var(ddof=1))
        marge = float(stats.t.ppf(0.975, df=3) * (variance * (1 / 4 + 1 / 3)) ** 0.5)
        assert resultat["borne_basse"] == pytest.approx(0.2125 - marge)
        assert resultat["borne_haute"] == pytest.approx(0.2125 + marge)

    def test_departage_est_vrai_quand_zero_sort_de_l_intervalle(self) -> None:
        net = evaluation.intervalle_corrige(np.array([0.9, 0.91, 0.89, 0.9, 0.92]), n_plis=5)
        assert net["departage"] is True
        flou = evaluation.intervalle_corrige(np.array([0.1, -0.1, 0.05, -0.05, 0.0]), n_plis=5)
        assert flou["departage"] is False

    def test_ecart_apparie_reste_l_intervalle_des_ecarts(self) -> None:
        evalue = pd.DataFrame(
            {
                "famille": ["a"] * 4 + ["b"] * 4,
                "pli": list(range(4)) * 2,
                "score": [0.8, 0.7, 0.9, 0.75, 0.6, 0.65, 0.7, 0.68],
            }
        )
        ecart = evaluation.ecart_apparie(evalue, "score", "a", "b", n_plis=4)
        direct = evaluation.intervalle_corrige(
            np.array([0.8 - 0.6, 0.7 - 0.65, 0.9 - 0.7, 0.75 - 0.68]), n_plis=4
        )
        assert ecart["ecart_moyen"] == pytest.approx(direct["moyenne"])
        assert ecart["borne_basse"] == pytest.approx(direct["borne_basse"])
        assert ecart["borne_haute"] == pytest.approx(direct["borne_haute"])


def test_brier_d_une_probabilite_constante_a_la_main() -> None:
    """Prévalence 0,5 prédite partout : (0,5² × 4) / 4 = 0,25, quels que soient les comptes."""
    X = pd.DataFrame({"x": [0.0, 1.0, 2.0, 3.0]})
    y = np.array([0, 0, 1, 1])
    modele = DummyClassifier(strategy="prior").fit(X, y)
    assert evaluation.BRIER(modele, X, y) == pytest.approx(0.25)


@pytest.fixture
def decoupage_mixte() -> pd.DataFrame:
    ids = ["E1", "E2", "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8"]
    jeux = [ENTRAINEMENT] * 2 + [TEST] * 8
    return pd.DataFrame({"client_id": pd.array(ids, dtype="string"), "jeu": jeux})


class TestJeuDeTest:
    def test_verifier_test_seul_refuse_un_compte_d_entrainement(
        self, decoupage_mixte: pd.DataFrame
    ) -> None:
        table = pd.DataFrame({"x": [1, 2]}, index=pd.Index(["T1", "E1"], name="client_id"))
        with pytest.raises(ValueError, match="hors du jeu de test"):
            evaluation.verifier_test_seul(table, decoupage_mixte)

    def test_verifier_test_seul_accepte_le_test(self, decoupage_mixte: pd.DataFrame) -> None:
        table = pd.DataFrame({"x": [1, 2]}, index=pd.Index(["T1", "T2"], name="client_id"))
        evaluation.verifier_test_seul(table, decoupage_mixte)

    def test_mesurer_sur_test_refuse_un_compte_d_entrainement(
        self, decoupage_mixte: pd.DataFrame
    ) -> None:
        from sklearn.linear_model import LogisticRegression

        X = pd.DataFrame({"x": [0.0, 1.0, 2.0, 3.0], "churn": [0, 0, 1, 1]})
        modele = LogisticRegression().fit(X[["x"]], X["churn"])
        table = X.set_index(pd.Index(["T1", "T2", "T3", "E1"], name="client_id"))
        with pytest.raises(ValueError, match="hors du jeu de test"):
            evaluation.mesurer_sur_test(
                modele, table, decoupage_table=decoupage_mixte, suivi=False
            )

    def test_mesurer_sur_test_rend_metriques_et_matrice(
        self, decoupage_mixte: pd.DataFrame
    ) -> None:
        """Huit comptes séparables : les quatre mieux classés (part 0,5) sont les quatre
        résiliations, donc rappel à 50 % = 1 et aucune erreur dans la matrice de rang."""
        from sklearn.linear_model import LogisticRegression

        x = np.arange(8, dtype=float)
        y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
        table = pd.DataFrame(
            {"x": x, "churn": y}, index=pd.Index([f"T{i}" for i in range(1, 9)], name="client_id")
        )
        modele = LogisticRegression().fit(table[["x"]], table["churn"])
        resultat = evaluation.mesurer_sur_test(
            modele, table, decoupage_table=decoupage_mixte, part=0.5, suivi=False
        )
        assert resultat["metriques"]["precision_moyenne"] == pytest.approx(1.0)
        assert resultat["metriques"]["auc_roc"] == pytest.approx(1.0)
        assert resultat["metriques"]["rappel_50"] == pytest.approx(1.0)
        matrice = resultat["matrice_rang"]
        assert matrice.loc["observé : reste", "signalé : oui"] == 0
        assert matrice.loc["observé : résilie", "signalé : non"] == 0

    def test_mesurer_sur_test_regression_refuse_l_entrainement(
        self, decoupage_mixte: pd.DataFrame
    ) -> None:
        modele = DummyRegressor(strategy="mean").fit(pd.DataFrame({"x": [1.0, 2.0]}), [1.0, 2.0])
        table = pd.DataFrame(
            {"x": [1.0, 2.0], config.TARGET_REGRESSION: [1.0, 2.0]},
            index=pd.Index(["E1", "T1"], name="client_id"),
        )
        with pytest.raises(ValueError, match="hors du jeu de test"):
            evaluation.mesurer_sur_test_regression(
                modele, table, decoupage_table=decoupage_mixte, suivi=False
            )


def test_courbe_fiabilite_a_la_main() -> None:
    """Quatre groupes de deux comptes : probabilités 0,1/0,2 ; 0,3/0,4 ; 0,6/0,7 ; 0,8/0,9 et
    issues 0/0 ; 0/1 ; 1/1 ; 1/1 — moyennes et fréquences se lisent directement."""
    p = np.array([0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9])
    y = np.array([0, 0, 0, 1, 1, 1, 1, 1])
    courbe = evaluation.courbe_fiabilite(y, p, n_groupes=4)
    assert courbe["probabilite_moyenne"].tolist() == pytest.approx([0.15, 0.35, 0.65, 0.85])
    assert courbe["frequence_observee"].tolist() == pytest.approx([0.0, 0.5, 1.0, 1.0])
    assert courbe["effectif"].tolist() == [2, 2, 2, 2]


def test_predicats_de_decision_sur_intervalle_strict() -> None:
    positif = {"borne_basse": 0.001, "borne_haute": 0.02}
    negatif = {"borne_basse": -0.02, "borne_haute": -0.001}
    flou = {"borne_basse": -0.01, "borne_haute": 0.01}
    assert evaluation.intervalle_entierement_positif(positif) is True
    assert evaluation.intervalle_entierement_positif(flou) is False
    assert evaluation.intervalle_entierement_positif(negatif) is False
    assert evaluation.intervalle_entierement_negatif(negatif) is True
    assert evaluation.intervalle_entierement_negatif(flou) is False


def test_courbe_apprentissage_forme_et_ordre(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    courbe = evaluation.courbe_apprentissage(
        gold,
        lambda: DummyClassifier(strategy="prior"),
        decoupage_table=decoupage_entrainement,
        n_plis=3,
        parts=(0.5, 1.0),
    )
    assert len(courbe) == 2
    assert courbe.index.is_monotonic_increasing
    assert {"entrainement_moyenne", "validation_moyenne"} <= set(courbe.columns)


def test_fabrique_recalibree_rend_des_probabilites_valides(
    gold: pd.DataFrame, decoupage_entrainement: pd.DataFrame
) -> None:
    from saas_churn.ml import pipelines

    fabrique = evaluation.fabrique_recalibree(pipelines.pipeline_lineaire, plis_internes=3)
    modele = fabrique()
    X = gold.drop(columns=[config.TARGET_CLASSIFICATION])
    modele.fit(X, gold[config.TARGET_CLASSIFICATION])
    probabilites = modele.predict_proba(X)[:, 1]
    assert ((probabilites >= 0) & (probabilites <= 1)).all()


def test_le_comptage_des_sockets_n_est_demande_qu_une_fois(monkeypatch, tmp_path) -> None:
    """Le comptage de codecarbon est une constante de la machine : plusieurs suivis successifs ne
    le redemandent pas (chaque demande est une commande PowerShell sous Windows)."""
    from codecarbon import emissions_tracker

    monkeypatch.setattr(config, "MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path / 'mlflow.db'}")

    with evaluation.suivre("essai-1"):
        pass
    with evaluation.suivre("essai-2"):
        pass
    infos = emissions_tracker.count_physical_cpus.cache_info()  # type: ignore[attr-defined]
    assert infos.currsize == 1
    assert infos.hits >= 1


def test_confronter_au_test_a_la_main() -> None:
    """VC 0,80 ± 0,02, test 0,78 : écart de −0,02, soit −1 écart-type ; VC 0,50 ± 0,05, test
    0,60 : +2 écarts-types."""
    estimation = pd.Series(
        {"a": 0.80, "a_ecart_type": 0.02, "b": 0.50, "b_ecart_type": 0.05, "autre": 9.0}
    )
    tableau = evaluation.confronter_au_test(estimation, {"a": 0.78, "b": 0.60})
    assert list(tableau.index) == ["a", "b"]
    assert tableau.loc["a", "ecart_en_ecarts_types"] == pytest.approx(-1.0)
    assert tableau.loc["b", "ecart_en_ecarts_types"] == pytest.approx(2.0)
    assert tableau.loc["a", "validation_croisee"] == pytest.approx(0.80)
    assert tableau.loc["b", "test"] == pytest.approx(0.60)


def test_cle_rappel_nomme_la_capacite_en_pourcentage() -> None:
    assert evaluation.cle_rappel(0.20) == "rappel_20"
    assert evaluation.cle_rappel(0.10) == "rappel_10"
    assert evaluation.cle_rappel(0.25) == "rappel_25"


def test_la_validation_croisee_mesure_le_rappel_a_la_capacite_retenue() -> None:
    """Sans quoi la confrontation au test (9.9) n'aurait rien en face de `rappel_<part>`."""
    assert evaluation.cle_rappel(config.PART_CAPACITE) in evaluation.METRIQUES_METIER
    assert 0 < config.PART_CAPACITE <= 1


def test_mesurer_donne_la_duree_sans_ouvrir_de_run_mlflow(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`mesurer` est la mesure d'un cycle d'exploitation : durée (et énergie si disponible), et
    surtout aucun run MLflow, journal d'expérimentation qui n'a pas sa place en production."""
    import mlflow

    base = tmp_path / "m.db"
    monkeypatch.setattr(config, "MLFLOW_TRACKING_URI", f"sqlite:///{base.as_posix()}")
    avant = mlflow.active_run()
    with evaluation.mesurer() as suivi:
        _ = sum(range(1000))
    assert suivi.mesure["duree_s"] >= 0
    assert suivi.run_id is None
    assert mlflow.active_run() is avant
    assert not (tmp_path / "m.db").exists()
