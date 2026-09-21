"""Statistiques d'analyse exploratoire, réutilisables pour le suivi en exploitation — C3, C8, C9.

Les fonctions qui font intervenir la cible s'appliquent au **jeu d'entraînement** : appliquées au
jeu de test, elles laisseraient les comptes d'évaluation influencer les choix de préparation.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import binomtest, chi2_contingency, fisher_exact
from scipy.stats.contingency import association
from sklearn.metrics import roc_auc_score

from saas_churn import config

CIBLE = config.TARGET_CLASSIFICATION
MANQUANT = "(manquant)"
NIVEAU_CONFIANCE = 0.95


def intervalle_wilson(succes: int, effectif: int) -> tuple[float, float]:
    """Intervalle de confiance à 95 % d'une proportion, par la méthode de Wilson.

    Contrairement à l'approximation normale, elle reste fiable pour les petits effectifs et pour les
    taux proches de 0 ou de 1.
    """
    ic = binomtest(succes, effectif).proportion_ci(
        confidence_level=NIVEAU_CONFIANCE, method="wilson"
    )
    return float(ic.low), float(ic.high)


def taux_par_groupe(df: pd.DataFrame, colonne: str, cible: str = CIBLE) -> pd.DataFrame:
    """Taux de churn par modalité, avec son intervalle de confiance.

    Les valeurs manquantes forment un groupe à part (`(manquant)`) plutôt que d'être écartées.
    """
    stats = df.groupby(colonne, dropna=False, observed=True)[cible].agg(
        effectif="size", churns="sum"
    )
    bornes = [
        intervalle_wilson(int(churns), int(effectif))
        for effectif, churns in zip(stats["effectif"], stats["churns"], strict=True)
    ]
    resultat = stats.assign(
        taux=stats["churns"] / stats["effectif"],
        ic_bas=[bas for bas, _ in bornes],
        ic_haut=[haut for _, haut in bornes],
    )
    resultat.index = pd.Index(
        [MANQUANT if pd.isna(valeur) else valeur for valeur in resultat.index], name=colonne
    )
    return resultat


def ajuster_holm(p_valeurs: Sequence[float]) -> list[float]:
    """Correction de Holm pour tests multiples ; p-valeurs ajustées rendues dans l'ordre d'entrée.

    Avec plusieurs tests au seuil de 5 %, il devient probable qu'un écart paraisse significatif par
    hasard. La correction de Holm contrôle ce risque sur l'ensemble des tests, en étant moins sévère
    que celle de Bonferroni.
    """
    p = np.asarray(p_valeurs, dtype=float)
    nombre = len(p)
    ordre = np.argsort(p)
    ajustees = np.minimum(1.0, np.maximum.accumulate((nombre - np.arange(nombre)) * p[ordre]))
    resultat = np.empty(nombre)
    resultat[ordre] = ajustees
    return resultat.tolist()


def lien_manquants_cible(
    df: pd.DataFrame, colonnes: Sequence[str], cible: str = CIBLE
) -> pd.DataFrame:
    """Taux de churn selon que la valeur manque ou non, pour chaque colonne ; test exact de Fisher.

    Un écart non significatif ne prouve pas que l'absence est due au hasard : les intervalles de
    confiance indiquent quels écarts restent compatibles avec les données.
    """
    lignes = []
    for colonne in colonnes:
        manque = df[colonne].isna()
        n_manquant, n_renseigne = int(manque.sum()), int((~manque).sum())
        if n_manquant == 0:
            raise ValueError(f"{colonne} : aucune valeur manquante")
        churn_manquant = int(df.loc[manque, cible].sum())
        churn_renseigne = int(df.loc[~manque, cible].sum())
        _, p_valeur = fisher_exact(
            [
                [churn_manquant, n_manquant - churn_manquant],
                [churn_renseigne, n_renseigne - churn_renseigne],
            ]
        )
        bas_m, haut_m = intervalle_wilson(churn_manquant, n_manquant)
        bas_r, haut_r = intervalle_wilson(churn_renseigne, n_renseigne)
        lignes.append(
            {
                "colonne": colonne,
                "manquants": n_manquant,
                "taux_si_manquant": churn_manquant / n_manquant,
                "ic_bas_si_manquant": bas_m,
                "ic_haut_si_manquant": haut_m,
                "taux_si_renseigne": churn_renseigne / n_renseigne,
                "ic_bas_si_renseigne": bas_r,
                "ic_haut_si_renseigne": haut_r,
                "ecart": churn_manquant / n_manquant - churn_renseigne / n_renseigne,
                "p_valeur": float(p_valeur),
            }
        )
    resultat = pd.DataFrame(lignes).set_index("colonne")
    resultat["p_valeur_holm"] = ajuster_holm(resultat["p_valeur"].tolist())
    return resultat


def _table_contingence(df: pd.DataFrame, colonne: str, cible: str) -> pd.DataFrame:
    """Effectifs croisés modalité × cible ; les valeurs manquantes forment une modalité."""
    modalites = df[colonne].astype("object").where(df[colonne].notna(), MANQUANT)
    return pd.crosstab(modalites, df[cible])


def v_de_cramer(df: pd.DataFrame, colonne: str, cible: str = CIBLE) -> float:
    """Force du lien entre une variable catégorielle et la cible : 0 aucun lien, 1 lien total.

    Les valeurs manquantes forment une modalité à part entière.
    """
    table = _table_contingence(df, colonne, cible)
    return float(association(table.to_numpy(), method="cramer"))


def auc_univariee(df: pd.DataFrame, colonne: str, cible: str = CIBLE) -> tuple[float, str]:
    """AUC d'une variable numérique utilisée seule pour séparer churn et non-churn.

    Calculée sur les lignes renseignées. 0,5 : aucune séparation ; 1 : séparation parfaite.
    L'AUC est ramenée au-dessus de 0,5 et le sens indique quelles valeurs vont avec le churn.
    """
    renseigne = df[colonne].notna()
    auc = float(
        roc_auc_score(df.loc[renseigne, cible], df.loc[renseigne, colonne].astype(float))
    )
    return (auc, "élevées") if auc >= 0.5 else (1 - auc, "faibles")


def classer_auc(df: pd.DataFrame, colonnes: Sequence[str], cible: str = CIBLE) -> pd.DataFrame:
    """AUC univariées de colonnes numériques, classées de la plus séparatrice à la moins."""
    lignes = []
    for colonne in colonnes:
        auc, sens = auc_univariee(df, colonne, cible)
        lignes.append(
            {
                "colonne": colonne,
                "auc": auc,
                "valeurs associées au churn": sens,
                "lignes renseignées": int(df[colonne].notna().sum()),
            }
        )
    return pd.DataFrame(lignes).set_index("colonne").sort_values("auc", ascending=False)


def classer_cramer(df: pd.DataFrame, colonnes: Sequence[str], cible: str = CIBLE) -> pd.DataFrame:
    """V de Cramér et test du χ² de colonnes catégorielles, du lien le plus fort au plus faible.

    La p-valeur du χ² indique si les écarts entre modalités dépassent ce que produirait le hasard ;
    la p-valeur ajustée (Holm) tient compte du nombre de colonnes testées.
    """
    lignes = []
    for colonne in colonnes:
        table = _table_contingence(df, colonne, cible)
        lignes.append(
            {
                "colonne": colonne,
                "v_de_cramer": float(association(table.to_numpy(), method="cramer")),
                "p_valeur": float(chi2_contingency(table.to_numpy()).pvalue),
                "modalités": int(table.shape[0]),
            }
        )
    resultat = pd.DataFrame(lignes).set_index("colonne").sort_values("v_de_cramer", ascending=False)
    resultat["p_valeur_holm"] = ajuster_holm(resultat["p_valeur"].tolist())
    return resultat


def k_anonymat(df: pd.DataFrame, quasi_identifiants: Sequence[str]) -> dict[str, float]:
    """k-anonymat pour une combinaison de quasi-identifiants.

    Renvoie k (effectif du plus petit groupe), le nombre de combinaisons observées, le nombre et la
    part de comptes uniques. Une valeur manquante compte comme une modalité : un secteur non
    renseigné ne retire pas le compte de l'analyse.
    """
    tailles = df.groupby(list(quasi_identifiants), dropna=False, observed=True).size()
    uniques = int(tailles[tailles == 1].sum())
    return {
        "k": int(tailles.min()),
        "combinaisons": int(len(tailles)),
        "comptes_uniques": uniques,
        "part_comptes_uniques": uniques / len(df),
    }
