"""Chargement des jeux de données bruts (CSV clients + catalogue des plans) — C3.

Couche bronze : les fichiers fournis sont lus tels quels, **tout en texte** et sans
inférence de types. Une conversion automatique de pandas (cellules vides changées en
NaN sans trace, « 42,9 » laissé en texte à côté de nombres convertis) serait une
transformation non documentée : la couche bronze montre les défauts tels qu'ils sont.
Les conversions relèvent de la couche silver (`saas_churn.data.cleaning`).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from saas_churn import config

COLONNE_LIGNE_SOURCE = "_ligne_source"


def _charger_csv(chemin: Path) -> pd.DataFrame:
    """Lit un CSV fourni tout en texte et ajoute son numéro de ligne d'origine.

    `_ligne_source` est le numéro de ligne dans le fichier : l'en-tête occupe la ligne 1,
    la première donnée la ligne 2. La correspondance suppose qu'aucun champ ne contient
    de saut de ligne et qu'aucune ligne n'est vide — vérifié sur les fichiers réels par
    les tests.
    """
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding=config.BRONZE_ENCODING)
    df.insert(0, COLONNE_LIGNE_SOURCE, df.index + 2)
    return df


def depuis_enregistrements(enregistrements: list[dict[str, str | None]]) -> pd.DataFrame:
    """Table bronze construite à partir d'enregistrements au format du CSV source (API, 10.5).

    Rend **exactement** la forme de `charger_clients` : tout en texte, une valeur absente devient
    la chaîne vide, et `_ligne_source` numérote comme le ferait un fichier (l'en-tête est la ligne
    1). Un second chemin de préparation, même « simplifié », divergerait en silence : cette
    fonction ne fait que remettre les enregistrements dans la forme d'un fichier lu, puis la
    chaîne habituelle prend le relais.
    """
    df = pd.DataFrame(enregistrements, dtype=str).fillna("")
    df.insert(0, COLONNE_LIGNE_SOURCE, df.index + 2)
    return df


def charger_clients(chemin: Path = config.BRONZE_CLIENTS) -> pd.DataFrame:
    """Jeu principal, ou l'échantillon en passant `config.BRONZE_CLIENTS_SAMPLE`."""
    return _charger_csv(chemin)


def charger_plans(chemin: Path = config.BRONZE_PLANS) -> pd.DataFrame:
    """Catalogue des plans."""
    return _charger_csv(chemin)
