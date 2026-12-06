"""Porte d'évaluation du modèle candidat, exécutée par l'intégration continue — C9 (13.4).

Le protocole champion / challenger de 13.4, posé avant toute mesure, appliqué à chaque modification
du dépôt :

- le **champion** est le modèle servi, tel que la fiche le décrit (`models/fiche_modeles.json`) ;
- le **candidat** est la configuration que le dépôt entraînerait (`training.CONFIGURATION_FINALE`),
  ou un challenger nommé (`CHALLENGERS`) ;
- les deux sont jugés sur les **mêmes** plis de validation croisée des comptes
  d'entraînement, jamais sur le jeu de test, déjà ouvert une fois (9.9) ;
- le candidat n'est **adoptable** que si l'écart apparié de précision moyenne a un
  intervalle à 95 % entièrement positif, s'il bat la règle à une variable (8.3), et si
  aucun écart de rappel entre segments (12.5) ne devient établi.

L'adoption reste une décision humaine : la porte dit si elle est permise. Une seule ouverture d'un
test temporel la confirme ensuite (13.4), hors de l'intégration continue.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.base import BaseEstimator

from saas_churn import config
from saas_churn.data.decoupage import ENTRAINEMENT, charger_decoupage, extraire
from saas_churn.ml import evaluation, explain, impacts, training, tuning
from saas_churn.serving import model

# Les segments de l'analyse d'équité (12.5).
SEGMENTS = ("taille_entreprise", "secteur", "pays", "plan")

# Les challengers prêts : réglés au même budget que la famille retenue (8.5.3), mêmes leurres
# exclus (9.6) pour un duel à armes égales.
CHALLENGERS: dict[str, dict[str, Any]] = {
    "boosting": {
        "famille": "boosting",
        "hyperparametres": {
            "n_estimators": 204,
            "max_depth": 2,
            "learning_rate": 0.04933917255003243,
        },
        "exclure": tuple(explain.LEURRES_PRESUMES),
    },
}

N_REPETITIONS = 5
COLONNE = "precision_moyenne"


def configuration_du_champion(fiche: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """La configuration du modèle servi, relue dans sa fiche."""
    fiche = fiche if fiche is not None else model.lire_fiche()
    description = fiche["modeles"]["churn"]
    return {
        "famille": description["famille"],
        "hyperparametres": dict(description["hyperparametres"]),
        "exclure": tuple(description["variables_exclues"]),
    }


def _normaliser(configuration: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "famille": configuration["famille"],
        "hyperparametres": dict(configuration["hyperparametres"]),
        "exclure": tuple(sorted(configuration["exclure"])),
    }


def _fabrique(configuration: Mapping[str, Any]) -> Callable[[], BaseEstimator]:
    return tuning.fabrique_reglee(
        configuration["famille"], configuration["hyperparametres"], configuration["exclure"]
    )


def _ecarts_etablis(
    table: pd.DataFrame, probabilites: pd.Series, cible: str
) -> set[tuple[str, str]]:
    """Les (variable, modalité) dont l'écart de rappel est établi après la correction de Holm."""
    y = table[cible].to_numpy()
    tables = {
        colonne: impacts.ecarts_par_segment(table, y, probabilites.to_numpy(), colonne)
        for colonne in SEGMENTS
    }
    tests = impacts.tester_ecarts_de_rappel(tables)
    return {(str(v), str(m)) for v, m in tests.index[tests["etabli"]]}


def evaluer_candidat(
    candidat: Mapping[str, Any],
    champion: Mapping[str, Any],
    gold: pd.DataFrame,
    n_plis: int = evaluation.N_PLIS,
    n_repetitions: int = N_REPETITIONS,
) -> dict[str, Any]:
    """Applique la règle d'adoption de 13.4 ; rend les mesures et le verdict."""
    cible = config.TARGET_CLASSIFICATION
    entrainement = extraire(gold, charger_decoupage(), ENTRAINEMENT)
    meme = _normaliser(candidat) == _normaliser(champion)

    familles: dict[str, Callable[[], BaseEstimator]] = {
        "champion": _fabrique(champion),
        "regle_une_variable": training.REFERENCES["regle_une_variable"],
    }
    if not meme:
        familles["candidat"] = _fabrique(candidat)
    evalue = evaluation.evaluer(
        entrainement, familles, n_plis=n_plis, n_repetitions=n_repetitions, suivi=False
    )
    moyennes = evalue.groupby("famille")[COLONNE].mean().to_dict()
    jugee = "champion" if meme else "candidat"
    contre_reference = evaluation.ecart_apparie(
        evalue, COLONNE, jugee, "regle_une_variable", n_plis
    )
    resultat: dict[str, Any] = {
        "candidat": _normaliser(candidat),
        "champion": _normaliser(champion),
        "candidat_egal_champion": meme,
        "n_comptes": len(entrainement),
        "plis": f"{n_plis} x {n_repetitions}",
        "precision_moyenne": moyennes,
        "ecart_contre_reference": contre_reference,
        "bat_la_reference": evaluation.intervalle_entierement_positif(contre_reference),
    }
    if meme:
        resultat["verdict"] = "INCHANGÉ"
        resultat["raisons"] = ["le candidat est le modèle servi : rien à départager"]
        if not resultat["bat_la_reference"]:
            resultat["verdict"] = "REFUSÉ"
            resultat["raisons"] = ["le modèle servi ne bat plus la règle à une variable"]
        return resultat

    ecart = evaluation.ecart_apparie(evalue, COLONNE, "candidat", "champion", n_plis)
    etablis = {
        nom: _ecarts_etablis(
            entrainement,
            evaluation.predictions_hors_pli(entrainement, familles[nom], n_plis=n_plis),
            cible,
        )
        for nom in ("champion", "candidat")
    }
    nouveaux = sorted(etablis["candidat"] - etablis["champion"])
    raisons = []
    if not evaluation.intervalle_entierement_positif(ecart):
        raisons.append("gain de précision moyenne non démontré : l'intervalle contient zéro")
    if not resultat["bat_la_reference"]:
        raisons.append("le candidat ne bat pas la règle à une variable")
    if nouveaux:
        raisons.append("écarts de rappel nouvellement établis : " + ", ".join(
            f"{v} = {m}" for v, m in nouveaux
        ))
    resultat.update(
        {
            "ecart_candidat_moins_champion": ecart,
            "ecarts_etablis_champion": sorted(etablis["champion"]),
            "ecarts_etablis_candidat": sorted(etablis["candidat"]),
            "verdict": "REFUSÉ" if raisons else "ADOPTABLE",
            "raisons": raisons or ["toutes les conditions de 13.4 sont remplies"],
        }
    )
    return resultat


