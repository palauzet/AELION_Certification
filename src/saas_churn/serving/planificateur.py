"""Le planificateur : une boucle qui appelle le cycle à intervalle régulier — C7 (11.3).

Une boucle de quelques dizaines de lignes, sans binaire téléchargé ni processus `cron` : un
intervalle, un appel à `cycle.executer_en_attente`, un arrêt propre sur `SIGTERM` (l'arrêt d'un
conteneur) et `SIGINT`, et un journal d'une ligne par passage sur la sortie standard, que
`docker compose logs` lit directement.

Il est **remplaçable** : le cycle étant idempotent, n'importe quel ordonnanceur du client (cron, le
planificateur de tâches de Windows, Airflow, Control-M) peut appeler `churn-cycle` à sa place, sans
rien changer d'autre. Lancé chaque jour, ce service ne produit qu'une liste par mois.
"""

from __future__ import annotations

import argparse
import signal
import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from saas_churn import config
from saas_churn.serving import cycle

INTERVALLE_DEFAUT_S = 86_400


def _journal(message: str) -> None:
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}", flush=True)


def passage(entree: Path, sorties: Path, part: float) -> None:
    """Un passage : traite ce qui est en attente, et dit ce qu'il a trouvé."""
    try:
        rapports, attente = cycle.executer_en_attente(entree, sorties, part)
    except Exception as erreur:  # noqa: BLE001 — une erreur ne doit pas arrêter le planificateur
        _journal(f"cycle en échec : {type(erreur).__name__} : {erreur}")
        return
    for rapport in rapports:
        detail = f" ({rapport['message']})" if rapport["statut"] == "refuse" else ""
        _journal(f"{rapport['fichier']} : {rapport['statut']}{detail}")
    for fichier in attente.conflits:
        _journal(f"{fichier.name} : conflit, une liste existe déjà pour cette date")
    for fichier in attente.ignores:
        _journal(f"{fichier.name} : ignoré, nom non conforme")
    if not rapports and not attente.conflits:
        _journal("rien à faire")


def boucle(
    intervalle_s: float, entree: Path, sorties: Path, part: float, une_fois: bool = False
) -> None:
    """Appelle le cycle à intervalle régulier jusqu'à un signal d'arrêt, ou une seule fois."""
    arret = threading.Event()
    if threading.current_thread() is threading.main_thread():
        for signal_arret in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signal_arret, lambda *_: arret.set())
    _journal(f"planificateur démarré (intervalle {intervalle_s:.0f} s, entrée {entree})")
    while not arret.is_set():
        passage(entree, sorties, part)
        if une_fois:
            return
        arret.wait(intervalle_s)
    _journal("planificateur arrêté")


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-planificateur`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-planificateur", description="Appelle le cycle mensuel à intervalle régulier."
    )
    analyseur.add_argument("--intervalle-s", type=float, default=INTERVALLE_DEFAUT_S)
    analyseur.add_argument("--entree", type=Path, default=config.ENTREE_DIR)
    analyseur.add_argument("--sorties", type=Path, default=config.SCORES_DIR)
    analyseur.add_argument("--part", type=float, default=config.PART_CAPACITE)
    analyseur.add_argument("--une-fois", action="store_true", help="un seul passage, puis arrêt")
    options = analyseur.parse_args(arguments)
    boucle(options.intervalle_s, options.entree, options.sorties, options.part, options.une_fois)
    return 0
