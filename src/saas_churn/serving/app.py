"""Esquisse d'API de scoring FastAPI — C6 (10.5).

Le scoring est mensuel et par lot (2.1, `scoring.scorer_lot`) : cette API ne le remplace pas, elle
sert la consultation **à la demande** de la fiche d'un compte. Quatre points d'entrée, deux pour
les outils, deux pour les personnes :

- `GET /sante` : version du modèle servi et de scikit-learn, nombre de colonnes attendues ;
- `POST /score` : un compte au **format du CSV source** (chaînes brutes, formats hétérogènes
  compris) et la date d'extraction ;
- `GET /liste` et `GET /compte/{client_id}` (11.5) : la liste du mois et la fiche d'un compte, pour
  les CSM, avec les raisons du score ;
- `GET /metrics` : les métriques de l'API au format Prometheus (11.8).

**Pas de décision « à contacter ».** La règle d'exploitation de 9.8 est un rang, une notion de
lot : un compte isolé n'a pas de rang. L'API rend la probabilité, le centile du compte dans la
distribution de référence, les raisons du score et la valeur vie client estimée ; la décision de
contacter reste celle de la liste mensuelle, et du CSM (2.1).

**Même chaîne que le lot.** Le compte reçu passe par bronze, silver, les variables construites et
les exclusions, par les mêmes fonctions que `churn-prepare` (`preparation.construire_depuis_
tables`). Un second chemin de préparation, même « simplifié », divergerait en silence. Un compte
que la chaîne refuse (modalité inconnue, date illisible, colonne absente) rend un **422** avec le
message du garde-fou, jamais une erreur serveur.

**Limites de l'esquisse, dites telles quelles** : aucune authentification, aucune journalisation
des accès, écoute sur `127.0.0.1` seulement.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import sklearn
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from saas_churn import config
from saas_churn.data import loaders, preparation
from saas_churn.serving import metriques, model, presentation, scoring


class Compte(BaseModel):
    """Un compte au format du CSV source : les 26 colonnes connues avant la décision.

    Les trois colonnes de fin de période (`churn`, `sante_compte_fin_periode`,
    `valeur_vie_client_eur`) sont **interdites** : elles n'existent pas au moment où l'on prédit.
    Toute valeur peut être absente ; c'est la chaîne de préparation, non ce schéma, qui décide de
    ce qu'elle accepte.
    """

    model_config = ConfigDict(extra="forbid")

    client_id: str
    date_souscription: str | None = None
    jour_souscription: str | None = None
    secteur: str | None = None
    pays: str | None = None
    taille_entreprise: str | None = None
    plan: str | None = None
    anciennete_mois: str | None = None
    sieges_souscrits: str | None = None
    utilisateurs_actifs: str | None = None
    taux_adoption_pct: str | None = None
    connexions_30j: str | None = None
    heures_usage_30j: str | None = None
    fonctionnalites_total: str | None = None
    fonctionnalites_utilisees: str | None = None
    nb_integrations: str | None = None
    derniere_connexion_jours: str | None = None
    tickets_support_90j: str | None = None
    delai_reponse_support_h: str | None = None
    csat: str | None = None
    retards_paiement_12m: str | None = None
    revenu_mensuel_recurrent_eur: str | None = None
    couleur_theme_interface: str | None = None
    code_datacenter: str | None = None
    groupe_experimentation: str | None = None
    commentaire_csm: str | None = None


class Requete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date_extraction: str = Field(description="Date de l'instantané, au format AAAA-MM-JJ")
    compte: Compte


class Reponse(BaseModel):
    client_id: str
    probabilite: float = Field(description="Probabilité de résiliation à l'échéance")
    centile_reference: float = Field(
        description="Position du compte, de 0 à 100, dans la distribution de référence"
    )
    raisons: list[str] = Field(
        description="Jusqu'à trois variables qui poussent le risque vers le haut"
    )
    valeur_vie_client_estimee: float = Field(description="Estimation informative, en euros")
    version_modele: str


@dataclass(frozen=True)
class Service:
    """Ce que l'API charge une fois : les deux modèles et le catalogue des plans."""

    modeles: model.Modeles
    plans: pd.DataFrame

    @classmethod
    def charger(cls) -> Service:
        return cls(model.charger_tous(), loaders.charger_plans())