def _nombre(valeur: float) -> str:
    return f"{valeur:+.4f}".replace(".", ",")


def resume_markdown(resultat: Mapping[str, Any], nom_candidat: str) -> str:
    """Le résumé lisible de la porte, publié dans la page de l'exécution."""
    pm = resultat["precision_moyenne"]
    lignes = [
        "## Porte d'évaluation du modèle candidat (13.4)",
        "",
        f"**Verdict : {resultat['verdict']}** ({'; '.join(resultat['raisons'])})",
        "",
        f"Candidat : `{nom_candidat}` ({resultat['candidat']['famille']}) · champion : modèle "
        f"servi ({resultat['champion']['famille']}) · validation croisée {resultat['plis']} sur "
        f"{resultat['n_comptes']} comptes d'entraînement ; le jeu de test n'est pas rouvert.",
        "",
        "| Modèle | Précision moyenne |",
        "| --- | --- |",
        *(f"| {nom} | {valeur:.4f} |".replace(".", ",") for nom, valeur in sorted(pm.items())),
        "",
    ]
    ref = resultat["ecart_contre_reference"]
    lignes.append(
        f"- Contre la règle à une variable : écart {_nombre(ref['ecart_moyen'])}, intervalle "
        f"[{_nombre(ref['borne_basse'])} ; {_nombre(ref['borne_haute'])}]"
    )
    if not resultat["candidat_egal_champion"]:
        ecart = resultat["ecart_candidat_moins_champion"]
        lignes.append(
            f"- Candidat − champion : écart {_nombre(ecart['ecart_moyen'])}, intervalle "
            f"[{_nombre(ecart['borne_basse'])} ; {_nombre(ecart['borne_haute'])}]"
        )
        lignes.append(
            f"- Écarts de rappel établis (Fisher, Holm) : champion "
            f"{len(resultat['ecarts_etablis_champion'])}, candidat "
            f"{len(resultat['ecarts_etablis_candidat'])}"
        )
    lignes.append("")
    lignes.append("L'adoption reste une décision humaine, confirmée par un test temporel unique.")
    return "\n".join(lignes) + "\n"


def main(arguments: Sequence[str] | None = None) -> int:
    """Point d'entrée `churn-evaluer`."""
    analyseur = argparse.ArgumentParser(
        prog="churn-evaluer",
        description="Porte champion / challenger de 13.4, sur les comptes d'entraînement.",
    )
    analyseur.add_argument(
        "--candidat",
        default="depot",
        choices=["depot", *sorted(CHALLENGERS)],
        help="« depot » : la configuration que le dépôt entraînerait ; sinon un challenger prêt",
    )
    analyseur.add_argument("--n-plis", type=int, default=evaluation.N_PLIS)
    analyseur.add_argument("--n-repetitions", type=int, default=N_REPETITIONS)
    analyseur.add_argument(
        "--bloquant", action="store_true", help="code de sortie 1 si le verdict est REFUSÉ"
    )
    analyseur.add_argument(
        "--destination", type=Path, default=config.ARTIFACTS_DIR / "porte_evaluation.json"
    )
    analyseur.add_argument(
        "--fiche-champion",
        type=Path,
        default=None,
        help="fiche du modèle en place (sur une pull request : celle de la branche de base) ; "
        "par défaut, la fiche du dépôt",
    )
    options = analyseur.parse_args(arguments)

    # Le modèle servi doit se charger : empreinte, version de scikit-learn, contenu (10.2).
    servi = model.charger("churn")
    candidat = (
        training.CONFIGURATION_FINALE
        if options.candidat == "depot"
        else CHALLENGERS[options.candidat]
    )
    resultat = evaluer_candidat(
        candidat,
        configuration_du_champion(
            json.loads(options.fiche_champion.read_text(encoding="utf-8"))
            if options.fiche_champion
            else None
        ),
        pd.read_parquet(config.GOLD_CHURN),
        n_plis=options.n_plis,
        n_repetitions=options.n_repetitions,
    )
    resultat["version_modele_servi"] = servi.version

    options.destination.parent.mkdir(parents=True, exist_ok=True)
    options.destination.write_text(
        json.dumps(resultat, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    resume = resume_markdown(resultat, options.candidat)
    print(resume)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as sortie:
            sortie.write(resume)
    return 1 if options.bloquant and resultat["verdict"] == "REFUSÉ" else 0
