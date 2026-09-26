"""Mesure des impacts : incertitude du test, indicateurs métier, segments, erreurs — C8 (12).

Ce module **relit des prédictions déjà calculées** : les probabilités hors pli des comptes
d'entraînement (9.8) et celles du jeu de test (9.9). Il n'ajuste aucun modèle, ne calcule aucun
nouveau score et ne change rien à la règle d'exploitation : une observation qui appellerait un
changement est une piste, jamais une correction appliquée ici (R4, 9.9).

Toutes les coupures de rang s'appliquent **au lot entier** — jamais par segment — comme en
exploitation : c'est la règle de 9.8.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact
from sklearn.metrics import (
    average_precision_score,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)

from saas_churn import config
from saas_churn.analysis import eda
from saas_churn.ml import evaluation

N_TIRAGES = 2000
BORNES_BASSE_HAUTE = (2.5, 97.5)  # centiles d'un intervalle à 95 %
SEUIL_ETABLI = 0.05


# --- Incertitude du test (12.2) ---------------------------------------------------------------


def _bootstrap(
    calculer: Callable[[np.ndarray, np.ndarray], dict[str, float]],
    observe: np.ndarray,
    predit: np.ndarray,
    n_tirages: int,
    graine: int,
) -> pd.DataFrame:
    """Valeur mesurée, puis intervalle des centiles de `n_tirages` tirages avec remise."""
    observe, predit = np.asarray(observe), np.asarray(predit)
    n = len(observe)
    generateur = np.random.default_rng(graine)
    tirages = []
    for _ in range(n_tirages):
        indices = generateur.integers(0, n, n)
        tirages.append(calculer(observe[indices], predit[indices]))
    tirages_table = pd.DataFrame(tirages)
    bas, haut = BORNES_BASSE_HAUTE
    return pd.DataFrame(
        {
            "valeur": pd.Series(calculer(observe, predit)),
            "ic_bas": np.percentile(tirages_table, bas, axis=0),
            "ic_haut": np.percentile(tirages_table, haut, axis=0),
        }
    )


def intervalles_bootstrap(
    y: np.ndarray,
    score: np.ndarray,
    part: float = config.PART_CAPACITE,
    n_tirages: int = N_TIRAGES,
    graine: int = config.GRAINE,
) -> pd.DataFrame:
    """Précision moyenne, AUC ROC et rappel à capacité, avec un intervalle à 95 % (12.2, L1).

    À chaque tirage, la règle de rang est **réappliquée au tirage** : ce sont les `part` comptes les
    mieux classés *de ce tirage* qui sont contactés. L'intervalle dit l'incertitude due au choix des
    comptes du jeu de test, non celle de l'ajustement du modèle, qui reste fixe.
    """

    def calculer(y_tirage: np.ndarray, score_tirage: np.ndarray) -> dict[str, float]:
        return {
            "precision_moyenne": float(average_precision_score(y_tirage, score_tirage)),
            "auc_roc": float(roc_auc_score(y_tirage, score_tirage)),
            evaluation.cle_rappel(part): float(
                evaluation.rappel_a_capacite(y_tirage, score_tirage, part)
            ),
        }

    resultat = _bootstrap(calculer, y, score, n_tirages, graine)
    resultat.index = pd.Index(list(calculer(np.asarray(y), np.asarray(score))))
    return resultat


def intervalles_bootstrap_regression(
    observe: np.ndarray,
    predit: np.ndarray,
    n_tirages: int = N_TIRAGES,
    graine: int = config.GRAINE,
) -> pd.DataFrame:
    """RMSE, MAE et R² de la valeur vie client, avec un intervalle à 95 % (12.2)."""

    def calculer(observe_tirage: np.ndarray, predit_tirage: np.ndarray) -> dict[str, float]:
        return {
            "rmse": float(root_mean_squared_error(observe_tirage, predit_tirage)),
            "mae": float(mean_absolute_error(observe_tirage, predit_tirage)),
            "r2": float(r2_score(observe_tirage, predit_tirage)),
        }

    resultat = _bootstrap(calculer, observe, predit, n_tirages, graine)
    resultat.index = pd.Index(["rmse", "mae", "r2"])
    return resultat


def confronter_a_l_estimation(intervalles: pd.DataFrame, estimation: pd.Series) -> pd.DataFrame:
    """Ajoute à des intervalles de test l'estimation de la validation croisée et sa position.

    `estimation` est une ligne de `evaluation.resumer` (ou `comparaison`) : une valeur par métrique.
    Rend aussi `dans_l_intervalle` : l'estimation tombe-t-elle dans l'intervalle du test ?
    """
    resultat = intervalles.copy()
    resultat["validation_croisee"] = [float(estimation[m]) for m in resultat.index]
    resultat["dans_l_intervalle"] = resultat["validation_croisee"].between(
        resultat["ic_bas"], resultat["ic_haut"]
    )
    return resultat


# --- Indicateurs métier à effort égal (12.3) ---------------------------------------------------


def mrr_des_resiliations(y: np.ndarray, mrr: np.ndarray) -> np.ndarray:
    """MRR des comptes qui résilient ; 0 pour les autres et pour un MRR manquant (jamais comblé)."""
    y, mrr = np.asarray(y), np.asarray(mrr, dtype=float)
    return np.where((y == 1) & ~np.isnan(mrr), mrr, 0.0)


def couverture_mrr(y: np.ndarray, mrr: np.ndarray) -> dict[str, float]:
    """Combien de résiliations portent un MRR connu, et le MRR total à risque (12.3, L2)."""
    y, mrr = np.asarray(y), np.asarray(mrr, dtype=float)
    resilient = y == 1
    connus = resilient & ~np.isnan(mrr)
    return {
        "resiliations": int(resilient.sum()),
        "resiliations_mrr_connu": int(connus.sum()),
        "part_mrr_connu": float(connus.sum() / resilient.sum()),
        "mrr_a_risque": float(mrr[connus].sum()),
    }


def a_effort_egal(
    y: np.ndarray,
    scores: Mapping[str, np.ndarray],
    mrr: np.ndarray,
    part: float = config.PART_CAPACITE,
) -> pd.DataFrame:
    """Résiliations et MRR à risque captés par plusieurs ciblages, au même nombre de contacts (L2).

    Chaque ciblage de `scores` contacte les `part` comptes les mieux classés ; les ex æquo comptent
    au prorata (`evaluation.rappel_a_capacite`). Deux repères s'ajoutent : le **hasard**, par son
    espérance exacte (`part` des résiliations et `part` du MRR à risque), et l'**optimum**, qui
    contacte d'abord les résiliations (au MRR le plus élevé pour la colonne du MRR).

    Le « MRR à risque » est celui des comptes qui résilient. Un MRR manquant compte dans les
    effectifs mais pas dans les sommes en euros.
    """
    y = np.asarray(y)
    poids = mrr_des_resiliations(y, mrr)
    n_contactes = part * len(y)
    n_resiliations = float(y.sum())
    mrr_a_risque = float(poids.sum())

    lignes: dict[str, dict[str, float]] = {}
    for nom, score in scores.items():
        part_resiliations = evaluation.rappel_a_capacite(y, score, part)
        part_mrr = evaluation.rappel_a_capacite(poids, score, part)
        lignes[nom] = {
            "resiliations_captees": part_resiliations * n_resiliations,
            "part_resiliations": part_resiliations,
            "mrr_capte": part_mrr * mrr_a_risque,
            "part_mrr": part_mrr,
        }
    lignes["hasard"] = {
        "resiliations_captees": part * n_resiliations,
        "part_resiliations": part,
        "mrr_capte": part * mrr_a_risque,
        "part_mrr": part,
    }
    captees_optimum = min(n_contactes, n_resiliations)
    mrr_optimum = float(np.sort(poids)[::-1][: round(n_contactes)].sum())
    lignes["optimum"] = {
        "resiliations_captees": captees_optimum,
        "part_resiliations": captees_optimum / n_resiliations,
        "mrr_capte": mrr_optimum,
        "part_mrr": mrr_optimum / mrr_a_risque,
    }
    resultat = pd.DataFrame(lignes).T
    resultat.insert(0, "contactes", n_contactes)
    return resultat


def sous_hypothese(
    resiliations_captees: float, mrr_capte: float, taux: Sequence[float]
) -> pd.DataFrame:
    """Comptes, MRR et ARR sauvés pour une grille de taux de succès d'une action de rétention (L3).

    Le taux est la part des comptes captés *qui auraient résilié* et qu'une action retient. L'ARR
    vaut 12 fois le MRR : un compte retenu est supposé le rester au moins un an. Résultats
    conditionnels : aucun taux n'est fourni par le dossier.
    """
    return pd.DataFrame(
        {
            "comptes_sauves": [t * resiliations_captees for t in taux],
            "mrr_sauve": [t * mrr_capte for t in taux],
            "arr_sauve": [12 * t * mrr_capte for t in taux],
        },
        index=pd.Index(list(taux), name="taux_de_succes"),
    )


# --- Écarts entre segments (12.5) -------------------------------------------------------------


def signales_par_rang(score: np.ndarray, part: float) -> np.ndarray:
    """Les `part` comptes les mieux classés du lot entier : la règle de 9.8.

    Les ex æquo se départagent par l'ordre des lignes (tri stable), déterministe.
    """
    score = np.asarray(score, dtype=float)
    ordre = np.argsort(-score, kind="stable")
    signale = np.zeros(len(score), dtype=bool)
    signale[ordre[: round(part * len(score))]] = True
    return signale


def _proportion(
    succes: pd.Series, effectif: pd.Series, nom: str
) -> dict[str, pd.Series]:
    """Une proportion avec son intervalle de Wilson ; vide (NaN) si l'effectif est nul."""
    bornes = [
        eda.intervalle_wilson(int(s), int(e)) if e > 0 else (np.nan, np.nan)
        for s, e in zip(succes, effectif, strict=True)
    ]
    return {
        nom: (succes / effectif.where(effectif > 0)),
        f"{nom}_ic_bas": pd.Series([b for b, _ in bornes], index=succes.index),
        f"{nom}_ic_haut": pd.Series([h for _, h in bornes], index=succes.index),
    }


