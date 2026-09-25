"""Tests saas_churn.ml.explain — permutation, coefficients, SHAP, sur données synthétiques."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from saas_churn.data.decoupage import ENTRAINEMENT
from saas_churn.ml import explain, pipelines


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    """400 comptes : `x1` détermine la cible, `x2` est du bruit, `cat` est une catégorielle."""
    rng = np.random.default_rng(0)
    n = 400
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    cat = rng.choice(["a", "b", "c"], size=n)
    probabilite = 1 / (1 + np.exp(-3 * x1))
    churn = (rng.uniform(size=n) < probabilite).astype(int)
    return pd.DataFrame(
        {
            "x1": x1,
            "x2": x2,
            "cat": pd.array(cat, dtype="string"),
            "churn": churn,
        },
        index=pd.Index([f"C{i:04d}" for i in range(n)], name="client_id"),
    )


@pytest.fixture(scope="module")
def decoupage_synthetique(table: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "client_id": pd.array(list(table.index), dtype="string"),
            "jeu": [ENTRAINEMENT] * len(table),
        }
    )


@pytest.fixture(scope="module")
def modele_ajuste(table: pd.DataFrame):  # type: ignore[no-untyped-def]
    modele = pipelines.pipeline_lineaire()
    modele.fit(table.drop(columns=["churn"]), table["churn"])
    return modele


def test_colonnes_encodees_couvre_toute_la_matrice_et_regroupe_par_variable(
    table: pd.DataFrame, modele_ajuste
) -> None:  # type: ignore[no-untyped-def]
    noms, origines = explain.colonnes_encodees(modele_ajuste)
    largeur = modele_ajuste[:-1].transform(table.drop(columns=["churn"])).shape[1]
    assert len(noms) == len(origines) == largeur
    assert origines.count("cat") == 3
    assert origines.count("x1") == 1
    assert "cat = a" in noms


def test_coefficients_par_ajustement_forme_et_signe(
    table: pd.DataFrame, decoupage_synthetique: pd.DataFrame
) -> None:
    coefficients = explain.coefficients_par_ajustement(
        table,
        pipelines.pipeline_lineaire,
        decoupage_table=decoupage_synthetique,
        n_plis=4,
        n_repetitions=2,
    )
    assert coefficients.shape[0] == 4 * 2
    assert "x1" in coefficients.columns
    assert (coefficients["x1"] > 0).all()


def test_importance_permutation_distingue_le_determinant_du_bruit(
    table: pd.DataFrame, decoupage_synthetique: pd.DataFrame
) -> None:
    detail = explain.importance_permutation(
        table,
        pipelines.pipeline_lineaire,
        decoupage_table=decoupage_synthetique,
        n_plis=4,
        n_repetitions=1,
        n_permutations=3,
    )
    assert set(detail["variable"]) == {"x1", "x2", "cat"}
    resume = explain.resumer_importance(detail, n_plis=4)
    assert resume.index[0] == "x1"
    assert resume.loc["x1", "moyenne"] > 0.1
    assert abs(resume.loc["x2", "moyenne"]) < 0.05
    assert bool(resume.loc["x1", "departage"]) is True


def test_contributions_shap_sont_additives(table: pd.DataFrame, modele_ajuste) -> None:  # type: ignore[no-untyped-def]
    """`base + somme des contributions = decision_function` : la décomposition est exacte."""
    X = table.drop(columns=["churn"])
    contributions, base = explain.contributions_shap(modele_ajuste, X, X.head(50))
    somme = base + contributions.sum(axis=1).to_numpy()
    assert somme == pytest.approx(modele_ajuste.decision_function(X.head(50)), abs=1e-9)


def test_contributions_shap_regroupe_les_indicatrices_par_variable(
    table: pd.DataFrame, modele_ajuste
) -> None:  # type: ignore[no-untyped-def]
    X = table.drop(columns=["churn"])
    contributions, _ = explain.contributions_shap(modele_ajuste, X, X.head(10))
    assert set(contributions.columns) == {"x1", "x2", "cat"}
    assert list(contributions.index) == list(X.head(10).index)


def test_contributions_compte_rend_valeur_brute_et_contribution(
    table: pd.DataFrame, modele_ajuste
) -> None:  # type: ignore[no-untyped-def]
    X = table.drop(columns=["churn"])
    contributions, _ = explain.contributions_shap(modele_ajuste, X, X.head(5))
    compte = X.index[0]
    resume = explain.contributions_compte(contributions, X, compte, n=2)
    assert list(resume.columns) == ["valeur", "contribution"]
    assert len(resume) == 2
    assert resume.index[0] == contributions.loc[compte].abs().idxmax()
    assert resume.loc[resume.index[0], "valeur"] == X.loc[compte, resume.index[0]]


def test_importance_globale_est_triee(table: pd.DataFrame, modele_ajuste) -> None:  # type: ignore[no-untyped-def]
    X = table.drop(columns=["churn"])
    contributions, _ = explain.contributions_shap(modele_ajuste, X, X.head(100))
    globale = explain.importance_globale(contributions)
    assert globale.index[0] == "x1"
    assert globale.is_monotonic_decreasing


# --- Aides de décision (R1, R3) et comptes illustratifs (9.7) ------------------------------------


def test_leurres_demontres_intervalle_contenant_zero_ou_negatif() -> None:
    resume = pd.DataFrame(
        {"borne_basse": [0.01, -0.002, -0.004, 0.0]},
        index=["signal", "leurre_flou", "leurre_negatif", "leurre_a_zero"],
    )
    demontres = explain.leurres_demontres(resume, candidats=list(resume.index))
    assert demontres == ["leurre_flou", "leurre_negatif", "leurre_a_zero"]


def test_leurres_presumes_sont_les_cinq_de_7_5() -> None:
    assert set(explain.LEURRES_PRESUMES) == {
        "pays",
        "code_datacenter",
        "couleur_theme_interface",
        "groupe_experimentation",
        "jour_souscription",
    }


def test_signes_instables_a_la_main() -> None:
    """`a` change de signe ; `b` reste positif ; `c` est nul aux ajustements où il n'est pas
    positif — un zéro ne compte ni pour l'un ni pour l'autre signe."""
    coefficients = pd.DataFrame(
        {"a": [1.0, -1.0, 1.0, 1.0], "b": [0.5, 0.6, 0.5, 0.6], "c": [0.0, 0.1, 0.0, 0.1]}
    )
    resume = explain.signes_instables(coefficients, n=3)
    assert bool(resume.loc["a", "instable"]) is True
    assert bool(resume.loc["b", "instable"]) is False
    assert bool(resume.loc["c", "instable"]) is False
    assert resume.loc["a", "positifs"] == 3
    assert resume.loc["a", "negatifs"] == 1
    assert list(resume.index) == ["a", "b", "c"]


def test_variables_a_coefficient_nul_exige_toutes_les_colonnes_nulles(
    table: pd.DataFrame,
) -> None:
    """`x2` est du bruit : une pénalité L1 forte le ramène à zéro, `x1` non ; la catégorielle
    n'est listée que si ses trois indicatrices sont nulles."""
    modele = pipelines.pipeline_lineaire()
    modele.set_params(modele__C=0.02, modele__l1_ratio=1.0, modele__solver="saga",
                      modele__max_iter=5000)
    modele.fit(table.drop(columns=["churn"]), table["churn"])
    nuls = explain.variables_a_coefficient_nul(modele)
    assert "x1" not in nuls
    assert "x2" in nuls


