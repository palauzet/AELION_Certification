"""Réglage à budget égal, par famille — pas encore l'optimisation (C5).

Comparer trois familles à leurs réglages par défaut ne compare pas des familles : cela compare des
défauts, qui ne sont pas neutres (profondeur 6 et pas d'apprentissage 0,3 pour le boosting, `C=1`
pour la régression). Ce module donne à chaque famille le même petit budget d'essais, sur des
espaces de recherche resserrés et justifiés un par un — de quoi rendre la comparaison honnête, pas
encore de quoi extraire la meilleure performance de la seule famille qui sera retenue ensuite.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import optuna
import pandas as pd
from sklearn.base import BaseEstimator
from sklearn.model_selection import cross_val_score

from saas_churn import config
from saas_churn.data import decoupage as decoupage_module
from saas_churn.ml import evaluation, pipelines

N_ESSAIS = 20


def _espace_lineaire(trial: optuna.Trial) -> dict[str, Any]:
    """`C` : force de régularisation, seul levier réglé ici — l'échelle et l'encodage sont déjà
    fixés en 7.4, pas des hyperparamètres à chercher."""
    return {"modele__C": trial.suggest_float("C", 0.01, 10.0, log=True)}


def _espace_foret(trial: optuna.Trial) -> dict[str, Any]:
    """Nombre d'arbres et profondeur : les deux leviers qui contrôlent le compromis biais-variance
    d'une forêt sur un jeu de cette taille."""
    return {
        "modele__n_estimators": trial.suggest_int("n_estimators", 100, 400),
        "modele__max_depth": trial.suggest_int("max_depth", 3, 15),
    }


def _espace_boosting(trial: optuna.Trial) -> dict[str, Any]:
    """Nombre d'arbres, profondeur et pas d'apprentissage : les trois leviers qui, ensemble,
    contrôlent combien le boosting apprend et à quelle vitesse."""
    return {
        "modele__n_estimators": trial.suggest_int("n_estimators", 100, 400),
        "modele__max_depth": trial.suggest_int("max_depth", 2, 8),
        "modele__learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
    }


ESPACES: dict[str, Callable[[optuna.Trial], dict[str, Any]]] = {
    "lineaire": _espace_lineaire,
    "foret": _espace_foret,
    "boosting": _espace_boosting,
}


def regler(
    table: pd.DataFrame,
    nom_famille: str,
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_essais: int = N_ESSAIS,
    n_plis: int = evaluation.N_PLIS,
    suivi: bool = True,
) -> optuna.Study:
    """Cherche, à budget `n_essais` fixé, les hyperparamètres qui maximisent la précision moyenne
    en validation croisée — même métrique, mêmes plis que `evaluation.comparer`.

    Chaque essai est un run MLflow imbriqué sous l'étude, ce qui rend le budget vérifiable après
    coup : compter les runs enfants revient à compter les essais réellement effectués.
    """
    if nom_famille not in ESPACES:
        raise ValueError(f"famille inconnue : {nom_famille!r} — attendu parmi {sorted(ESPACES)}")

    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage_module.charger_decoupage()
    )
    evaluation.verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    plis = evaluation.plis(n_plis)
    espace = ESPACES[nom_famille]
    fabrique = pipelines.FAMILLES[nom_famille]

    def objectif(trial: optuna.Trial) -> float:
        pipeline = fabrique()
        parametres = espace(trial)
        pipeline.set_params(**parametres)
        nom_essai = f"{nom_famille}-essai-{trial.number:03d}"
        with evaluation.suivre(nom_essai, parametres, actif=suivi, imbrique=True) as suivi_essai:
            scores = cross_val_score(pipeline, X, y, cv=plis, scoring="average_precision")
            # Dans `suivi_essai.mesure` avant la sortie du bloc : c'est ce que le run enregistre
            # — sans quoi il ne porterait que le coût de l'essai, jamais son résultat.
            suivi_essai.mesure["precision_moyenne"] = float(scores.mean())
        trial.set_user_attr("duree_s", suivi_essai.mesure.get("duree_s"))
        trial.set_user_attr("run_id", suivi_essai.run_id)
        return float(scores.mean())

    etude = optuna.create_study(
        direction="maximize", sampler=optuna.samplers.TPESampler(seed=config.GRAINE)
    )
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    with evaluation.suivre(
        f"reglage-{nom_famille}", {"famille": nom_famille, "n_essais": n_essais}, actif=suivi
    ):
        etude.optimize(objectif, n_trials=n_essais)

    return etude


def fabrique_reglee(
    nom_famille: str, meilleurs_parametres: Mapping[str, object]
) -> Callable[[], BaseEstimator]:
    """Fabrique la famille réglée : les mêmes valeurs par défaut que `pipelines.FAMILLES`, les
    hyperparamètres remplacés par ceux que `regler()` a trouvés (`etude.best_params`).

    `meilleurs_parametres` porte les noms donnés à `trial.suggest_*` (`"C"`, `"n_estimators"`...),
    sans le préfixe `modele__` — c'est `espace(trial)` qui l'ajoute pendant le réglage ; c'est ici
    qu'il faut le rajouter pour appliquer le même résultat à un pipeline neuf.
    """
    if nom_famille not in pipelines.FAMILLES:
        raise ValueError(
            f"famille inconnue : {nom_famille!r} — attendu parmi {sorted(pipelines.FAMILLES)}"
        )

    def fabrique() -> BaseEstimator:
        pipeline = pipelines.FAMILLES[nom_famille]()
        pipeline.set_params(
            **{f"modele__{cle}": valeur for cle, valeur in meilleurs_parametres.items()}
        )
        return pipeline

    return fabrique
