"""Les pages pour les CSM : la liste du mois et la fiche d'un compte — C6, C7 (11.5).

Deux vues, deux publics (11.3) : Grafana s'adresse à l'exploitation (le système fonctionne-t-il,
que coûte-t-il ?) ; ces pages s'adressent aux CSM et à leur responsable (quels comptes contacter, et
pourquoi ?). Elles sont servies par l'API : aucun service de plus, aucun framework côté navigateur.

**La fiche d'un compte recalcule ses contributions** à partir du lot préparé que le cycle conserve
(`lot_<date>.parquet`), par le même code qu'en 10.4 (`explain.contributions_depuis_reference`) : la
moyenne de référence de l'artefact suffit, aucun compte d'entraînement n'est requis. Si la liste a
été produite par un autre modèle que celui que l'API sert, la page le dit au lieu de mêler deux
versions.

Chaque page rappelle que **les raisons sont ce que le modèle a retenu, non des causes** : des pistes
de conversation avec le client, la décision de contacter revenant au CSM (2.1, 4.10).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from jinja2 import Environment, PackageLoader, select_autoescape

from saas_churn.ml import explain
from saas_churn.serving import cycle, model, scoring

ENV = Environment(
    loader=PackageLoader("saas_churn.serving", "gabarits"),
    autoescape=select_autoescape(["html"]),
)

_MOTIF_LISTE = re.compile(r"^liste_csm_(\d{4}-\d{2}-\d{2})\.csv$")


def _pourcentage(probabilite: float) -> str:
    return f"{probabilite * 100:.1f} %".replace(".", ",")


def _euros(valeur: float) -> str:
    return f"{valeur:,.0f} €".replace(",", " ")


def _decimal(valeur: float, decimales: int = 1) -> str:
    return f"{valeur:.{decimales}f}".replace(".", ",")


ENV.filters["pourcentage"] = _pourcentage
ENV.filters["euros"] = _euros
ENV.filters["decimal"] = _decimal


def derniere_date(sorties: Path) -> str | None:
    """Date d'extraction de la liste la plus récente du dossier de sorties, ou `None`."""
    if not sorties.exists():
        return None
    dates = [m.group(1) for p in sorties.iterdir() if (m := _MOTIF_LISTE.match(p.name))]
    return max(dates) if dates else None


def charger_liste(sorties: Path, date: str) -> pd.DataFrame:
    """La liste des CSM d'une date, les identifiants lus en texte."""
    return pd.read_csv(cycle.chemin_liste(sorties, date), dtype={"client_id": str})


def page_liste(sorties: Path, tous: bool = False) -> str:
    """La liste la plus récente : les comptes à contacter, ou tous les comptes classés."""
    date = derniere_date(sorties)
    if date is None:
        return ENV.get_template("message.html").render(
            titre="Liste des comptes",
            message="Aucune liste n'a encore été produite. Elle apparaît après le premier cycle "
            "mensuel.",
        )
    liste = charger_liste(sorties, date)
    affichee = liste if tous else liste[liste["a_contacter"]]
    return ENV.get_template("liste.html").render(
        date=date,
        version=liste["version_modele"].iloc[0],
        n_comptes=len(liste),
        n_a_contacter=int(liste["a_contacter"].sum()),
        tous=tous,
        lignes=affichee.replace({np.nan: None}).to_dict("records"),
    )


def _barres(contributions: pd.Series, brutes: pd.Series) -> list[dict[str, Any]]:
    """Toutes les contributions du compte, de la plus forte à la plus faible en valeur absolue."""
    ordre = contributions.abs().sort_values(ascending=False).index
    maximum = float(contributions.abs().max()) or 1.0
    return [
        {
            "variable": variable,
            "valeur": scoring._valeur(brutes[variable]),  # noqa: SLF001 — même formatage que la liste
            "contribution": float(contributions[variable]),
            "largeur": max(1.0, abs(float(contributions[variable])) / maximum * 100),
            "hausse": bool(contributions[variable] > 0),
        }
        for variable in ordre
    ]


def page_compte(sorties: Path, modeles: model.Modeles, client_id: str) -> str | None:
    """La fiche d'un compte de la liste la plus récente, ou `None` s'il n'y figure pas."""
    date = derniere_date(sorties)
    if date is None:
        return ENV.get_template("message.html").render(
            titre=f"Compte {client_id}", message="Aucune liste n'a encore été produite."
        )
    liste = charger_liste(sorties, date)
    ligne = liste[liste["client_id"] == client_id]
    if ligne.empty:
        return None
    compte = ligne.replace({np.nan: None}).iloc[0].to_dict()

    barres: list[dict[str, Any]] | None = None
    base = None
    coherent = compte["version_modele"] == modeles.churn.version
    chemin_lot = cycle.chemin_lot(sorties, date)
    if coherent and chemin_lot.exists() and modeles.churn.moyenne_transformee is not None:
        lot = pd.read_parquet(chemin_lot)
        if client_id in lot.index:
            contributions, base = explain.contributions_depuis_reference(
                modeles.churn.modele, modeles.churn.moyenne_transformee, lot.loc[[client_id]]
            )
            barres = _barres(contributions.loc[client_id], lot.loc[client_id])
    return ENV.get_template("compte.html").render(
        compte=compte,
        date=date,
        n_comptes=len(liste),
        barres=barres,
        base=base,
        somme=None if barres is None else sum(b["contribution"] for b in barres),
        version_courante=modeles.churn.version,
        coherent=coherent,
    )
