"""Scoring d'un lot de comptes : la liste mensuelle des CSM — C6 (10.3, 10.4, 10.6).

Deux niveaux, pour que l'API et la commande donnent les mêmes chiffres par le même code :

- `scorer_comptes` note des comptes **indépendamment les uns des autres** : probabilité de
  résiliation, centile dans la distribution de référence, raisons du score, valeur vie client
  estimée. Un compte seul peut être noté ainsi (`app.py`).
- `scorer_lot` y ajoute ce qui n'existe **que pour un lot** : le rang, et donc la décision de
  contacter. La règle d'exploitation de 9.8 est un rang (les X % de comptes les mieux classés du
  lot) : un compte isolé n'a pas de rang, et rien ne dit à lui seul qu'il faut le contacter.

Les explications ne demandent aucun compte d'entraînement : voir `explain.contributions_depuis_
reference`.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from saas_churn import config
from saas_churn.ml import evaluation, explain
from saas_churn.serving import model

N_RAISONS = 3
DECIMALES = {"probabilite": 6, "centile_reference": 1, "valeur_vie_client_estimee": 2}


def _valeur(valeur: object) -> str:
    return "manquant" if pd.isna(valeur) else str(valeur)


def _raisons(contributions: pd.Series, brutes: pd.Series) -> list[str | None]:
    """Les `N_RAISONS` variables qui poussent le plus le risque **vers le haut** (contribution
    strictement positive), avec leur valeur brute et ce qu'elles ajoutent, en log-cotes. Un compte
    peut en avoir moins de trois, voire aucune : les cases restantes sont vides."""
    plus_fortes = contributions[contributions > 0].nlargest(N_RAISONS)
    raisons = [
        f"{variable} = {_valeur(brutes[variable])} ({contribution:+.2f})"
        for variable, contribution in plus_fortes.items()
    ]
    return raisons + [None] * (N_RAISONS - len(raisons))


def scorer_comptes(modeles: model.Modeles, lot: pd.DataFrame) -> pd.DataFrame:
    """Probabilité, centile, raisons et valeur vie client estimée de chaque compte du lot.

    `lot` est une table de scoring : même colonnes, dans le même ordre, que la table
    d'entraînement moins la cible, l'identifiant en index. Toute autre forme est refusée.
    """
    churn, clv = modeles.churn, modeles.clv
    churn.verifier(lot)
    clv.verifier(lot)
    if churn.moyenne_transformee is None or churn.quantiles_reference is None:
        raise model.ArtefactInvalide("l'artefact de résiliation n'a pas ses données de référence")

    probabilites = churn.modele.predict_proba(lot)[:, 1]  # type: ignore[attr-defined]
    contributions, _ = explain.contributions_depuis_reference(
        churn.modele, churn.moyenne_transformee, lot  # type: ignore[arg-type]
    )
    raisons = [
        _raisons(contributions.loc[compte], lot.loc[compte]) for compte in lot.index
    ]
    resultat = pd.DataFrame(
        {
            "client_id": lot.index,
            "probabilite": probabilites,
            "centile_reference": model.centile(probabilites, churn.quantiles_reference),
        }
    )
    for i in range(N_RAISONS):
        resultat[f"raison_{i + 1}"] = [r[i] for r in raisons]
    resultat["valeur_vie_client_estimee"] = clv.modele.predict(lot)  # type: ignore[attr-defined]
    resultat["version_modele"] = churn.version
    return resultat


def arrondir(resultat: pd.DataFrame) -> pd.DataFrame:
    """Arrondi d'affichage, appliqué à la sortie : le rang se calcule sur les valeurs exactes."""
    return resultat.round(DECIMALES)


def nombre_a_contacter(n_comptes: int, part: float) -> int:
    """`round(part × n)`, la demie arrondie au-dessus (et non « au pair » comme `round`)."""
    if not 0 < part <= 1:
        raise ValueError(f"part de portefeuille hors de ]0 ; 1] : {part}")
    return int(np.floor(part * n_comptes + 0.5))


def scorer_lot(
    modeles: model.Modeles,
    lot: pd.DataFrame,
    date_extraction: str,
    part: float = config.PART_CAPACITE,
) -> pd.DataFrame:
    """La liste des CSM : les comptes du lot classés du plus au moins risqué, et les `part` premiers
    signalés à contacter.

    Les ex æquo au niveau de la coupure se départagent par `client_id` : la liste est
    déterministe. Avec des probabilités continues le cas est improbable, mais il est possible.
    """
    resultat = scorer_comptes(modeles, lot)
    resultat = resultat.sort_values(
        ["probabilite", "client_id"], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)
    resultat.insert(1, "rang", np.arange(1, len(resultat) + 1))
    resultat.insert(
        2, "a_contacter", resultat["rang"] <= nombre_a_contacter(len(resultat), part)
    )
    resultat["date_extraction"] = date_extraction
    return arrondir(resultat)


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-score`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-score", description="Score un lot de comptes et écrit la liste des CSM."
    )
    analyseur.add_argument(
        "--lot", type=Path, required=True, help="table de scoring produite par churn-prepare"
    )
    analyseur.add_argument(
        "--date-extraction", required=True, help="date de l'instantané, au format AAAA-MM-JJ"
    )
    analyseur.add_argument(
        "--part",
        type=float,
        default=config.PART_CAPACITE,
        help="part du portefeuille contactée (défaut : config.PART_CAPACITE)",
    )
    analyseur.add_argument("--destination", type=Path, default=None, help="fichier CSV produit")
    analyseur.add_argument("--sans-suivi", action="store_true")
    options = analyseur.parse_args(arguments)

    modeles = model.charger_tous()
    lot = pd.read_parquet(options.lot)
    with evaluation.suivre(
        "scoring",
        {"n_comptes": len(lot), "part": options.part, "version_modele": modeles.churn.version},
        actif=not options.sans_suivi,
    ):
        liste = scorer_lot(modeles, lot, options.date_extraction, options.part)

    destination = options.destination or (
        config.SCORES_DIR / f"liste_csm_{options.date_extraction}.csv"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    liste.to_csv(destination, index=False, encoding="utf-8")
    print(
        f"{destination} : {len(liste)} comptes, {int(liste['a_contacter'].sum())} à contacter "
        f"(modèle {modeles.churn.version})"
    )
    return 0
