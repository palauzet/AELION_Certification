"""Recalculs déterministes et variables construites — couche gold, C3.

Ce module ne contient que des transformations **ligne à ligne, déterministes et sans état** :
le résultat d'une ligne ne dépend que de cette ligne et du catalogue des formules. Aucune
statistique n'y est apprise — ni médiane, ni fréquence, ni échelle. Ce qui s'apprend appartient
au pipeline de modélisation, ajusté sur les seuls comptes d'entraînement. C'est ce qui garantit
qu'aucune fuite ne passe par la préparation, et pourquoi cette couche est indifférente au
découpage entraînement / test.

Le catalogue n'a qu'une ligne par formule : ses colonnes reprises telles quelles seraient
redondantes avec `plan`. Elles servent donc au calcul des écarts entre ce qui est **contracté**
et ce qui est **réalisé**, puis sont retirées.
"""

from __future__ import annotations

import pandas as pd

from saas_churn import config
from saas_churn.data import leakage

# Colonnes du catalogue nécessaires aux variables construites.
COLONNES_CATALOGUE = ("prix_mensuel_par_siege_eur", "sla_reponse_h")

VARIABLES_CONSTRUITES = ("ecart_sla_h", "ratio_mrr", "part_fonctionnalites")

# `taux_adoption_pct` est fourni arrondi au dixième : les valeurs recalculées le sont aussi,
# faute de quoi les lignes complétées se distingueraient des autres à leur seule précision.
DECIMALES_TAUX = 1


def joindre_catalogue(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Ajoute les colonnes du catalogue utiles au calcul, appariées sur `plan`.

    Garde-fou : toute formule absente du catalogue, ou manquante, arrête le traitement. Une
    ligne non appariée produirait silencieusement des variables construites vides.
    """
    if clients["plan"].isna().any():
        raise ValueError(f"plan manquant sur {int(clients['plan'].isna().sum())} ligne(s)")
    inconnus = sorted(set(clients["plan"]) - set(plans["plan"]))
    if inconnus:
        raise ValueError(f"plan absent du catalogue : {inconnus}")
    catalogue = plans.set_index("plan")[list(COLONNES_CATALOGUE)]
    return clients.join(catalogue, on="plan")


def recalculer_taux_adoption(clients: pd.DataFrame) -> pd.DataFrame:
    """Complète `taux_adoption_pct` manquant par 100 × utilisateurs actifs / sièges souscrits.

    Ce n'est pas une imputation : les contrôles de cohérence ont vérifié la formule sur toutes
    les valeurs présentes, sans violation. La valeur est donc retrouvée, pas estimée, et aucune
    autre ligne n'intervient dans le calcul.
    """
    calcule = 100 * clients["utilisateurs_actifs"] / clients["sieges_souscrits"]
    complete = clients["taux_adoption_pct"].fillna(calcule.round(DECIMALES_TAUX))
    return clients.assign(taux_adoption_pct=complete)


def ajouter_variables_construites(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Trois écarts entre le contracté et le réalisé, explorés lors de l'analyse exploratoire.

    - `ecart_sla_h` : délai de réponse réel moins SLA contractuel — un support en retard sur
      son engagement ;
    - `ratio_mrr` : revenu réel rapporté au tarif catalogue — une remise ou un tarif négocié ;
    - `part_fonctionnalites` : fonctionnalités utilisées sur fonctionnalités incluses.

    Une valeur manquante dans un ingrédient donne une variable construite manquante : elle n'est
    pas comblée ici, le comblement appartient au pipeline.
    """
    avec_catalogue = joindre_catalogue(clients, plans)
    # Le catalogue porte des entiers nullables ; le calcul se fait en flottants ordinaires.
    prix = avec_catalogue["prix_mensuel_par_siege_eur"].astype("float64")
    sla = avec_catalogue["sla_reponse_h"].astype("float64")
    return clients.assign(
        ecart_sla_h=clients["delai_reponse_support_h"] - sla,
        ratio_mrr=clients["revenu_mensuel_recurrent_eur"] / (prix * clients["sieges_souscrits"]),
        part_fonctionnalites=clients["fonctionnalites_utilisees"]
        / clients["fonctionnalites_total"],
    )


def preparer(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Silver enrichi : taux d'adoption complété et variables candidates, sans exclusion.

    Cette table intermédiaire porte encore toutes les colonnes de la source. Les exclusions sont
    propres à chaque cas d'usage et n'interviennent qu'ensuite.
    """
    return ajouter_variables_construites(recalculer_taux_adoption(clients), plans)


def construire_gold_churn(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Table prête pour le modèle de résiliation : cible `churn` et variables explicatives."""
    return leakage.appliquer(preparer(clients, plans), leakage.EXCLUSIONS_CHURN)


def construire_gold_clv(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Table prête pour le modèle de valeur vie client, cible `valeur_vie_client_eur`."""
    return leakage.appliquer(preparer(clients, plans), leakage.EXCLUSIONS_CLV)


def construire_lot_scoring(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Lot de comptes à scorer : exactement les variables de `gold/churn`, sans la cible.

    Un lot à scorer n'a pas de cible — l'issue n'a pas encore eu lieu. Si le fichier en porte
    tout de même une, cas d'un extrait passé rejoué, elle est retirée : la table doit être la
    même dans les deux cas, faute de quoi le modèle recevrait en exploitation autre chose que ce
    sur quoi il a appris.
    """
    lot = leakage.appliquer(preparer(clients, plans), leakage.EXCLUSIONS_CHURN)
    cible = config.TARGET_CLASSIFICATION
    return lot.drop(columns=cible) if cible in lot.columns else lot
