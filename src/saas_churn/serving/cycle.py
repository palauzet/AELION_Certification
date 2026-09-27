"""Le cycle mensuel d'exploitation : du fichier déposé à la liste des CSM — C6, C7 (11.4).

Un cycle traite **les fichiers déposés et pas encore traités**, et ne fait rien s'il n'y en a pas.
Lancé chaque jour par le planificateur, il ne produit donc qu'une liste par mois ; n'importe quel
ordonnanceur du client pourrait l'appeler à sa place, la commande étant la même (`churn-cycle`).

**Idempotence par date et par empreinte de fichier.** Le nom du fichier porte la date d'extraction
(`clients_AAAA-MM-JJ.csv`), et son SHA-256 l'identifie. Un cycle est fait si un rapport existe pour
cette date **et** pour cette empreinte.

- Un fichier **refusé** puis remplacé (autre empreinte) est retraité ; tant qu'il n'est pas
  remplacé, il n'est pas retenté, pour ne pas échouer chaque jour sur la même erreur.
- Un fichier **déjà traité** puis remplacé est un **conflit** : retraiter changerait une liste déjà
  livrée aux CSM. Le planificateur ne le fait jamais ; un humain le décide (`--remplacer`), et les
  anciennes sorties sont alors conservées sous un autre nom, jamais écrasées.

**Un lot défectueux est refusé en entier** (10.6) : le rapport porte le statut `refuse` et le
message du garde-fou, et aucune liste n'est écrite.

Le rapport ne contient que des agrégats (effectifs, quantiles, taux) : **aucun identifiant de
compte**. La liste et le lot préparé, eux, sont par compte : ils restent dans le dossier de sorties,
qui n'est pas versionné.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from saas_churn import config
from saas_churn.data import loaders, manifeste, preparation
from saas_churn.ml import evaluation
from saas_churn.serving import metriques, model, scoring

QUANTILES = (0.1, 0.5, 0.9)
CENTILE_SEUIL = 80


class ListeExistante(RuntimeError):
    """Une liste existe déjà pour cette date, produite depuis un autre fichier."""


def date_du_fichier(chemin: Path) -> str | None:
    """Date d'extraction portée par le nom du fichier, ou `None` si le nom n'est pas conforme."""
    correspondance = re.match(config.MOTIF_ENTREE, chemin.name)
    return correspondance.group(1) if correspondance else None


def chemin_rapport(sorties: Path, date: str) -> Path:
    """Chemin du rapport d'agrégats du cycle pour une date d'extraction."""
    return sorties / f"rapport_{date}.json"


def chemin_liste(sorties: Path, date: str) -> Path:
    """Chemin de la liste des CSM pour une date d'extraction."""
    return sorties / f"liste_csm_{date}.csv"


def chemin_lot(sorties: Path, date: str) -> Path:
    """Chemin du lot préparé, conservé pour recalculer les fiches des comptes."""
    return sorties / f"lot_{date}.parquet"


def lire_rapport(sorties: Path, date: str) -> dict[str, Any] | None:
    """Le rapport du cycle pour une date, ou `None` si aucun cycle ne l'a produit."""
    chemin = chemin_rapport(sorties, date)
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


@dataclass
class EnAttente:
    """Ce que contient le dossier d'entrée : à traiter, en conflit, ou ignoré."""

    a_traiter: list[Path] = field(default_factory=list)
    conflits: list[Path] = field(default_factory=list)
    ignores: list[Path] = field(default_factory=list)


def fichiers_en_attente(entree: Path, sorties: Path) -> EnAttente:
    """Classe les fichiers du dossier d'entrée (voir l'en-tête du module pour les règles)."""
    resultat = EnAttente()
    if not entree.exists():
        return resultat
    for chemin in sorted(p for p in entree.iterdir() if p.is_file() and p.name != ".gitkeep"):
        date = date_du_fichier(chemin)
        if date is None:
            resultat.ignores.append(chemin)
            continue
        rapport = lire_rapport(sorties, date)
        if rapport is None:
            resultat.a_traiter.append(chemin)
        elif rapport["empreinte_fichier"] == manifeste.empreinte_fichier(chemin):
            continue  # déjà fait
        elif rapport["statut"] == "refuse":
            resultat.a_traiter.append(chemin)  # le fichier refusé a été remplacé
        else:
            resultat.conflits.append(chemin)
    return resultat


def _arrondi(valeurs: Any, decimales: int) -> Any:
    return np.round(np.asarray(valeurs, dtype=float), decimales).tolist()


def _rapport_traite(
    base: dict[str, Any], lot: pd.DataFrame, liste: pd.DataFrame, n_lignes: int | None
) -> dict[str, Any]:
    """Agrégats d'un lot traité : effectifs, quantiles, part au-dessus du centile 80, manquants."""
    return {
        **base,
        "n_lignes_lues": n_lignes,
        "n_comptes": len(liste),
        "n_a_contacter": int(liste["a_contacter"].sum()),
        "quantiles_probabilite": _arrondi(np.quantile(liste["probabilite"], QUANTILES), 6),
        "part_au_dessus_du_centile_80": round(
            float((liste["centile_reference"] >= CENTILE_SEUIL).mean()), 4
        ),
        "taux_manquants": {c: round(float(v), 4) for c, v in lot.isna().mean().items()},
    }