def test_comptes_illustratifs_regle_d_avance() -> None:
    scores = pd.Series([0.9, 0.2, 0.55, 0.05], index=["haut", "moyen", "proche", "bas"])
    comptes = explain.comptes_illustratifs(scores, seuil=0.5)
    assert comptes == {
        "score le plus haut": "haut",
        "au plus près du seuil": "proche",
        "score le plus bas": "bas",
    }


def test_ecart_additivite_est_du_bruit_d_arrondi(table: pd.DataFrame, modele_ajuste) -> None:  # type: ignore[no-untyped-def]
    X = table.drop(columns=["churn"])
    contributions, base = explain.contributions_shap(modele_ajuste, X, X.head(30))
    assert explain.ecart_additivite(modele_ajuste, contributions, base, X.head(30)) < 1e-9


def test_contributions_depuis_reference_egalent_shap(table: pd.DataFrame, modele_ajuste) -> None:  # type: ignore[no-untyped-def]
    """Avec la seule moyenne de la population de référence, on retrouve les contributions SHAP
    calculées avec toute la population — et la même valeur de base (10.4)."""
    X = table.drop(columns=["churn"])
    shap_valeurs, shap_base = explain.contributions_shap(modele_ajuste, X, X.head(60))
    moyenne = explain.moyenne_transformee(modele_ajuste, X)
    valeurs, base = explain.contributions_depuis_reference(modele_ajuste, moyenne, X.head(60))
    assert list(valeurs.columns) == list(shap_valeurs.columns)
    assert np.abs(valeurs.to_numpy() - shap_valeurs.to_numpy()).max() < 1e-10
    assert base == pytest.approx(shap_base, abs=1e-10)


def test_contributions_depuis_reference_avec_une_colonne_exclue(table: pd.DataFrame) -> None:
    """L'étape d'exclusion des leurres est traversée : la colonne exclue n'a aucune contribution,
    et l'égalité avec SHAP tient toujours."""
    X = table.drop(columns=["churn"])
    modele = pipelines.pipeline_lineaire(exclure=["x2"]).fit(X, table["churn"])
    shap_valeurs, _ = explain.contributions_shap(modele, X, X.head(30))
    moyenne = explain.moyenne_transformee(modele, X)
    valeurs, _ = explain.contributions_depuis_reference(modele, moyenne, X.head(30))
    assert "x2" not in valeurs.columns
    assert np.abs(valeurs.to_numpy() - shap_valeurs.to_numpy()).max() < 1e-10