def creer_app(service: Service | None = None, sorties: Path | None = None) -> FastAPI:
    """Fabrique l'application. Sans `service`, les modèles sont chargés à la première requête.

    `sorties` : le dossier où le cycle écrit ses listes (par défaut `config.SCORES_DIR`), lu par les
    pages `/liste` et `/compte/{client_id}`.
    """
    dossier_sorties = sorties if sorties is not None else config.SCORES_DIR
    app = FastAPI(
        title="Scoring de résiliation — esquisse",
        description=__doc__,
        version="0.1.0",
    )

    @app.middleware("http")
    async def instrumenter(requete: Request, suite: Any) -> Response:
        """Compte les requêtes et mesure leur durée, par **modèle de chemin**
        (`/compte/{client_id}`, jamais le chemin reçu) : aucun identifiant de compte ne devient
        une étiquette."""
        debut = time.perf_counter()
        reponse: Response = await suite(requete)
        route = requete.scope.get("route")
        point = getattr(route, "path", "inconnu")
        if point != "/metrics":
            metriques.enregistrer_requete(point, reponse.status_code, time.perf_counter() - debut)
        return reponse

    def obtenir_service() -> Service:
        if service is not None:
            return service
        if not hasattr(app.state, "service"):
            app.state.service = Service.charger()
        return app.state.service  # type: ignore[no-any-return]

    @app.get("/sante")
    def sante(s: Service = Depends(obtenir_service)) -> dict[str, Any]:
        return {
            "version_modele": s.modeles.churn.version,
            "sha256_modele": s.modeles.churn.sha256,
            "scikit_learn": sklearn.__version__,
            "colonnes_attendues": len(s.modeles.churn.colonnes),
        }

    @app.get("/metrics", include_in_schema=False)
    def exposer_metriques() -> Response:
        return Response(generate_latest(metriques.REGISTRE_API), media_type=CONTENT_TYPE_LATEST)

    @app.get("/liste", response_class=HTMLResponse)
    def liste(tous: bool = False) -> str:
        """La liste la plus récente : les comptes à contacter (`?tous=1` : tous les comptes)."""
        return presentation.page_liste(dossier_sorties, tous)

    @app.get("/compte/{client_id}", response_class=HTMLResponse)
    def compte(client_id: str, s: Service = Depends(obtenir_service)) -> str:
        """La fiche d'un compte de la liste la plus récente, avec toutes ses contributions."""
        page = presentation.page_compte(dossier_sorties, s.modeles, client_id)
        if page is None:
            raise HTTPException(status_code=404, detail=f"compte {client_id!r} absent de la liste")
        return page

    @app.post("/score", response_model=Reponse)
    def score(requete: Requete, s: Service = Depends(obtenir_service)) -> Reponse:
        try:
            lot = preparation.construire_depuis_tables(
                "scoring",
                requete.date_extraction,
                loaders.depuis_enregistrements([requete.compte.model_dump()]),
                s.plans,
            )
        except ValueError as erreur:  # garde-fou de la chaîne : le compte est refusé
            raise HTTPException(status_code=422, detail=str(erreur)) from erreur
        ligne = scoring.arrondir(scoring.scorer_comptes(s.modeles, lot)).iloc[0]
        return Reponse(
            client_id=str(ligne["client_id"]),
            probabilite=float(ligne["probabilite"]),
            centile_reference=float(ligne["centile_reference"]),
            raisons=[r for r in (ligne[f"raison_{i}"] for i in (1, 2, 3)) if isinstance(r, str)],
            valeur_vie_client_estimee=float(ligne["valeur_vie_client_estimee"]),
            version_modele=str(ligne["version_modele"]),
        )

    return app


app = creer_app()


def main() -> int:
    """Point d'entrée `churn-serve`."""
    uvicorn.run(app, host=config.SERVE_HOST, port=config.SERVE_PORT)
    return 0
