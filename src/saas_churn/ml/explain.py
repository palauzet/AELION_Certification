"""Lecture explicable du modèle : coefficients, importance par permutation, SHAP — C5.

Trois outils, trois questions distinctes (9.4, 9.6, 9.7) :

- les **coefficients** de la régression logistique disent comment le score dépend de chaque
  colonne ; leur stabilité d'un ajustement à l'autre dit si cette lecture est fiable ;
- l'**importance par permutation** répond à « que perd le modèle si cette variable n'apporte plus
  rien ? » — c'est elle qui *démontre* qu'une variable est un leurre (4.9) ;
- **SHAP** décompose le score d'**un** compte en contributions par variable — c'est lui qui tient
  l'engagement d'explicabilité individuelle envers les CSM (4.10).

Tout est calculé au niveau des **variables brutes** : une variable catégorielle éclatée en
indicatrices est permutée d'un bloc, et ses contributions SHAP sont additionnées, faute de quoi
chaque indicatrice paraîtrait faible et la variable entière semblerait n'avoir aucune importance
(la difficulté annoncée en 7.4).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd
import shap
from sklearn.base import BaseEstimator
from sklearn.inspection import permutation_importance
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from saas_churn import config
from saas_churn.data import decoupage as decoupage_module
from saas_churn.ml import evaluation

# Les cinq leurres présumés (7.5) : variables sans lien détectable avec la résiliation. Ils restent
# en gold ; c'est ici, par la permutation (4.9), qu'on démontre ou non qu'ils n'apportent rien.
LEURRES_PRESUMES = (
    "pays",
    "code_datacenter",
    "couleur_theme_interface",
    "groupe_experimentation",
    "jour_souscription",
)


def leurres_demontres(
    resume: pd.DataFrame, candidats: Sequence[str] = LEURRES_PRESUMES
) -> list[str]:
    """Candidats dont l'importance par permutation n'est pas strictement positive (R3).

    Un leurre est **démontré** si l'intervalle corrigé de sa perte de précision moyenne contient
    zéro ou reste entièrement négatif : permuter la variable ne coûte rien de mesurable. Seuls les
    candidats présumés sont examinés — une variable faible mais non présumée n'est pas écartée,
    car des variables corrélées se partagent le mérite (6.6) et une faible importance ne prouve
    alors rien.
    """
    return [v for v in candidats if not resume.loc[v, "borne_basse"] > 0]


def signes_instables(coefficients: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Les `n` colonnes de plus fort coefficient moyen (en valeur absolue), et la stabilité de leur
    signe d'un ajustement à l'autre (R1).

    `instable` : le coefficient est strictement positif à certains ajustements et strictement
    négatif à d'autres. Un coefficient nul (L1, elastic-net) ne compte pour aucun des deux signes.
    """
    colonnes = coefficients.abs().mean().sort_values(ascending=False).index[:n]
    lignes = {}
    for colonne in colonnes:
        valeurs = coefficients[colonne]
        positifs = int((valeurs > 0).sum())
        negatifs = int((valeurs < 0).sum())
        lignes[colonne] = {
            "moyenne": float(valeurs.mean()),
            "minimum": float(valeurs.min()),
            "maximum": float(valeurs.max()),
            "positifs": positifs,
            "negatifs": negatifs,
            "instable": positifs > 0 and negatifs > 0,
        }
    return pd.DataFrame(lignes).T


def variables_a_coefficient_nul(modele_ajuste: Pipeline) -> list[str]:
    """Variables brutes dont **toutes** les colonnes encodées ont un coefficient nul (L1)."""
    noms, origines = colonnes_encodees(modele_ajuste)
    coefficients = modele_ajuste.named_steps["modele"].coef_[0]
    par_variable = pd.Series(coefficients == 0, index=origines).groupby(level=0, sort=False).all()
    return [str(v) for v in par_variable[par_variable].index]


def comptes_illustratifs(scores: pd.Series, seuil: float) -> dict[str, object]:
    """Trois comptes à expliquer, choisis par une règle posée d'avance : le score le plus haut, le
    plus proche du seuil, le plus bas (9.7)."""
    return {
        "score le plus haut": scores.idxmax(),
        "au plus près du seuil": (scores - seuil).abs().idxmin(),
        "score le plus bas": scores.idxmin(),
    }


