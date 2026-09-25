"""Chaîne complète bronze → silver → gold, exécutable sans notebook — C3, C6.

Le notebook montre les preuves ; c'est ce module qui fait le travail, et c'est lui qui tournera
en exploitation. Deux usages, une seule chaîne :

- préparer les tables d'entraînement, cible comprise ;
- préparer un **lot de comptes à scorer**, qui n'a pas de cible — l'issue n'a pas encore eu lieu.

Les deux sorties doivent porter exactement les mêmes variables, dans le même ordre. Une
divergence de colonne, d'ordre ou de convention d'arrondi ferait recevoir au modèle, en
exploitation, autre chose que ce sur quoi il a appris ; la panne serait silencieuse. Passer par
le même code est la seule garantie qui tienne, et un test la vérifie.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from saas_churn import config
from saas_churn.data import cleaning, features, manifeste
from saas_churn.data.loaders import charger_clients, charger_plans

CONSTRUCTEURS = {
    "churn": features.construire_gold_churn,
    "clv": features.construire_gold_clv,
    "scoring": features.construire_lot_scoring,
}

DESTINATIONS = {
    "churn": config.GOLD_CHURN,
    "clv": config.GOLD_CLV,
    "scoring": config.GOLD_LOT_SCORING,
}


def construire_depuis_tables(
    sortie: str, date_extraction: str, clients: pd.DataFrame, plans: pd.DataFrame
) -> pd.DataFrame:
    """Couche silver puis table demandée, à partir de tables bronze déjà chargées.

    C'est la chaîne unique : un fichier (`construire`), un lot ou un enregistrement reçu par
    l'API (10.5) passent par les mêmes fonctions, dans le même ordre.
    """
    if sortie not in CONSTRUCTEURS:
        raise ValueError(f"sortie inconnue : {sortie!r}")
    silver_clients = cleaning.ajouter_date_extraction(
        cleaning.construire_silver_clients(clients), date_extraction
    )
    silver_plans = cleaning.construire_silver_plans(plans)
    return CONSTRUCTEURS[sortie](silver_clients, silver_plans)


def construire(
    sortie: str,
    date_extraction: str,
    chemin_clients: Path = config.BRONZE_CLIENTS,
    chemin_plans: Path = config.BRONZE_PLANS,
) -> pd.DataFrame:
    """Enchaîne le chargement, la couche silver et la table demandée.

    `date_extraction` est un paramètre et non une constante : en exploitation elle est connue à
    l'ingestion, et chaque lot porte la sienne.
    """
    return construire_depuis_tables(
        sortie, date_extraction, charger_clients(chemin_clients), charger_plans(chemin_plans)
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-prepare`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-prepare", description="Prépare une table gold à partir d'un fichier de comptes."
    )
    analyseur.add_argument(
        "--sortie",
        required=True,
        choices=sorted(CONSTRUCTEURS),
        help="table à produire ; « scoring » pour un lot sans cible",
    )
    analyseur.add_argument(
        "--date-extraction", required=True, help="date de l'instantané, au format AAAA-MM-JJ"
    )
    analyseur.add_argument("--clients", type=Path, default=config.BRONZE_CLIENTS)
    analyseur.add_argument("--plans", type=Path, default=config.BRONZE_PLANS)
    analyseur.add_argument(
        "--destination", type=Path, default=None, help="fichier parquet produit"
    )
    analyseur.add_argument(
        "--sans-manifeste",
        action="store_true",
        help="ne pas inscrire la construction au manifeste (essais, explorations)",
    )
    options = analyseur.parse_args(arguments)

    table = construire(options.sortie, options.date_extraction, options.clients, options.plans)
    destination = options.destination or DESTINATIONS[options.sortie]
    destination.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(destination)
    print(f"{destination} : {table.shape[0]} lignes, {table.shape[1]} colonnes")

    if not options.sans_manifeste:
        description = manifeste.decrire(
            table,
            options.date_extraction,
            {"clients": options.clients, "plans": options.plans},
        )
        chemin = manifeste.enregistrer(options.sortie, description)
        empreinte = str(description["empreinte"])
        print(f"{chemin} : empreinte {empreinte[:12]}…")
    return 0
