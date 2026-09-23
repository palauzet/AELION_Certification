"""Tests saas_churn.ml.seuil — matrice de confusion et choix du seuil, à la main."""

from __future__ import annotations

import numpy as np
import pytest

from saas_churn.ml import seuil

# 10 comptes, 4 résiliations (prévalence 0,4). Scores triés (asc) :
# idx0..9 -> 0.1 0.2 0.3 0.35 0.4 0.5 0.6 0.7 0.8 0.9
Y_TRUE = np.array([0, 0, 0, 0, 0, 0, 1, 1, 1, 1])
Y_SCORE = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.35, 0.7, 0.8, 0.9])
# Au seuil 0,5 : signalés = idx4,5,7,8,9 (score >= 0,5) -> 5 comptes
# TP = idx7,8,9 (3) ; FP = idx4,5 (2) ; FN = idx6 (1) ; TN = idx0,1,2,3 (4)


def test_matrice_confusion_au_seuil() -> None:
    matrice = seuil.matrice_confusion(Y_TRUE, Y_SCORE, seuil=0.5)
    assert matrice.loc["observé : reste", "signalé : non"] == 4
    assert matrice.loc["observé : reste", "signalé : oui"] == 2
    assert matrice.loc["observé : résilie", "signalé : non"] == 1
    assert matrice.loc["observé : résilie", "signalé : oui"] == 3


def test_indicateurs_au_seuil() -> None:
    indicateurs = seuil.indicateurs_au_seuil(Y_TRUE, Y_SCORE, seuil=0.5)
    assert indicateurs["part_signalee"] == pytest.approx(0.5)
    assert indicateurs["rappel"] == pytest.approx(3 / 4)
    assert indicateurs["precision"] == pytest.approx(3 / 5)
    assert indicateurs["faux_negatifs"] == 1
    assert indicateurs["faux_positifs"] == 2


def test_seuil_pour_capacite_scores_distincts() -> None:
    seuil_50pct = seuil.seuil_pour_capacite(Y_SCORE, part=0.5)
    assert seuil_50pct == pytest.approx(0.45)
    indicateurs = seuil.indicateurs_au_seuil(Y_TRUE, Y_SCORE, seuil=seuil_50pct)
    assert indicateurs["part_signalee"] == pytest.approx(0.5)


def test_seuil_pour_capacite_avec_ex_aequo_depasse_la_part_demandee() -> None:
    """Quatre comptes partagent le score 0,5 : viser 30 % en signale 60 %, pas 30 %."""
    scores = np.array([0.1, 0.1, 0.1, 0.1, 0.5, 0.5, 0.5, 0.5, 0.9, 0.9])
    seuil_calcule = seuil.seuil_pour_capacite(scores, part=0.3)
    assert seuil_calcule == pytest.approx(0.5)
    part_reelle = float((scores >= seuil_calcule).mean())
    assert part_reelle == pytest.approx(0.6)
    assert part_reelle > 0.3


def test_cout_attendu_sur_deux_seuils() -> None:
    couts = seuil.cout_attendu(Y_TRUE, Y_SCORE, seuils=np.array([0.5]), ratio=1.0)
    assert couts.loc[0.5] == pytest.approx((2 + 1 * 1) / 10)

    couts_ratio_3 = seuil.cout_attendu(Y_TRUE, Y_SCORE, seuils=np.array([0.5]), ratio=3.0)
    assert couts_ratio_3.loc[0.5] == pytest.approx((2 + 3 * 1) / 10)


def test_seuil_cout_minimal_separation_parfaite() -> None:
    y_true = np.array([0, 0, 1, 1])
    y_score = np.array([0.1, 0.4, 0.6, 0.9])
    seuils = np.array([0.2, 0.5, 0.8])
    resultat = seuil.seuil_cout_minimal(y_true, y_score, ratio=1.0, seuils=seuils)
    assert resultat == pytest.approx(0.5)


@pytest.mark.parametrize("ratio", [1.0, 2.0, 3.0, 5.0, 10.0])
def test_ratio_implicite_est_l_inverse_de_seuil_theorique(ratio: float) -> None:
    assert seuil.ratio_implicite(seuil.seuil_theorique(ratio)) == pytest.approx(ratio)


def test_seuil_theorique_valeurs_connues() -> None:
    assert seuil.seuil_theorique(1.0) == pytest.approx(0.5)
    assert seuil.seuil_theorique(3.0) == pytest.approx(0.25)


def test_ratio_implicite_valeurs_connues() -> None:
    assert seuil.ratio_implicite(0.5) == pytest.approx(1.0)
    assert seuil.ratio_implicite(0.25) == pytest.approx(3.0)