def colonnes_encodees(modele_ajuste: Pipeline) -> tuple[list[str], list[str]]:
    """Noms des colonnes de la matrice transformée, et variable brute d'origine de chacune.

    Reconstruits depuis le prétraitement ajusté plutôt que par `get_feature_names_out`, que les
    étapes de conversion de type ne fournissent pas. Une indicatrice se nomme `variable = modalité`,
    les autres colonnes portent le nom de leur variable.
    """
    pretraitement = modele_ajuste.named_steps["pretraitement"]
    noms: list[str] = []
    origines: list[str] = []
    for _, transformateur, colonnes in pretraitement.transformers_:
        if isinstance(transformateur, str):  # « drop » / « passthrough » : rien à décrire
            continue
        encodeur = (
            transformateur.named_steps.get("encodage")
            if isinstance(transformateur, Pipeline)
            else None
        )
        if isinstance(encodeur, OneHotEncoder):
            for colonne, modalites in zip(colonnes, encodeur.categories_, strict=True):
                for modalite in modalites:
                    noms.append(f"{colonne} = {modalite}")
                    origines.append(colonne)
        else:
            for colonne in colonnes:
                noms.append(colonne)
                origines.append(colonne)
    return noms, origines


def coefficients_par_ajustement(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = evaluation.N_PLIS,
    n_repetitions: int = 1,
) -> pd.DataFrame:
    """Coefficients de la régression logistique à chaque ajustement de la validation croisée.

    Une ligne par ajustement (`n_plis × n_repetitions`), une colonne par colonne encodée. Les
    coefficients portent sur la matrice standardisée : comparables d'une colonne à l'autre, et leur
    signe est celui de l'effet de la colonne sur le risque.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage_module.charger_decoupage()
    )
    evaluation.verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    lignes = []
    noms: list[str] = []
    for entrainement, _ in evaluation.plis(n_plis, n_repetitions).split(X, y):
        modele = fabrique()
        modele.fit(X.iloc[entrainement], y.iloc[entrainement])
        noms, _ = colonnes_encodees(modele)
        lignes.append(modele.named_steps["modele"].coef_[0])
    return pd.DataFrame(lignes, columns=noms).rename_axis("ajustement")


def importance_permutation(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = evaluation.N_PLIS,
    n_repetitions: int = 5,
    n_permutations: int = 5,
) -> pd.DataFrame:
    """Perte de précision moyenne causée par la permutation de chaque variable brute, pli par pli.

    Sur chaque pli tenu à l'écart, le modèle est ajusté sur les autres plis, puis la précision
    moyenne est mesurée sur le pli avant et après permutation d'une variable (moyenne de
    `n_permutations` permutations). Rend le détail : une ligne par `(pli, variable)`, la valeur
    positive signifiant que le modèle perd quelque chose sans la variable.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage_module.charger_decoupage()
    )
    evaluation.verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    lignes = []
    for pli, (entrainement, validation) in enumerate(
        evaluation.plis(n_plis, n_repetitions).split(X, y)
    ):
        modele = fabrique()
        modele.fit(X.iloc[entrainement], y.iloc[entrainement])
        resultat = permutation_importance(
            modele,
            X.iloc[validation],
            y.iloc[validation],
            scoring="average_precision",
            n_repeats=n_permutations,
            random_state=config.GRAINE + pli,
        )
        for variable, importance in zip(X.columns, resultat.importances_mean, strict=True):
            lignes.append({"pli": pli, "variable": variable, "importance": float(importance)})
    return pd.DataFrame(lignes)


def resumer_importance(detail: pd.DataFrame, n_plis: int = evaluation.N_PLIS) -> pd.DataFrame:
    """Importance moyenne de chaque variable et intervalle à 95 % corrigé (Nadeau et Bengio).

    Une ligne par variable, triée de la plus importante à la moins importante. `departage` est vrai
    si l'intervalle exclut zéro : la variable apporte alors quelque chose de mesurable.
    """
    lignes = {}
    for variable, sous_table in detail.groupby("variable"):
        valeurs = sous_table.sort_values("pli")["importance"].to_numpy()
        lignes[variable] = evaluation.intervalle_corrige(valeurs, n_plis)
    return pd.DataFrame(lignes).T.sort_values("moyenne", ascending=False)


