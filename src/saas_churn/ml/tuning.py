"""Réglage des hyperparamètres : à budget égal par famille (8.5.3), puis approfondi (9.2) — C5.

Comparer trois familles à leurs réglages par défaut ne compare pas des familles : cela compare des
défauts, qui ne sont pas neutres (profondeur 6 et pas d'apprentissage 0,3 pour le boosting, `C=1`
pour la régression). Ce module donne à chaque famille le même petit budget d'essais, sur des
espaces de recherche resserrés et justifiés un par un — de quoi rendre la comparaison honnête, pas
encore de quoi extraire la meilleure performance de la seule famille qui sera retenue ensuite.

Ce réglage approfondi de la famille retenue (9.2) passe par les mêmes fonctions, avec un espace
élargi (`ESPACES_APPROFONDIS`) et une évaluation sur des plis répétés.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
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
    """`C` : **inverse** de la force de régularisation (un petit `C` régularise fortement), seul
    levier réglé ici — l'échelle et l'encodage sont déjà fixés en 7.4, pas des hyperparamètres à
    chercher."""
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


MAX_ITER_APPROFONDI = 5000


def parametres_lineaire(meilleurs_parametres: Mapping[str, object]) -> dict[str, object]:
    """Traduit les noms de `trial.suggest_*` en paramètres du pipeline (préfixe `modele__`).

    Cas général : les noms sont préfixés tels quels. Cas du réglage approfondi (9.2), reconnu à la
    clé `penalite` : le type de pénalité s'exprime par `l1_ratio` (0 : L2, 1 : L1, entre les deux :
    elastic-net) — l'argument `penalty` de scikit-learn est déprécié —, avec le solveur `saga`,
    seul à gérer les trois, et un `max_iter` qui laisse la convergence se faire.
    """
    parametres = dict(meilleurs_parametres)
    if "penalite" in parametres:
        penalite = parametres.pop("penalite")
        parametres.setdefault("l1_ratio", 1.0 if penalite == "l1" else 0.0)
        parametres["solver"] = "saga"
        parametres["max_iter"] = MAX_ITER_APPROFONDI
    return {f"modele__{cle}": valeur for cle, valeur in parametres.items()}


def _espace_lineaire_approfondi(trial: optuna.Trial) -> dict[str, Any]:
    """Réglage approfondi de la régression logistique (9.2) : `C` et le type de pénalité.

    `C` descend jusqu'à 0,001 — sous la borne de 8.5.3 (0,01) — pour que l'optimum déjà trouvé
    (`C` proche de 0,04) ne se trouve pas près d'une borne. La pénalité est L2, L1 ou elastic-net ;
    dans ce dernier cas `l1_ratio` est cherché entre 0,05 et 0,95.
    """
    penalite = trial.suggest_categorical("penalite", ["l2", "l1", "elasticnet"])
    c = trial.suggest_float("C", 0.001, 10.0, log=True)
    parametres: dict[str, object] = {"C": c, "penalite": penalite}
    if penalite == "elasticnet":
        parametres["l1_ratio"] = trial.suggest_float("l1_ratio", 0.05, 0.95)
    return parametres_lineaire(parametres)


ESPACES: dict[str, Callable[[optuna.Trial], dict[str, Any]]] = {
    "lineaire": _espace_lineaire,
    "foret": _espace_foret,
    "boosting": _espace_boosting,
}


ESPACES_APPROFONDIS: dict[str, Callable[[optuna.Trial], dict[str, Any]]] = {
    "lineaire": _espace_lineaire_approfondi,
}


def tableau_essais(etude: optuna.Study) -> pd.DataFrame:
    """Un essai par ligne : ses hyperparamètres, sa précision moyenne et sa durée (9.2)."""
    lignes = [
        {
            "essai": t.number,
            **t.params,
            "precision_moyenne": t.value,
            "duree_s": t.user_attrs.get("duree_s"),
        }
        for t in etude.trials
    ]
    return pd.DataFrame(lignes).set_index("essai")


def regler(
    table: pd.DataFrame,
    nom_famille: str,
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_essais: int = N_ESSAIS,
    n_plis: int = evaluation.N_PLIS,
    suivi: bool = True,
    espace: Callable[[optuna.Trial], dict[str, Any]] | None = None,
    n_repetitions: int = 1,
) -> optuna.Study:
    """Cherche, à budget `n_essais` fixé, les hyperparamètres qui maximisent la précision moyenne
    en validation croisée — même métrique, mêmes plis que `evaluation.comparer`.

    Chaque essai est un run MLflow imbriqué sous l'étude, ce qui rend le budget vérifiable après
    coup : compter les runs enfants revient à compter les essais réellement effectués.

    `espace` et `n_repetitions` (9.2) : l'espace de recherche de la famille (par défaut celui de
    `ESPACES`, donc 8.5.3 ne change pas) et le nombre de répétitions de la validation croisée —
    5 plis répétés 5 fois donnent les 25 plis de la comparaison approfondie (8.5.4).
    """
    if nom_famille not in ESPACES:
        raise ValueError(f"famille inconnue : {nom_famille!r} — attendu parmi {sorted(ESPACES)}")

    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage_module.charger_decoupage()
    )
    evaluation.verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    plis = evaluation.plis(n_plis, n_repetitions)
    espace = espace if espace is not None else ESPACES[nom_famille]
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

    # Avant `create_study` : l'étude annonce sa création par un message d'information, émis sinon à
    # chaque premier appel d'une session.
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    etude = optuna.create_study(
        direction="maximize", sampler=optuna.samplers.TPESampler(seed=config.GRAINE)
    )

    with evaluation.suivre(
        f"reglage-{nom_famille}",
        {"famille": nom_famille, "n_essais": n_essais, "n_repetitions": n_repetitions},
        actif=suivi,
    ):
        etude.optimize(objectif, n_trials=n_essais)

    return etude


def fabrique_reglee(
    nom_famille: str,
    meilleurs_parametres: Mapping[str, object],
    exclure: Sequence[str] = (),
) -> Callable[[], BaseEstimator]:
    """Fabrique la famille réglée : les mêmes valeurs par défaut que `pipelines.FAMILLES`, les
    hyperparamètres remplacés par ceux que `regler()` a trouvés (`etude.best_params`).

    `meilleurs_parametres` porte les noms donnés à `trial.suggest_*` (`"C"`, `"n_estimators"`...),
    sans le préfixe `modele__` — c'est `espace(trial)` qui l'ajoute pendant le réglage ; c'est ici
    qu'il faut le rajouter pour appliquer le même résultat à un pipeline neuf. `exclure` (9.6)
    écarte des colonnes brutes en tête de pipeline.
    """
    if nom_famille not in pipelines.FAMILLES:
        raise ValueError(
            f"famille inconnue : {nom_famille!r} — attendu parmi {sorted(pipelines.FAMILLES)}"
        )

    def fabrique() -> BaseEstimator:
        pipeline = pipelines.FAMILLES[nom_famille](exclure=exclure)
        pipeline.set_params(**parametres_lineaire(meilleurs_parametres))
        return pipeline

    return fabrique
