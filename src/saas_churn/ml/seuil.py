"""Du score à la décision : matrice de confusion et seuil — C4/C5, section 8.6.

`evaluation.py` compare des classements, indépendamment de tout seuil (8.5.2 : le rappel et le F1
au seuil de 0,5 ne servent pas à comparer des familles). Ce module fait l'inverse : à famille
retenue, il transforme un score continu en décision binaire, et arbitre où placer la coupure —
la question que 8.5 laissait volontairement de côté.

Deux angles, combinés en 8.6 plutôt que choisis l'un contre l'autre : une **capacité** (le CSM
contacte une fraction fixée du portefeuille, comme en 8.5.2) et un **coût** (un faux négatif coûte
plus qu'un faux positif, sans que ce coût soit chiffré en euros — 4.2). `ratio_implicite` relie les
deux : il donne le ratio de coût qu'un seuil de capacité suppose, sans jamais inventer de montant.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

LIBELLE_OBSERVE = {0: "observé : reste", 1: "observé : résilie"}
LIBELLE_SIGNALE = {0: "signalé : non", 1: "signalé : oui"}

GRILLE_SEUILS = np.linspace(0.01, 0.99, 99)


def matrice_confusion(y_true: np.ndarray, y_score: np.ndarray, seuil: float) -> pd.DataFrame:
    """Matrice 2×2 aux libellés français, à un seuil donné.

    Lignes : ce qui a été observé. Colonnes : ce que le seuil a signalé (`score >= seuil`).
    """
    y_true = np.asarray(y_true)
    signale = (np.asarray(y_score) >= seuil).astype(int)
    matrice = confusion_matrix(y_true, signale, labels=[0, 1])
    return pd.DataFrame(
        matrice,
        index=[LIBELLE_OBSERVE[0], LIBELLE_OBSERVE[1]],
        columns=[LIBELLE_SIGNALE[0], LIBELLE_SIGNALE[1]],
    )


def indicateurs_au_seuil(y_true: np.ndarray, y_score: np.ndarray, seuil: float) -> dict[str, float]:
    """Part du portefeuille signalée, rappel, précision, faux négatifs et faux positifs."""
    y_true = np.asarray(y_true)
    signale = (np.asarray(y_score) >= seuil).astype(int)
    vrais_positifs = int(((signale == 1) & (y_true == 1)).sum())
    faux_positifs = int(((signale == 1) & (y_true == 0)).sum())
    faux_negatifs = int(((signale == 0) & (y_true == 1)).sum())
    total_positifs = int((y_true == 1).sum())
    return {
        "part_signalee": float(signale.mean()),
        "rappel": vrais_positifs / total_positifs if total_positifs else 0.0,
        "precision": vrais_positifs / signale.sum() if signale.sum() else 0.0,
        "faux_negatifs": faux_negatifs,
        "faux_positifs": faux_positifs,
    }


def seuil_pour_capacite(y_score: np.ndarray, part: float) -> float:
    """Seuil tel que la part des comptes signalés vaille `part`.

    Avec des ex æquo autour de la coupure, la part réellement signalée peut dépasser `part` de
    quelques comptes — c'est `indicateurs_au_seuil` qui rend la part réelle, jamais cette fonction.
    """
    return float(np.quantile(np.asarray(y_score), 1 - part))


def cout_attendu(
    y_true: np.ndarray, y_score: np.ndarray, seuils: np.ndarray, ratio: float
) -> pd.Series:
    """Coût moyen par compte, en unités de coût d'un faux positif, pour chaque seuil de `seuils`.

    `ratio` est le coût d'un faux négatif exprimé en multiples du coût d'un faux positif (4.2 :
    un faux négatif coûte plus, sans que ce coût soit chiffré en euros ici).
    """
    y_true = np.asarray(y_true)
    n = len(y_true)
    couts = []
    for seuil in seuils:
        indicateurs = indicateurs_au_seuil(y_true, y_score, seuil)
        cout = (indicateurs["faux_positifs"] + ratio * indicateurs["faux_negatifs"]) / n
        couts.append(cout)
    return pd.Series(couts, index=pd.Index(seuils, name="seuil"), name="cout_attendu")


def seuil_cout_minimal(
    y_true: np.ndarray, y_score: np.ndarray, ratio: float, seuils: np.ndarray = GRILLE_SEUILS
) -> float:
    """Seuil de `seuils` qui minimise `cout_attendu`."""
    couts = cout_attendu(y_true, y_score, seuils, ratio)
    return float(couts.idxmin())


def seuil_theorique(ratio: float) -> float:
    """Seuil optimal pour des probabilités bien calibrées, `1 / (1 + ratio)`.

    Un compte est signalé dès que le coût attendu à le signaler (le risque de faux positif) est
    inférieur au coût attendu à ne pas le signaler (le risque de faux négatif, pondéré par
    `ratio`) — ce qui revient à `probabilité >= 1 / (1 + ratio)`.
    """
    return 1.0 / (1.0 + ratio)


def ratio_implicite(seuil: float) -> float:
    """Ratio de coût FN/FP qu'un seuil suppose implicitement — l'inverse de `seuil_theorique`."""
    return (1.0 - seuil) / seuil


def cout_de_la_capacite(
    y_true: np.ndarray,
    y_score: np.ndarray,
    part: float,
    ratio: float,
    seuils: np.ndarray = GRILLE_SEUILS,
) -> dict[str, float]:
    """Ce que coûte le seuil de capacité `part` face au seuil de coût minimal, à un ratio donné.

    Les coûts sont ceux de `cout_attendu` : par compte, en unités de coût d'un faux positif. Le
    seuil de capacité est ajouté aux candidats du minimum, si bien que le surcoût n'est jamais
    négatif, même sur une grille grossière. Un surcoût positif se lit dans les deux sens : capacité
    trop basse (des résiliations manquées coûtent plus que les relances qu'on s'épargne) ou trop
    haute (l'inverse). Le seuil n'est pas choisi ici : la capacité reste la règle (8.6.4).
    """
    y_true = np.asarray(y_true)
    y_score = np.asarray(y_score)
    seuil_capacite = seuil_pour_capacite(y_score, part)
    couts = cout_attendu(y_true, y_score, np.append(seuils, seuil_capacite), ratio)
    cout_capacite = float(couts.iloc[-1])
    seuil_minimal = float(couts.idxmin())
    cout_minimal = float(couts.min())
    surcout = cout_capacite - cout_minimal
    return {
        "seuil_capacite": seuil_capacite,
        "part_signalee_capacite": indicateurs_au_seuil(y_true, y_score, seuil_capacite)[
            "part_signalee"
        ],
        "cout_capacite": cout_capacite,
        "seuil_cout_minimal": seuil_minimal,
        "part_signalee_cout_minimal": indicateurs_au_seuil(y_true, y_score, seuil_minimal)[
            "part_signalee"
        ],
        "cout_minimal": cout_minimal,
        "surcout": surcout,
        "surcout_relatif": surcout / cout_capacite if cout_capacite else 0.0,
    }
