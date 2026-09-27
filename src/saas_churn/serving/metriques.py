"""Métriques d'exploitation au format Prometheus — C7, C9 (11.8).

Deux sources, deux mécanismes :

- **le cycle mensuel**, qui dure quelques secondes : Prometheus, qui vient collecter à intervalle
  régulier, ne le verrait pas. Le cycle **pousse** donc ses métriques en fin d'exécution vers une
  Pushgateway, où Prometheus les collecte. La poussée **ajoute** (`pushadd`) plutôt qu'elle ne
  remplace : un cycle refusé ne doit pas effacer l'horodatage du dernier succès.
- **l'API**, qui tourne en continu, expose `/metrics` directement (compteur de requêtes par point
  d'entrée et par statut, histogramme de latence).

Conventions de nommage Prometheus : préfixe `churn_`, unité en suffixe (`_secondes`, `_wh`),
`_total` pour un compteur.

**Aucune étiquette ne porte un identifiant de compte** : ce serait une donnée par compte dans un
système de supervision, et une cardinalité qui croît sans borne. Les seules étiquettes sont le
point d'entrée (le *modèle* de chemin, `/compte/{client_id}`, jamais le chemin reçu), le statut, le
quantile, la colonne et la version. Les valeurs du rapport de cycle sont des agrégats.

Le suivi s'efface devant le calcul : une Pushgateway injoignable produit un avertissement, jamais
un échec du cycle, dont le rapport JSON reste la source de vérité.
"""

from __future__ import annotations

import time
import warnings
from typing import Any

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    pushadd_to_gateway,
)

JOB_CYCLE = "cycle_mensuel"
QUANTILES = ("0.1", "0.5", "0.9")

# Registre de l'API : un registre dédié, pour ne pas exposer les métriques du processus par défaut
# et pour que les tests le lisent sans dépendre de l'état global.
REGISTRE_API = CollectorRegistry()
REQUETES = Counter(
    "churn_api_requetes_total",
    "Requêtes reçues par l'API, par point d'entrée et par statut HTTP",
    ["point_dentree", "statut"],
    registry=REGISTRE_API,
)
LATENCE = Histogram(
    "churn_api_latence_secondes",
    "Durée de traitement d'une requête, par point d'entrée",
    ["point_dentree"],
    registry=REGISTRE_API,
)


def enregistrer_requete(point_dentree: str, statut: int, duree_s: float) -> None:
    """Compte une requête de l'API et observe sa durée, par modèle de chemin et par statut."""
    REQUETES.labels(point_dentree=point_dentree, statut=str(statut)).inc()
    LATENCE.labels(point_dentree=point_dentree).observe(duree_s)


def registre_du_cycle(rapport: dict[str, Any]) -> CollectorRegistry:
    """Les métriques d'un cycle, tirées de son rapport (des agrégats, aucun compte).

    Un cycle refusé ne publie que son statut, les lignes lues et sa durée : il n'a ni liste, ni
    scores. L'horodatage du dernier succès n'est posé que par un cycle traité.
    """
    registre = CollectorRegistry()
    traite = rapport["statut"] == "traite"

    def jauge(nom: str, aide: str, valeur: float, **etiquettes: str) -> None:
        g = Gauge(nom, aide, list(etiquettes), registry=registre)
        (g.labels(**etiquettes) if etiquettes else g).set(valeur)

    jauge(
        "churn_cycle_succes",
        "1 si le dernier cycle a été traité, 0 s'il a été refusé",
        float(traite),
    )
    if rapport.get("n_lignes_lues") is not None:
        jauge(
            "churn_cycle_lignes_lues",
            "Lignes lues dans l'export du dernier cycle",
            rapport["n_lignes_lues"],
        )
    if rapport.get("duree_s") is not None:
        jauge("churn_cycle_duree_secondes", "Durée du dernier cycle", rapport["duree_s"])
    if rapport.get("energie_wh") is not None:
        jauge(
            "churn_cycle_energie_wh",
            "Énergie estimée du dernier cycle (ordre de grandeur)",
            rapport["energie_wh"],
        )
    if not traite:
        return registre

    jauge(
        "churn_cycle_dernier_succes_horodatage_secondes",
        "Horodatage Unix du dernier cycle traité",
        time.time(),
    )
    jauge("churn_cycle_comptes_scores", "Comptes scorés au dernier cycle", rapport["n_comptes"])
    jauge(
        "churn_cycle_comptes_a_contacter", "Comptes signalés à contacter", rapport["n_a_contacter"]
    )
    jauge(
        "churn_cycle_part_au_dessus_centile_80",
        "Part des comptes dont le centile de référence est au moins 80 (environ 0,2 si les scores "
        "sont stables)",
        rapport["part_au_dessus_du_centile_80"],
    )
    quantiles = Gauge(
        "churn_cycle_probabilite_quantile",
        "Quantile de la probabilité de résiliation du lot",
        ["quantile"],
        registry=registre,
    )
    for q, valeur in zip(QUANTILES, rapport["quantiles_probabilite"], strict=True):
        quantiles.labels(quantile=q).set(valeur)
    manquants = Gauge(
        "churn_cycle_taux_manquants",
        "Part de valeurs manquantes par colonne du lot",
        ["colonne"],
        registry=registre,
    )
    for colonne, taux in rapport["taux_manquants"].items():
        manquants.labels(colonne=colonne).set(taux)
    info = Gauge(
        "churn_cycle_info",
        "Date d'extraction et version du modèle du dernier cycle traité",
        ["date_extraction", "version_modele"],
        registry=registre,
    )
    info.labels(
        date_extraction=rapport["date_extraction"], version_modele=rapport["version_modele"]
    ).set(1)
    return registre


def pousser_cycle(rapport: dict[str, Any], adresse: str | None) -> bool:
    """Pousse les métriques du cycle vers la Pushgateway ; rend vrai si elles sont parties.

    Sans adresse, ne fait rien. Une Pushgateway injoignable n'interrompt rien : un avertissement,
    le rapport JSON restant la référence.
    """
    if not adresse:
        return False
    try:
        pushadd_to_gateway(adresse, job=JOB_CYCLE, registry=registre_du_cycle(rapport), timeout=5)
    except Exception as erreur:  # noqa: BLE001 — la supervision ne doit jamais faire échouer le cycle
        warnings.warn(f"Pushgateway injoignable ({adresse}) : {erreur}", stacklevel=2)
        return False
    return True
