"""Exclusions par cas d'usage : ce qui ne doit pas entrer dans un modèle, et pourquoi — C3.

Chaque colonne retirée l'est pour un motif nommé, énoncé ici une fois et repris tel quel dans le
notebook : le tableau de justification est produit à partir de ce module, il n'est pas recopié.

L'identifiant du compte passe en **index** plutôt qu'en colonne. La distinction n'est pas
cosmétique : une table gold n'expose alors que la cible et les variables explicatives, si bien
qu'un identifiant ne peut pas être sélectionné par mégarde, tout en restant disponible pour
rattacher un score à un client.

Les deux cas d'usage s'excluent mutuellement. La résiliation ne peut pas être prédite à partir de
la valeur vie client, cumulée sur toute la relation ; et la valeur vie client ne peut pas être
prédite à partir de la résiliation, connue seulement à l'échéance. La règle vaut dans les deux
sens, ce qui est facile à oublier sur la seconde cible.
"""

from __future__ import annotations

import pandas as pd

from saas_churn import config
from saas_churn.data import cleaning

IDENTIFIANT = config.IDENTIFIER_COLS[0]

_FUITE_SANTE = (
    "fuite — calculée en fin de période, elle décrit l'issue plutôt que ce qui la précède"
)
_FUITE_COMMENTAIRE = (
    "fuite — date de rédaction inconnue, et quatre libellés se comportent comme l'issue"
)
_SANS_APPORT_SOUSCRIPTION = (
    "sans apport — déductible de l'ancienneté, et une date brute ne se généralise pas au-delà "
    "de la période d'entraînement"
)
_SANS_APPORT_EXTRACTION = "sans apport — constante sur un instantané"
_LIGNAGE = "lignage — numéro de ligne du fichier source, conservé jusqu'à silver"

EXCLUSIONS_CHURN = {
    "sante_compte_fin_periode": _FUITE_SANTE,
    "valeur_vie_client_eur": "fuite — valeur cumulée, connue a posteriori ; cible du second cas",
    "commentaire_csm": _FUITE_COMMENTAIRE,
    "date_souscription": _SANS_APPORT_SOUSCRIPTION,
    "date_extraction": _SANS_APPORT_EXTRACTION,
    "_ligne_source": _LIGNAGE,
}

EXCLUSIONS_CLV = {
    "sante_compte_fin_periode": _FUITE_SANTE,
    "churn": "fuite symétrique — l'issue à l'échéance n'est connue qu'après coup",
    "commentaire_csm": _FUITE_COMMENTAIRE,
    "date_souscription": _SANS_APPORT_SOUSCRIPTION,
    "date_extraction": _SANS_APPORT_EXTRACTION,
    "_ligne_source": _LIGNAGE,
}


def appliquer(table: pd.DataFrame, exclusions: dict[str, str]) -> pd.DataFrame:
    """Passe l'identifiant en index et retire les colonnes exclues.

    Garde-fou : une colonne attendue et absente arrête le traitement, sauf s'il s'agit d'une
    colonne de fin de période, qu'un lot à scorer ne porte pas. Une exclusion silencieuse qui ne
    s'applique plus — colonne renommée, table déjà filtrée — laisserait croire qu'une protection
    est en place alors qu'elle ne l'est pas.
    """
    attendues = [IDENTIFIANT, *exclusions]
    absentes = [colonne for colonne in attendues if colonne not in table.columns]
    inattendues = [c for c in absentes if c not in cleaning.COLONNES_FIN_DE_PERIODE]
    if inattendues:
        raise ValueError(f"colonne(s) à exclure absente(s) de la table : {inattendues}")
    retirees = [colonne for colonne in exclusions if colonne in table.columns]
    gold = table.set_index(IDENTIFIANT).drop(columns=retirees)
    # Index en chaînes Python : le type `string` de pandas n'est pas restitué à la relecture d'un
    # parquet, et la table relue différerait alors de la table écrite.
    gold.index = gold.index.astype(object)
    return gold


def justifier(exclusions: dict[str, str]) -> pd.DataFrame:
    """Tableau colonne / motif, destiné à être affiché tel quel dans le notebook."""
    motifs = pd.Series(exclusions, name="motif de l'exclusion")
    motifs.index.name = "colonne"
    return motifs.to_frame()
