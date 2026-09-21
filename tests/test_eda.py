"""Tests saas_churn.analysis — statistiques d'exploration et figures."""

from __future__ import annotations

import matplotlib as mpl
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from saas_churn import config
from saas_churn.analysis import eda, figures


@pytest.fixture
def comptes():
    """8 comptes : A (1 churn sur 4), B (2 sur 2), secteur manquant (0 sur 2)."""
    return pd.DataFrame(
        {
            "secteur": pd.array(["A", "A", "A", "A", "B", "B", None, None], dtype="string"),
            "csat": pd.array([5, 4, 4, 3, 1, 1, None, None], dtype="Int64"),
            "churn": [1, 0, 0, 0, 1, 1, 0, 0],
        }
    )


def test_intervalle_wilson_valeur_de_reference():
    # 5 succès sur 10 : intervalle de Wilson connu (0,2366 ; 0,7634)
    bas, haut = eda.intervalle_wilson(5, 10)
    assert bas == pytest.approx(0.2366, abs=1e-4)
    assert haut == pytest.approx(0.7634, abs=1e-4)


def test_taux_par_groupe_avec_groupe_manquant(comptes):
    stats = eda.taux_par_groupe(comptes, "secteur")
    assert stats.loc["A", "effectif"] == 4
    assert stats.loc["A", "taux"] == pytest.approx(0.25)
    assert stats.loc["B", "taux"] == pytest.approx(1.0)
    assert stats.loc[eda.MANQUANT, "churns"] == 0
    assert (stats["ic_bas"] <= stats["taux"]).all() and (stats["taux"] <= stats["ic_haut"]).all()


def test_holm_exemple_calcule_a_la_main():
    # triées : 0,01 ×3 = 0,03 ; 0,03 ×2 = 0,06 ; 0,04 ×1 = 0,04 → maximum cumulé 0,03 ; 0,06 ; 0,06
    assert eda.ajuster_holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_holm_plafonne_a_un():
    assert eda.ajuster_holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])


def test_lien_manquants_cible(comptes):
    tableau = eda.lien_manquants_cible(comptes, ["csat", "secteur"])
    ligne = tableau.loc["csat"]
    assert ligne["manquants"] == 2
    assert ligne["taux_si_manquant"] == pytest.approx(0.0)
    assert ligne["taux_si_renseigne"] == pytest.approx(0.5)
    assert ligne["ecart"] == pytest.approx(-0.5)
    assert 0 <= ligne["p_valeur"] <= ligne["p_valeur_holm"] <= 1


def test_lien_manquants_colonne_sans_manquant_rejetee(comptes):
    with pytest.raises(ValueError, match="aucune valeur manquante"):
        eda.lien_manquants_cible(comptes, ["churn"])


def test_v_de_cramer_bornes():
    lien_total = pd.DataFrame({"x": ["a", "b"] * 50, "churn": [1, 0] * 50})
    aucun_lien = pd.DataFrame({"x": ["a", "a", "b", "b"] * 25, "churn": [1, 0, 1, 0] * 25})
    assert eda.v_de_cramer(lien_total, "x") == pytest.approx(1.0)
    assert eda.v_de_cramer(aucun_lien, "x") == pytest.approx(0.0)


def test_auc_univariee_sens_et_lignes_manquantes():
    df = pd.DataFrame(
        {
            "hausse": pd.array([1, 2, 3, 4, None], dtype="Int64"),
            "baisse": [4.0, 3.0, 2.0, 1.0, 0.0],
            "churn": [0, 0, 1, 1, 1],
        }
    )
    assert eda.auc_univariee(df, "hausse") == (pytest.approx(1.0), "élevées")
    auc, sens = eda.auc_univariee(df, "baisse")
    assert auc == pytest.approx(1.0) and sens == "faibles"


def test_classements_tries(comptes):
    assert list(eda.classer_auc(comptes, ["csat"]).columns[:2]) == [
        "auc",
        "valeurs associées au churn",
    ]
    cramer = eda.classer_cramer(comptes.assign(bruit=["x", "y"] * 4), ["bruit", "secteur"])
    assert cramer.index[0] == "secteur"
    assert cramer["v_de_cramer"].is_monotonic_decreasing
    assert ((cramer["p_valeur"] >= 0) & (cramer["p_valeur"] <= cramer["p_valeur_holm"])).all()
    assert cramer.at["secteur", "modalités"] == 3  # A, B et (manquant)


def test_k_anonymat_manquant_compte_comme_modalite(comptes):
    resultat = eda.k_anonymat(comptes.assign(pays=["FR"] * 7 + ["DE"]), ["secteur", "pays"])
    # groupes : (A, FR) ×4, (B, FR) ×2, (manquant, FR) ×1, (manquant, DE) ×1
    assert resultat["k"] == 1
    assert resultat["combinaisons"] == 4
    assert resultat["comptes_uniques"] == 2
    assert resultat["part_comptes_uniques"] == pytest.approx(0.25)


def test_tracer_taux_par_groupe(comptes):
    ax = Figure().subplots()
    figures.tracer_taux_par_groupe(ax, eda.taux_par_groupe(comptes, "secteur"), 0.375, "Secteur")
    points = ax.containers[0].lines[0]  # ligne de données de l'errorbar
    assert len(points.get_xdata()) == 3
    assert [t.get_text() for t in ax.get_yticklabels()] == ["A", "B", eda.MANQUANT]


def test_tracer_taux_ordonne(comptes):
    ax = Figure().subplots()
    stats = eda.taux_par_groupe(comptes.assign(mois=[1, 1, 2, 2, 3, 3, 4, 4]), "mois")
    figures.tracer_taux_ordonne(ax, stats, 0.375, "Ancienneté", "mois")
    points = ax.containers[0].lines[0]
    assert list(points.get_xdata()) == [1.0, 2.0, 3.0, 4.0]
    assert ax.get_xlabel() == "mois"


def test_tracer_correlations():
    fig = Figure()
    ax = fig.subplots()
    correlations = pd.DataFrame([[1.0, -0.5], [-0.5, 1.0]], index=["a", "b"], columns=["a", "b"])
    figures.tracer_correlations(fig, ax, correlations, "Corrélations")
    assert ax.images[0].get_clim() == (-1, 1)  # échelle fixe, deux cartes comparables
    assert [t.get_text() for t in ax.get_xticklabels()] == ["a", "b"]


def test_enregistrer_figure(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FIGURES_DIR", tmp_path)
    fig = Figure()
    fig.subplots().plot(np.arange(3))
    chemin = figures.enregistrer_figure(fig, "essai")
    assert chemin == tmp_path / "essai.png"
    assert chemin.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_appliquer_style():
    with mpl.rc_context():
        figures.appliquer_style()
        assert mpl.rcParams["axes.facecolor"] == figures.FOND