def contributions_shap(
    modele_ajuste: Pipeline, X_fond: pd.DataFrame, X: pd.DataFrame
) -> tuple[pd.DataFrame, float]:
    """Contributions SHAP de chaque variable brute au score de chaque compte de `X`.

    `X_fond` est la population de référence (les comptes d'entraînement) : la valeur de base est le
    score moyen sur cette population, et la contribution d'une variable mesure de combien le
    compte s'en écarte à cause d'elle. Pour un modèle linéaire, la décomposition est **exacte** :
    `base + somme des contributions = decision_function` (le score en log-cotes, avant la
    transformation en probabilité). Les contributions des indicatrices d'une même variable sont
    additionnées.

    Le masqueur reçoit tout `X_fond` : par défaut, SHAP en sous-échantillonne 100 lignes, ce qui
    rend la valeur de base approximative et émet un avertissement.
    """
    etapes = modele_ajuste[:-1]
    fond = np.asarray(etapes.transform(X_fond), dtype=float)
    matrice = np.asarray(etapes.transform(X), dtype=float)

    masqueur = shap.maskers.Independent(fond, max_samples=len(fond))
    explicateur = shap.LinearExplainer(modele_ajuste.named_steps["modele"], masqueur)
    valeurs = np.asarray(explicateur.shap_values(matrice))
    base = float(np.ravel(explicateur.expected_value)[0])

    return _par_variable(modele_ajuste, valeurs, X.index), base


def _par_variable(
    modele_ajuste: Pipeline, valeurs: np.ndarray, index: pd.Index
) -> pd.DataFrame:
    """Additionne les contributions des colonnes encodées d'une même variable brute."""
    noms, origines = colonnes_encodees(modele_ajuste)
    detail = pd.DataFrame(valeurs, columns=noms, index=index)
    return detail.T.groupby(origines, sort=False).sum().T


def moyenne_transformee(modele_ajuste: Pipeline, X_fond: pd.DataFrame) -> np.ndarray:
    """Moyenne, par colonne encodée, de la matrice transformée de la population de référence.

    C'est tout ce qu'il faut garder de cette population pour expliquer un compte plus tard (10.4) :
    un vecteur de moyennes, et aucun compte d'entraînement.
    """
    fond = np.asarray(modele_ajuste[:-1].transform(X_fond), dtype=float)
    return fond.mean(axis=0)


def contributions_depuis_reference(
    modele_ajuste: Pipeline, moyenne: np.ndarray, X: pd.DataFrame
) -> tuple[pd.DataFrame, float]:
    """Les mêmes contributions que `contributions_shap`, à partir de la seule moyenne de référence.

    Pour un modèle linéaire, la contribution d'une colonne encodée vaut `coefficient × (valeur −
    moyenne de la population de référence)`, et la valeur de base est le score de la moyenne : c'est
    ce que calcule `shap.LinearExplainer` avec un masqueur indépendant, sans les 4 000 comptes.
    L'égalité est vérifiée par les tests, pas supposée.
    """
    matrice = np.asarray(modele_ajuste[:-1].transform(X), dtype=float)
    modele = modele_ajuste.named_steps["modele"]
    valeurs = (matrice - moyenne) * modele.coef_.ravel()
    base = float(modele.decision_function(moyenne.reshape(1, -1))[0])
    return _par_variable(modele_ajuste, valeurs, X.index), base


def ecart_additivite(
    modele_ajuste: Pipeline, contributions: pd.DataFrame, base: float, X: pd.DataFrame
) -> float:
    """Écart maximal entre `base + somme des contributions` et `decision_function` (9.7).

    Preuve que la décomposition est exacte pour un modèle linéaire : l'écart n'est que du bruit
    d'arrondi flottant.
    """
    reconstruit = base + contributions.sum(axis=1).to_numpy()
    return float(np.abs(reconstruit - modele_ajuste.decision_function(X)).max())


def importance_globale(contributions: pd.DataFrame) -> pd.Series:
    """Moyenne des contributions en valeur absolue, par variable : l'ampleur typique de son rôle."""
    return contributions.abs().mean().sort_values(ascending=False).rename("contribution_moyenne")


def contributions_compte(
    contributions: pd.DataFrame, valeurs_brutes: pd.DataFrame, compte: object, n: int = 8
) -> pd.DataFrame:
    """Les `n` variables qui pèsent le plus sur le score d'un compte, avec leur valeur brute.

    Ce qu'un CSM lirait : pour chaque variable, la valeur du compte et ce qu'elle ajoute (signe
    positif) ou retire (signe négatif) au risque, en log-cotes.
    """
    ligne = contributions.loc[compte]
    ordre = ligne.abs().sort_values(ascending=False).index[:n]
    # `valeur` reste de type objet : sinon un entier (`csat`, `tickets_support_90j`) est promu en
    # flottant par le voisinage d'une valeur décimale et s'affiche « 10.0 » au lieu de « 10 ».
    valeurs = pd.Series([valeurs_brutes.loc[compte, v] for v in ordre], dtype=object)
    return pd.DataFrame(
        {
            "variable": list(ordre),
            "valeur": valeurs,
            "contribution": [float(ligne[v]) for v in ordre],
        }
    ).set_index("variable")
