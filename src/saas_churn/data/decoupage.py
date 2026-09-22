"""Découpage entraînement / test — fixé avant toute analyse liée à la cible.

Les choix guidés par la cible (indicateurs de valeur manquante, variables construites, repérage
des leurres) doivent être faits sur le seul jeu d'entraînement : faits sur tous les comptes, ils
auraient vu ceux qui servent à évaluer le modèle. Le découpage est donc établi une fois, enregistré,
puis relu à chaque exécution.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from saas_churn import config

ENTRAINEMENT = "entrainement"
TEST = "test"


def decouper(
    clients: pd.DataFrame, part_test: float = config.PART_TEST, graine: int = config.GRAINE
) -> pd.DataFrame:
    """Affecte chaque compte au jeu d'entraînement ou au jeu de test, stratifié sur la cible.

    Les comptes sont triés par identifiant avant le tirage : le résultat ne dépend pas de l'ordre
    des lignes. Garde-fou : un identifiant répété lève une erreur, car un même compte pourrait
    alors se retrouver dans les deux jeux.
    """
    comptes = clients[["client_id", config.TARGET_CLASSIFICATION]].sort_values("client_id")
    if not comptes["client_id"].is_unique:
        raise ValueError("client_id répété : dédoublonner avant de découper")
    _, ids_test = train_test_split(
        comptes["client_id"],
        test_size=part_test,
        random_state=graine,
        stratify=comptes[config.TARGET_CLASSIFICATION],
    )
    jeu = comptes["client_id"].isin(set(ids_test)).map({True: TEST, False: ENTRAINEMENT})
    return pd.DataFrame(
        {"client_id": comptes["client_id"].astype("string"), "jeu": jeu.astype("string")}
    ).reset_index(drop=True)


def charger_decoupage(chemin: Path = config.DECOUPAGE) -> pd.DataFrame:
    """Découpage enregistré."""
    return pd.read_csv(chemin, dtype="string", keep_default_na=False)


def fixer_decoupage(clients: pd.DataFrame, chemin: Path = config.DECOUPAGE) -> pd.DataFrame:
    """Découpage de référence : relu s'il est déjà enregistré, sinon tiré puis enregistré.

    Une fois enregistré, le fichier fait foi : le jeu de test ne change pas d'une exécution, d'une
    machine ou d'une version de scikit-learn à l'autre. Garde-fou : le découpage doit couvrir
    exactement les comptes fournis.
    """
    if chemin.exists():
        decoupage = charger_decoupage(chemin)
    else:
        decoupage = decouper(clients)
        decoupage.to_csv(chemin, index=False, lineterminator="\n")
    if set(decoupage["client_id"]) != set(clients["client_id"]):
        raise ValueError(f"{chemin.name} ne couvre pas exactement les comptes fournis")
    return decoupage


def extraire(clients: pd.DataFrame, decoupage: pd.DataFrame, jeu: str) -> pd.DataFrame:
    """Comptes appartenant au jeu demandé (`ENTRAINEMENT` ou `TEST`).

    L'identifiant est en colonne dans silver et en index dans les tables gold, où il n'est pas une
    variable explicative. Les deux formes sont acceptées, et chacune garde sa mise en forme.

    Garde-fou : un compte absent du découpage lève une erreur plutôt que d'être écarté en silence.
    """
    if jeu not in (ENTRAINEMENT, TEST):
        raise ValueError(f"jeu inconnu : {jeu!r}")
    en_colonne = "client_id" in clients.columns
    identifiants = clients["client_id"] if en_colonne else clients.index.to_series()
    absents = ~identifiants.isin(decoupage["client_id"])
    if absents.any():
        raise ValueError(f"{int(absents.sum())} compte(s) absent(s) du découpage")
    ids = decoupage.loc[decoupage["jeu"] == jeu, "client_id"]
    extrait = clients[identifiants.isin(ids).to_numpy()]
    return extrait.reset_index(drop=True) if en_colonne else extrait
