"""Tests saas_churn.ml.impacts — mesure des impacts (12), calculés à la main."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from saas_churn.ml import impacts

# 10 comptes. Résilient : idx0 à idx3. Scores décroissants : idx0 (0,9), idx4 (0,85), idx1 (0,8)...
# À 30 % du lot, 3 comptes contactés : idx0, idx4, idx1.
#   captées : idx0, idx1 ; manquées : idx2, idx3 ; fausse alerte : idx4 ; autres : vrais négatifs.
Y = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
SCORE = np.array([0.9, 0.8, 0.3, 0.2, 0.85, 0.7, 0.1, 0.15, 0.05, 0.4])
# MRR des résiliations : 100, 200, 300, manquant. MRR à risque connu : 600 (3 résiliations sur 4).
MRR = np.array([100, 200, 300, np.nan, 50, 50, 50, 50, 50, 50])
PART = 0.3


def test_signales_par_rang_le_lot_entier() -> None:
    signales = impacts.signales_par_rang(SCORE, PART)
    assert signales.sum() == 3
    assert list(np.flatnonzero(signales)) == [0, 1, 4]


def test_signales_par_rang_departage_les_ex_aequo_par_ordre_des_lignes() -> None:
    assert list(np.flatnonzero(impacts.signales_par_rang(np.ones(10), PART))) == [0, 1, 2]


def test_couverture_mrr() -> None:
    couverture = impacts.couverture_mrr(Y, MRR)
    assert couverture["resiliations"] == 4
    assert couverture["resiliations_mrr_connu"] == 3
    assert couverture["part_mrr_connu"] == pytest.approx(0.75)
    assert couverture["mrr_a_risque"] == pytest.approx(600)


def test_a_effort_egal() -> None:
    resultat = impacts.a_effort_egal(Y, {"modele": SCORE, "constant": np.ones(10)}, MRR, PART)
    assert resultat.loc["modele", "contactes"] == pytest.approx(3)
    # modèle : 2 résiliations captées sur 4 ; MRR capté 100 + 200 = 300 sur 600
    assert resultat.loc["modele", "resiliations_captees"] == pytest.approx(2)
    assert resultat.loc["modele", "part_resiliations"] == pytest.approx(0.5)
    assert resultat.loc["modele", "mrr_capte"] == pytest.approx(300)
    assert resultat.loc["modele", "part_mrr"] == pytest.approx(0.5)
    # score constant : les ex æquo comptent au prorata, donc exactement la part contactée
    assert resultat.loc["constant", "part_resiliations"] == pytest.approx(PART)
    assert resultat.loc["constant", "part_mrr"] == pytest.approx(PART)
    # hasard : espérance exacte, 30 % de 4 résiliations et de 600 €
    assert resultat.loc["hasard", "resiliations_captees"] == pytest.approx(1.2)
    assert resultat.loc["hasard", "mrr_capte"] == pytest.approx(180)
    # optimum : 3 contacts, tous des résiliations, et les trois MRR connus (100 + 200 + 300)
    assert resultat.loc["optimum", "resiliations_captees"] == pytest.approx(3)
    assert resultat.loc["optimum", "mrr_capte"] == pytest.approx(600)
    assert resultat.loc["optimum", "part_mrr"] == pytest.approx(1.0)


def test_sous_hypothese() -> None:
    resultat = impacts.sous_hypothese(2, 300, [0.1, 0.5])
    assert resultat["comptes_sauves"].tolist() == pytest.approx([0.2, 1.0])
    assert resultat["mrr_sauve"].tolist() == pytest.approx([30, 150])
    assert resultat["arr_sauve"].tolist() == pytest.approx([360, 1800])


def test_ecarts_par_segment_coupure_sur_le_lot_entier() -> None:
    table = pd.DataFrame({"seg": ["a"] * 5 + ["b"] * 5})
    ecarts = impacts.ecarts_par_segment(table, Y, SCORE, "seg", PART)
    # les trois comptes contactés (idx0, idx1, idx4) sont dans « a » ; « b » n'en a aucun,
    # même si la coupure de rang appliquée à « b » seul en aurait contacté un
    assert ecarts.loc["a", "signales"] == 3
    assert ecarts.loc["b", "signales"] == 0
    assert ecarts.loc["a", "effectif"] == 5
    assert ecarts.loc["a", "resiliations"] == 4
    assert ecarts.loc["a", "captees"] == 2
    assert ecarts.loc["a", "rappel"] == pytest.approx(2 / 4)
    assert ecarts.loc["a", "precision"] == pytest.approx(2 / 3)
    assert ecarts.loc["a", "part_signales"] == pytest.approx(3 / 5)
    assert ecarts.loc["a", "taux_resiliation"] == pytest.approx(4 / 5)
    assert ecarts.loc["a", "score_moyen"] == pytest.approx((0.9 + 0.8 + 0.3 + 0.2 + 0.85) / 5)
    # « b » n'a ni résiliation ni compte contacté : rappel et précision indéfinis, jamais 0
    assert np.isnan(ecarts.loc["b", "rappel"])
    assert np.isnan(ecarts.loc["b", "precision"])
    assert ecarts.loc["a", "rappel_ic_bas"] < 0.5 < ecarts.loc["a", "rappel_ic_haut"]


def test_ecarts_par_segment_valeur_manquante_modalite_a_part() -> None:
    table = pd.DataFrame({"seg": pd.array(["a", None, "a", None, "a"] * 2, dtype="string")})
    ecarts = impacts.ecarts_par_segment(table, Y, SCORE, "seg", PART)
    assert set(ecarts.index) == {"a", "(manquant)"}
    assert ecarts["effectif"].sum() == 10


def test_tester_ecarts_de_rappel_sans_ecart() -> None:
    table = pd.DataFrame({"seg": ["x", "y"] * 5})
    ecarts = {"seg": impacts.ecarts_par_segment(table, Y, SCORE, "seg", PART)}
    # x : idx0 (captée), idx2 (manquée) ; y : idx1 (captée), idx3 (manquée) -> rappel de 0,5 partout
    resultat = impacts.tester_ecarts_de_rappel(ecarts)
    assert resultat["rappel"].tolist() == pytest.approx([0.5, 0.5])
    assert resultat["ecart_points"].tolist() == pytest.approx([0.0, 0.0])
    assert resultat["p_valeur"].tolist() == pytest.approx([1.0, 1.0])
    assert not resultat["etabli"].any()


def test_tester_ecarts_de_rappel_ecart_etabli_et_holm_sur_toutes_les_modalites() -> None:
    # 80 résiliations : les 40 du segment A sont toutes captées, les 40 de B toutes manquées
    y = np.ones(80, dtype=int)
    score = np.r_[np.linspace(0.9, 0.8, 40), np.linspace(0.1, 0.2, 40)]
    table = pd.DataFrame({"seg": ["A"] * 40 + ["B"] * 40})
    ecarts = {"seg": impacts.ecarts_par_segment(table, y, score, "seg", 0.5)}
    resultat = impacts.tester_ecarts_de_rappel(ecarts)
    assert resultat.loc[("seg", "A"), "rappel"] == pytest.approx(1.0)
    assert resultat.loc[("seg", "A"), "ecart_points"] == pytest.approx(100.0)
    assert resultat.loc[("seg", "B"), "ecart_points"] == pytest.approx(-100.0)
    assert resultat["etabli"].all()
    # Holm : le plus petit des deux p est multiplié par 2 (nombre de tests)
    p = resultat["p_valeur"].min()
    assert resultat["p_valeur_holm"].min() == pytest.approx(2 * p)


def test_groupes_d_erreurs() -> None:
    etiquettes = impacts.groupes_d_erreurs(Y, SCORE, PART)
    assert list(etiquettes[[0, 1]]) == [impacts.CAPTEE] * 2
    assert list(etiquettes[[2, 3]]) == [impacts.MANQUEE] * 2
    assert etiquettes[4] == impacts.FAUSSE_ALERTE
    assert list(etiquettes[5:]) == [impacts.VRAI_NEGATIF] * 5
    # aucune résiliation n'est absente des groupes : 4 résiliations = 2 captées + 2 manquées
    assert (etiquettes == impacts.CAPTEE).sum() + (etiquettes == impacts.MANQUEE).sum() == Y.sum()


def test_comparer_deux_groupes() -> None:
    table = pd.DataFrame({"v": [10, 20, 30, 40, 5, 6, 7, 8, 9, 10]})
    etiquettes = impacts.groupes_d_erreurs(Y, SCORE, PART)
    resultat = impacts.comparer_deux_groupes(
        table, etiquettes, impacts.MANQUEE, impacts.CAPTEE, ["v"]
    )
    assert resultat.loc["v", "mediane_manquee"] == pytest.approx(35)  # [30, 40]
    assert resultat.loc["v", "mediane_captee"] == pytest.approx(15)  # [10, 20]
    assert resultat.loc["v", "auc_a_sur_b"] == pytest.approx(1.0)  # toute valeur manquée > captée
    assert resultat.loc["v", "n_a"] == 2


def test_comparer_deux_groupes_ignore_les_valeurs_manquantes() -> None:
    table = pd.DataFrame({"v": [10, np.nan, 30, 40, 5, 6, 7, 8, 9, 10]})
    etiquettes = impacts.groupes_d_erreurs(Y, SCORE, PART)
    resultat = impacts.comparer_deux_groupes(
        table, etiquettes, impacts.MANQUEE, impacts.CAPTEE, ["v"]
    )
    assert resultat.loc["v", "n_b"] == 1  # captées : idx0 seulement, idx1 est manquant
    assert resultat.loc["v", "mediane_captee"] == pytest.approx(10)


def test_part_avec_evenement() -> None:
    # retards : captées idx0 = 0, idx1 = 1 ; manquées idx2 = 2, idx3 = 0
    table = pd.DataFrame({"r": [0, 1, 2, 0, 0, 0, 0, 0, 0, 0]})
    etiquettes = impacts.groupes_d_erreurs(Y, SCORE, PART)
    parts, p_valeur = impacts.part_avec_evenement(
        table, etiquettes, impacts.MANQUEE, impacts.CAPTEE, "r"
    )
    assert parts.loc[impacts.MANQUEE, "concernes"] == 1
    assert parts.loc[impacts.CAPTEE, "concernes"] == 1
    assert parts.loc[impacts.MANQUEE, "part"] == pytest.approx(0.5)
    assert p_valeur == pytest.approx(1.0)  # [[1, 1], [1, 1]]


def test_bootstrap_deterministe_a_graine_fixee() -> None:
    y = np.array([0] * 20 + [1] * 20)
    score = y * 0.5 + np.arange(40) * 0.001
    premier = impacts.intervalles_bootstrap(y, score, part=0.5, n_tirages=100, graine=7)
    second = impacts.intervalles_bootstrap(y, score, part=0.5, n_tirages=100, graine=7)
    pd.testing.assert_frame_equal(premier, second)
    autre = impacts.intervalles_bootstrap(y, score, part=0.5, n_tirages=100, graine=8)
    assert not premier.equals(autre)


def test_bootstrap_separation_parfaite_et_regle_de_rang_reappliquee() -> None:
    # séparation parfaite : AUC et précision moyenne valent 1 dans chacun des tirages
    y = np.array([0] * 20 + [1] * 20)
    score = y * 0.5 + np.arange(40) * 0.001
    resultat = impacts.intervalles_bootstrap(y, score, part=0.5, n_tirages=100, graine=7)
    assert list(resultat.index) == ["precision_moyenne", "auc_roc", "rappel_50"]
    for metrique in ("precision_moyenne", "auc_roc"):
        assert resultat.loc[metrique, ["valeur", "ic_bas", "ic_haut"]].tolist() == pytest.approx(
            [1.0, 1.0, 1.0]
        )
    # rappel à 50 % : 20 résiliations sur 40 comptes, les 20 mieux classés les captent toutes
    assert resultat.loc["rappel_50", "valeur"] == pytest.approx(1.0)
    # mais dans un tirage à plus de 20 résiliations, la coupure de rang (20 comptes) n'en capte
    # qu'une partie : l'intervalle est donc borné en dessous de 1, ce qu'un score figé cacherait
    assert resultat.loc["rappel_50", "ic_bas"] < 1.0
    assert resultat.loc["rappel_50", "ic_haut"] == pytest.approx(1.0)


def test_bootstrap_contient_la_valeur_mesuree() -> None:
    generateur = np.random.default_rng(0)
    y = generateur.integers(0, 2, 200)
    score = y * 0.3 + generateur.random(200)
    resultat = impacts.intervalles_bootstrap(y, score, n_tirages=200, graine=1)
    valeur = resultat["valeur"]
    dedans = (resultat["ic_bas"] <= valeur) & (valeur <= resultat["ic_haut"])
    assert dedans.all()


def test_bootstrap_regression() -> None:
    observe = np.arange(1.0, 41.0)
    resultat = impacts.intervalles_bootstrap_regression(observe, observe, n_tirages=50, graine=3)
    assert resultat.loc["rmse", ["valeur", "ic_bas", "ic_haut"]].tolist() == pytest.approx([0] * 3)
    assert resultat.loc["r2", ["valeur", "ic_bas", "ic_haut"]].tolist() == pytest.approx([1] * 3)


def test_ecarts_de_rappel_sans_test_statistique() -> None:
    y = np.ones(80, dtype=int)
    score = np.r_[np.linspace(0.9, 0.8, 40), np.linspace(0.1, 0.2, 40)]
    table = pd.DataFrame({"seg": ["A"] * 40 + ["B"] * 40})
    ecarts = impacts.ecarts_de_rappel(
        {"seg": impacts.ecarts_par_segment(table, y, score, "seg", 0.5)}
    )
    assert "p_valeur" not in ecarts.columns
    assert ecarts.loc[("seg", "A"), "captees_hors"] == 0
    assert ecarts.loc[("seg", "B"), "rappel_hors"] == pytest.approx(1.0)


def test_concordance_des_ecarts() -> None:
    tests = pd.DataFrame(
        {"ecart_points": [10.0, -5.0, 2.0], "etabli": [True, False, False]},
        index=pd.MultiIndex.from_tuples([("v", "a"), ("v", "b"), ("v", "c")]),
    )
    ecarts_test = pd.DataFrame(
        {"ecart_points": [4.0, 3.0], "resiliations": [30, 20]},
        index=pd.MultiIndex.from_tuples([("v", "a"), ("v", "b")]),
    )
    resultat = impacts.concordance_des_ecarts(tests, ecarts_test)
    assert list(resultat.index) == [("v", "a"), ("v", "b")]  # « c » absente du test : écartée
    assert resultat["meme_sens"].tolist() == [True, False]  # +10 et +4 ; −5 et +3


def test_confronter_a_l_estimation() -> None:
    intervalles = pd.DataFrame(
        {"valeur": [0.5, 0.9], "ic_bas": [0.4, 0.85], "ic_haut": [0.6, 0.95]},
        index=["a", "b"],
    )
    resultat = impacts.confronter_a_l_estimation(intervalles, pd.Series({"a": 0.55, "b": 0.8}))
    assert resultat["validation_croisee"].tolist() == [0.55, 0.8]
    assert resultat["dans_l_intervalle"].tolist() == [True, False]