def executer_cycle(
    fichier: Path,
    modeles: model.Modeles,
    sorties: Path = config.SCORES_DIR,
    part: float = config.PART_CAPACITE,
    plans: pd.DataFrame | None = None,
    remplacer: bool = False,
) -> dict[str, Any]:
    """Prépare, score et écrit la liste, le lot préparé et le rapport d'un fichier déposé.

    Rend le rapport. Lève `ListeExistante` si une liste existe déjà pour cette date depuis un autre
    fichier, sauf `remplacer` : les anciennes sorties sont alors conservées sous un autre nom.
    """
    date = date_du_fichier(fichier)
    if date is None:
        raise ValueError(
            f"nom de fichier non conforme : {fichier.name!r} (attendu clients_AAAA-MM-JJ.csv)"
        )
    empreinte = manifeste.empreinte_fichier(fichier)
    sorties.mkdir(parents=True, exist_ok=True)

    precedent = lire_rapport(sorties, date)
    if (
        precedent is not None
        and precedent["empreinte_fichier"] != empreinte
        and precedent["statut"] == "traite"
    ):
        if not remplacer:
            raise ListeExistante(
                f"une liste existe déjà pour {date}, produite depuis un autre fichier "
                f"({precedent['empreinte_fichier'][:12]}…) : la remplacer se décide (--remplacer)"
            )
        for ancien in (
            chemin_liste(sorties, date),
            chemin_lot(sorties, date),
            chemin_rapport(sorties, date),
        ):
            if ancien.exists():
                ancien.rename(
                    ancien.with_name(f"{ancien.name}.ancien-{precedent['empreinte_fichier'][:12]}")
                )

    plans = plans if plans is not None else loaders.charger_plans()
    base: dict[str, Any] = {
        "date_extraction": date,
        "fichier": fichier.name,
        "empreinte_fichier": empreinte,
        "version_modele": modeles.churn.version,
        "part": part,
    }
    statut, message = "traite", None
    lot = liste = None
    n_lignes: int | None = None
    with evaluation.mesurer() as suivi:
        try:
            clients = loaders.charger_clients(fichier)
            n_lignes = len(clients)
            lot = preparation.construire_depuis_tables("scoring", date, clients, plans)
            liste = scoring.scorer_lot(modeles, lot, date, part)
        except (model.ArtefactInvalide, model.ContratDeColonnes):
            raise  # un défaut du modèle ou du code, non du fichier : ce n'est pas un refus de lot
        except ValueError as erreur:  # garde-fou de la chaîne : le lot est refusé en entier
            statut, message = "refuse", str(erreur)

    if statut == "traite" and lot is not None and liste is not None:
        rapport = _rapport_traite(
            {**base, "statut": statut, "message": message}, lot, liste, n_lignes
        )
        liste.to_csv(chemin_liste(sorties, date), index=False, encoding="utf-8")
        lot.to_parquet(chemin_lot(sorties, date))
    else:
        rapport = {**base, "statut": statut, "message": message, "n_lignes_lues": n_lignes}
    rapport["duree_s"] = round(suivi.mesure["duree_s"], 3)
    if "energie_kwh" in suivi.mesure:
        rapport["energie_wh"] = round(suivi.mesure["energie_kwh"] * 1000, 4)
    chemin_rapport(sorties, date).write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    metriques.pousser_cycle(rapport, config.PUSHGATEWAY)
    return rapport


def executer_en_attente(
    entree: Path = config.ENTREE_DIR,
    sorties: Path = config.SCORES_DIR,
    part: float = config.PART_CAPACITE,
    modeles: model.Modeles | None = None,
) -> tuple[list[dict[str, Any]], EnAttente]:
    """Traite les fichiers en attente ; rend leurs rapports et la classification du dossier.

    Les modèles ne sont chargés que s'il y a quelque chose à traiter : un passage à vide est
    quasi gratuit.
    """
    attente = fichiers_en_attente(entree, sorties)
    rapports: list[dict[str, Any]] = []
    if attente.a_traiter:
        modeles = modeles if modeles is not None else model.charger_tous()
        plans = loaders.charger_plans()
        for fichier in attente.a_traiter:
            rapports.append(executer_cycle(fichier, modeles, sorties, part, plans))
    return rapports, attente


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-cycle`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-cycle",
        description="Traite les exports déposés et pas encore traités (idempotent).",
    )
    analyseur.add_argument("--entree", type=Path, default=config.ENTREE_DIR)
    analyseur.add_argument("--sorties", type=Path, default=config.SCORES_DIR)
    analyseur.add_argument("--part", type=float, default=config.PART_CAPACITE)
    analyseur.add_argument(
        "--remplacer",
        metavar="FICHIER",
        type=Path,
        default=None,
        help="retraiter ce fichier, déjà traité sous un autre contenu ; les sorties précédentes "
        "sont conservées sous un autre nom",
    )
    options = analyseur.parse_args(arguments)

    if options.remplacer is not None:
        rapport = executer_cycle(
            options.remplacer, model.charger_tous(), options.sorties, options.part, remplacer=True
        )
        print(f"{rapport['date_extraction']} : {rapport['statut']} (remplacé)")
        return 0 if rapport["statut"] == "traite" else 1

    rapports, attente = executer_en_attente(options.entree, options.sorties, options.part)
    for rapport in rapports:
        detail = f" — {rapport['message']}" if rapport["statut"] == "refuse" else ""
        print(f"{rapport['fichier']} : {rapport['statut']}{detail}")
    for fichier in attente.conflits:
        print(f"{fichier.name} : conflit, une liste existe déjà pour cette date (--remplacer)")
    for fichier in attente.ignores:
        print(f"{fichier.name} : ignoré, nom non conforme (clients_AAAA-MM-JJ.csv)")
    if not rapports and not attente.conflits:
        print("rien à faire")
    return 0