def ecarts_par_segment(
    table: pd.DataFrame,
    y: np.ndarray,
    score: np.ndarray,
    colonne: str,
    part: float = config.PART_CAPACITE,
) -> pd.DataFrame:
    """Par modalité : effectif, taux de résiliation, part signalée, score moyen, rappel, précision.

    Chaque proportion porte son intervalle de Wilson à 95 %. `y` et `score` sont alignés sur les
    lignes de `table` ; la coupure de rang est celle du lot entier. Une valeur manquante forme une
    modalité à part (`(manquant)`).
    """
    y_entier = np.asarray(y).astype(int)
    signale = signales_par_rang(score, part)
    modalites = table[colonne].astype("object").where(table[colonne].notna(), eda.MANQUANT)
    donnees = pd.DataFrame(
        {
            "modalite": modalites.to_numpy(),
            "y": y_entier,
            "signale": signale.astype(int),
            "capte": (y_entier * signale).astype(int),
            "score": np.asarray(score, dtype=float),
        }
    )
    groupes = donnees.groupby("modalite", observed=True)
    resume = groupes.agg(
        effectif=("y", "size"),
        resiliations=("y", "sum"),
        signales=("signale", "sum"),
        captees=("capte", "sum"),
        score_moyen=("score", "mean"),
    )
    proportions = {
        **_proportion(resume["resiliations"], resume["effectif"], "taux_resiliation"),
        **_proportion(resume["signales"], resume["effectif"], "part_signales"),
        **_proportion(resume["captees"], resume["resiliations"], "rappel"),
        **_proportion(resume["captees"], resume["signales"], "precision"),
    }
    resume = resume.assign(**proportions)
    resume.index.name = colonne
    return resume


