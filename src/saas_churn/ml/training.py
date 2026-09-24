"""Comparaison et réglage des modèles de résiliation et de valeur vie client, exécutable sans
notebook — C4/C5/C9.

Le notebook montre les preuves ; c'est ce module qui fait le travail, et c'est lui qui tournera en
exploitation pour un réentraînement périodique. Comme `data/preparation.py` pour la couche gold,
un seul chemin de code sert le notebook et la commande — une divergence entre les deux serait une
promesse de reproductibilité rompue.

La cible secondaire `valeur_vie_client_eur` (régression, `comparer_clv`) suit un protocole plus
court que la cible principale (8.7, sous-partie compacte) : pas de réglage à budget égal, une
seule comparaison à réglages par défaut.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path

import pandas as pd
from sklearn.base import BaseEstimator
from sklearn.dummy import DummyClassifier, DummyRegressor

from saas_churn import config
from saas_churn.data import manifeste
from saas_churn.data.decoupage import ENTRAINEMENT, charger_decoupage, extraire
from saas_churn.ml import evaluation, pipelines, tuning

# Les deux références à battre (8.3) : le plancher arithmétique, et ce qu'un responsable de
# comptes peut déjà faire avec un tableur, sans modèle.
REFERENCES = {
    "triviale": lambda: DummyClassifier(strategy="prior"),
    "regle_une_variable": lambda: evaluation.RegleUneVariable(),
}

# La référence à battre pour la valeur vie client (8.7) : la moyenne du jeu d'entraînement, sans
# aucune variable explicative — pas enveloppée en log, pour rester la moyenne arithmétique promise.
REFERENCES_CLV = {
    "moyenne": lambda: DummyRegressor(strategy="mean"),
}


def _entrainement_seul(gold: pd.DataFrame) -> pd.DataFrame:
    """Comptes d'entraînement de la table gold reçue, d'après le découpage versionné."""
    decoupage = charger_decoupage()
    return extraire(gold, decoupage, ENTRAINEMENT)


def comparer(
    n_plis: int = evaluation.N_PLIS,
    n_repetitions: int = 1,
    suivi: bool = True,
    gold: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Deux références et trois familles, réglages par défaut — même protocole pour toutes.

    `n_repetitions > 1` (8.5.4, approfondissement) : validation croisée répétée, résumée par
    `evaluation.resumer` — le résultat a la même forme qu'avec une seule répétition.
    """
    gold = gold if gold is not None else pd.read_parquet(config.GOLD_CHURN)
    entrainement = _entrainement_seul(gold)
    familles = {**REFERENCES, **pipelines.FAMILLES}
    return evaluation.resumer(
        evaluation.evaluer(
            entrainement, familles, n_plis=n_plis, n_repetitions=n_repetitions, suivi=suivi
        )
    )


def comparer_clv(
    n_plis: int = evaluation.N_PLIS,
    suivi: bool = True,
    gold: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """La référence (moyenne) et les trois familles de régression, réglages par défaut — 8.7,
    sous-partie compacte : pas de réglage à budget égal, une seule validation croisée non
    stratifiée (cible continue)."""
    gold = gold if gold is not None else pd.read_parquet(config.GOLD_CLV)
    entrainement = _entrainement_seul(gold)
    familles = {**REFERENCES_CLV, **pipelines.FAMILLES_REGRESSION}
    return evaluation.comparer(
        entrainement,
        familles,
        cible=config.TARGET_REGRESSION,
        n_plis=n_plis,
        suivi=suivi,
        metriques=evaluation.METRIQUES_REGRESSION,
        stratifie=False,
    )


def entrainer_final(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    suivi: bool = True,
) -> tuple[BaseEstimator, evaluation.Suivi]:
    """Ajuste le modèle final sur **tous** les comptes d'entraînement — un run suivi (9.8).

    Ce modèle n'est aucun des modèles de la validation croisée, qui n'ont vu chacun que quatre
    cinquièmes des comptes : ceux-ci ont servi à mesurer et à décider, celui-ci sert à scorer. Le
    coût de l'ajustement (durée, énergie) est mesuré comme celui de tout autre. Refuse une table
    contenant un compte du jeu de test. La sérialisation du modèle n'est pas ici.
    """
    decoupage_table = decoupage_table if decoupage_table is not None else charger_decoupage()
    evaluation.verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    modele = fabrique()
    parametres = {
        "famille": "modele-final",
        "n_comptes": len(table),
        "empreinte_gold": manifeste.empreinte_table(table),
    }
    with evaluation.suivre("modele-final", parametres, actif=suivi) as suivi_final:
        modele.fit(X, y)
    return modele, suivi_final


def regler(
    n_essais: int = tuning.N_ESSAIS,
    n_plis: int = evaluation.N_PLIS,
    suivi: bool = True,
    gold: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Budget égal par famille — meilleurs hyperparamètres et meilleure précision moyenne."""
    gold = gold if gold is not None else pd.read_parquet(config.GOLD_CHURN)
    entrainement = _entrainement_seul(gold)
    lignes = {}
    for nom in pipelines.FAMILLES:
        etude = tuning.regler(
            entrainement, nom, n_essais=n_essais, n_plis=n_plis, suivi=suivi
        )
        lignes[nom] = {"meilleure_precision_moyenne": etude.best_value, **etude.best_params}
    return pd.DataFrame(lignes).T


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-train`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-train",
        description="Compare les familles de modèles de résiliation, avec ou sans réglage.",
    )
    analyseur.add_argument(
        "--etape",
        required=True,
        choices=["comparaison", "reglage", "comparaison-clv"],
        help="« comparaison » : deux références et trois familles à réglages par défaut ; "
        "« reglage » : budget égal par famille, avant de choisir ; "
        "« comparaison-clv » : cible secondaire (valeur vie client), sous-partie compacte (8.7)",
    )
    analyseur.add_argument("--n-essais", type=int, default=tuning.N_ESSAIS)
    analyseur.add_argument("--n-plis", type=int, default=evaluation.N_PLIS)
    analyseur.add_argument(
        "--n-repetitions",
        type=int,
        default=1,
        help="répétitions de la validation croisée (comparaison approfondie, 8.5.4)",
    )
    analyseur.add_argument("--sans-suivi", action="store_true")
    analyseur.add_argument("--destination", type=Path, default=None)
    options = analyseur.parse_args(arguments)

    if options.etape == "comparaison":
        resultats = comparer(
            n_plis=options.n_plis,
            n_repetitions=options.n_repetitions,
            suivi=not options.sans_suivi,
        )
    elif options.etape == "comparaison-clv":
        resultats = comparer_clv(n_plis=options.n_plis, suivi=not options.sans_suivi)
    else:
        resultats = regler(
            n_essais=options.n_essais, n_plis=options.n_plis, suivi=not options.sans_suivi
        )

    destination = options.destination or (config.REPORTS_DIR / f"{options.etape}_modeles.csv")
    destination.parent.mkdir(parents=True, exist_ok=True)
    resultats.to_csv(destination)
    print(resultats)
    print(f"{destination} écrit")
    return 0