def ecarts_de_rappel(tables: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Rappel dans chaque modalité, rappel hors de la modalité, et l'écart en points (L4).

    Le rappel hors modalité est celui de toutes les autres résiliations du lot. Une modalité sans
    résiliation, ou dont toutes les résiliations du lot sont dans la modalité, est écartée : le
    rappel y est indéfini. Aucun test statistique ici : voir `tester_ecarts_de_rappel`.
    """
    lignes = []
    for variable, table in tables.items():
        total_resiliations = int(table["resiliations"].sum())
        total_captees = int(table["captees"].sum())
        for modalite, ligne in table.iterrows():
            resiliations, captees = int(ligne["resiliations"]), int(ligne["captees"])
            resiliations_hors = total_resiliations - resiliations
            captees_hors = total_captees - captees
            if resiliations == 0 or resiliations_hors == 0:
                continue
            lignes.append(
                {
                    "variable": variable,
                    "modalite": modalite,
                    "resiliations": resiliations,
                    "captees": captees,
                    "resiliations_hors": resiliations_hors,
                    "captees_hors": captees_hors,
                    "rappel": captees / resiliations,
                    "rappel_hors": captees_hors / resiliations_hors,
                    "ecart_points": 100
                    * (captees / resiliations - captees_hors / resiliations_hors),
                }
            )
    return pd.DataFrame(lignes).set_index(["variable", "modalite"])


def tester_ecarts_de_rappel(tables: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Test de chaque écart de rappel de `ecarts_de_rappel`, avec la correction de Holm (L4).

    Test exact de Fisher sur les seules résiliations (captées ou manquées), puis **correction de
    Holm sur l'ensemble des modalités de toutes les variables**. Un écart est *établi* si la
    p-valeur ajustée est sous 0,05 ; sinon il est « non établi à cette taille d'échantillon ».
    """
    ecarts = ecarts_de_rappel(tables)
    p_valeurs = [
        fisher_exact(
            [
                [ligne.captees, ligne.resiliations - ligne.captees],
                [ligne.captees_hors, ligne.resiliations_hors - ligne.captees_hors],
            ]
        )[1]
        for ligne in ecarts.itertuples()
    ]
    resultat = ecarts[["rappel", "rappel_hors", "ecart_points"]].assign(p_valeur=p_valeurs)
    resultat["p_valeur_holm"] = eda.ajuster_holm(resultat["p_valeur"].tolist())
    resultat["etabli"] = resultat["p_valeur_holm"] < SEUIL_ETABLI
    return resultat


def concordance_des_ecarts(tests: pd.DataFrame, ecarts_test: pd.DataFrame) -> pd.DataFrame:
    """Compare le sens de chaque écart de rappel sur les comptes d'entraînement et sur le test.

    `tests` vient de `tester_ecarts_de_rappel` (hors pli), `ecarts_test` de `ecarts_de_rappel`
    appliqué aux prédictions du test : **aucun test statistique n'est fait sur le test**, qui ne
    sert qu'à voir si l'écart va dans le même sens. Une ligne par modalité présente des deux côtés.
    """
    resultat = pd.DataFrame(
        {
            "ecart_hors_pli": tests["ecart_points"],
            "etabli_hors_pli": tests["etabli"],
            "ecart_test": ecarts_test["ecart_points"],
            "resiliations_test": ecarts_test["resiliations"],
        }
    ).dropna(subset=["ecart_test"])
    resultat["meme_sens"] = (resultat["ecart_hors_pli"] > 0) == (resultat["ecart_test"] > 0)
    return resultat


# --- Les erreurs (12.6) -----------------------------------------------------------------------

CAPTEE, MANQUEE = "captee", "manquee"
FAUSSE_ALERTE, VRAI_NEGATIF = "fausse_alerte", "vrai_negatif"


def groupes_d_erreurs(y: np.ndarray, score: np.ndarray, part: float) -> np.ndarray:
    """Étiquette chaque compte selon la règle de rang du lot : captée, manquée, fausse alerte ou
    vrai négatif."""
    resilie = np.asarray(y).astype(int) == 1
    signale = signales_par_rang(score, part)
    etiquettes = np.select(
        [resilie & signale, resilie & ~signale, ~resilie & signale],
        [CAPTEE, MANQUEE, FAUSSE_ALERTE],
        default=VRAI_NEGATIF,
    )
    return np.asarray(etiquettes, dtype=object)


def comparer_deux_groupes(
    table: pd.DataFrame,
    etiquettes: np.ndarray,
    groupe_a: str,
    groupe_b: str,
    colonnes: Sequence[str],
) -> pd.DataFrame:
    """Médianes de chaque groupe et probabilité qu'une valeur de A dépasse une valeur de B.

    Cette « AUC de A sur B » vaut 0,5 sans écart ; au-dessus, A a des valeurs plus élevées.
    Calculée sur les valeurs renseignées seulement (`n_a`, `n_b`).
    """
    lignes = []
    for colonne in colonnes:
        valeurs_a = table.loc[etiquettes == groupe_a, colonne].astype(float).dropna()
        valeurs_b = table.loc[etiquettes == groupe_b, colonne].astype(float).dropna()
        auc = roc_auc_score(
            np.r_[np.ones(len(valeurs_a)), np.zeros(len(valeurs_b))],
            np.r_[valeurs_a, valeurs_b],
        )
        lignes.append(
            {
                "colonne": colonne,
                "n_a": len(valeurs_a),
                "n_b": len(valeurs_b),
                f"mediane_{groupe_a}": float(valeurs_a.median()),
                f"mediane_{groupe_b}": float(valeurs_b.median()),
                "auc_a_sur_b": float(auc),
            }
        )
    return pd.DataFrame(lignes).set_index("colonne")


def part_avec_evenement(
    table: pd.DataFrame,
    etiquettes: np.ndarray,
    groupe_a: str,
    groupe_b: str,
    colonne: str,
    minimum: int = 1,
) -> tuple[pd.DataFrame, float]:
    """Part des comptes ayant au moins `minimum` événements, dans chaque groupe, et test de Fisher.

    Rend un tableau (effectif renseigné, comptes concernés, part et intervalle de Wilson par
    groupe) et la p-valeur du test exact de Fisher entre les deux groupes.
    """
    lignes = {}
    croisement = []
    for groupe in (groupe_a, groupe_b):
        valeurs = table.loc[etiquettes == groupe, colonne].astype(float).dropna()
        concernes = int((valeurs >= minimum).sum())
        bas, haut = eda.intervalle_wilson(concernes, len(valeurs))
        lignes[groupe] = {
            "effectif": len(valeurs),
            "concernes": concernes,
            "part": concernes / len(valeurs),
            "ic_bas": bas,
            "ic_haut": haut,
        }
        croisement.append([concernes, len(valeurs) - concernes])
    _, p_valeur = fisher_exact(croisement)
    return pd.DataFrame(lignes).T, float(p_valeur)
