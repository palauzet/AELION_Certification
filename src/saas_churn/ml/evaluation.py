"""Comparaison des familles de modèles : deux références, un protocole, une trace — C4.

Une famille n'est comparée à une autre qu'à travers ce protocole : validation croisée stratifiée,
mêmes plis pour toutes, sur les seuls comptes d'entraînement — `comparer` refuse toute table qui
contiendrait un compte du jeu de test. Chaque comparaison est tracée (MLflow) et son coût mesuré
(CodeCarbon, 4.6) ; l'un comme l'autre s'effacent proprement si indisponibles, sans interrompre le
calcul.
"""

from __future__ import annotations

import time
import warnings
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate

from saas_churn import config
from saas_churn.data import decoupage, manifeste

N_PLIS = 5
METRIQUES = {"precision_moyenne": "average_precision", "auc_roc": "roc_auc"}


class RegleUneVariable(ClassifierMixin, BaseEstimator):
    """Score dérivé d'une seule colonne — ce qu'un responsable de comptes peut faire aujourd'hui,
    sans modèle, avec un tableur.

    Par défaut, `nb_integrations` : la variable la plus séparatrice mesurée isolément en 6.4
    (AUC 0,76). Le risque décroît quand la colonne croît, dans le sens observé à cette section —
    moins d'intégrations, davantage de résiliations.
    """

    def __init__(self, colonne: str = "nb_integrations") -> None:
        self.colonne = colonne

    def fit(self, X: pd.DataFrame, y: pd.Series | None = None) -> RegleUneVariable:
        self.classes_ = np.array([0, 1])
        self.mediane_ = float(X[self.colonne].astype("float64").median())
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        valeurs = X[self.colonne].astype("float64").fillna(self.mediane_)
        risque = -valeurs
        etendue = risque.max() - risque.min()
        score = (
            (risque - risque.min()) / etendue if etendue else pd.Series(0.5, index=risque.index)
        )
        return np.column_stack([1 - score.to_numpy(), score.to_numpy()])

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def verifier_entrainement_seul(table: pd.DataFrame, decoupage_table: pd.DataFrame) -> None:
    """Refuse une table qui contiendrait un compte du jeu de test.

    Le découpage est déjà figé et versionné (`data/decoupage.csv`) ; ce contrôle transforme la
    règle déjà écrite en règle vérifiée, plutôt que de la confier à la discipline de l'appelant.
    """
    ids_entrainement = {
        str(i)
        for i in decoupage_table.loc[
            decoupage_table["jeu"] == decoupage.ENTRAINEMENT, "client_id"
        ]
    }
    presents = {str(i) for i in table.index}
    hors = presents - ids_entrainement
    if hors:
        raise ValueError(
            f"{len(hors)} compte(s) hors du jeu d'entraînement — "
            "le jeu de test n'est pas ouvert à cette étape"
        )


@dataclass
class Suivi:
    """Ce qu'un bloc `suivre()` expose à l'appelant.

    `mesure` se complète à l'intérieur du bloc (l'appelant y ajoute ses métriques) ; `suivre()` en
    ajoute d'autres à la sortie (durée, énergie) puis enregistre le tout dans le run. `run_id`
    identifie ce run — `None` si le suivi est inactif ou indisponible —, ce qui permet à
    l'appelant de retrouver exactement ce run plus tard, plutôt que de supposer que « le dernier
    enregistré » est bien le sien.
    """

    mesure: dict[str, float] = field(default_factory=dict)
    run_id: str | None = None


@contextmanager
def suivre(
    nom: str,
    parametres: Mapping[str, object] | None = None,
    actif: bool = True,
    imbrique: bool = False,
) -> Generator[Suivi]:
    """Enveloppe MLflow (un run) et CodeCarbon (le coût de ce run), en un seul endroit.

    Robuste par construction : une base de suivi absente, verrouillée, ou l'outil de mesure
    indisponible sur la machine, n'interrompent pas le calcul — seulement un avertissement. Le
    suivi s'efface devant le calcul, jamais l'inverse.

    `imbrique=True` : run enfant d'un run déjà ouvert (un essai de réglage sous l'étude qui le
    contient) — MLflow refuse un run imbriqué hors d'un run actif, d'où le repli automatique.
    """
    suivi = Suivi()
    if not actif:
        yield suivi
        return

    run_mlflow = None
    try:
        import mlflow

        mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(config.MLFLOW_EXPERIMENT)
        imbrique_effectif = imbrique and mlflow.active_run() is not None
        run_mlflow = mlflow.start_run(run_name=nom, nested=imbrique_effectif)
        suivi.run_id = run_mlflow.info.run_id
        if parametres:
            mlflow.log_params({cle: str(valeur) for cle, valeur in parametres.items()})
    except Exception as erreur:  # noqa: BLE001 — le suivi ne doit jamais faire échouer le calcul
        warnings.warn(f"suivi MLflow indisponible : {erreur}", stacklevel=2)
        run_mlflow = None

    tracker = None
    try:
        from codecarbon import OfflineEmissionsTracker

        tracker = OfflineEmissionsTracker(
            country_iso_code="FRA",
            output_methods=[],
            log_level="error",
            allow_multiple_runs=True,
        )
        tracker.start()
    except Exception as erreur:  # noqa: BLE001
        warnings.warn(f"mesure d'empreinte indisponible : {erreur}", stacklevel=2)
        tracker = None

    debut = time.perf_counter()
    try:
        yield suivi
    finally:
        mesure = suivi.mesure
        mesure["duree_s"] = time.perf_counter() - debut
        if tracker is not None:
            try:
                tracker.stop()
                donnees = tracker.final_emissions_data
                mesure["energie_kwh"] = float(donnees.energy_consumed) if donnees else 0.0
                mesure["emissions_kg_co2eq"] = float(donnees.emissions) if donnees else 0.0
            except Exception as erreur:  # noqa: BLE001
                warnings.warn(f"arrêt de la mesure d'empreinte en échec : {erreur}", stacklevel=2)
        if run_mlflow is not None:
            try:
                import mlflow

                mlflow.log_metrics(mesure)
                mlflow.end_run()
            except Exception as erreur:  # noqa: BLE001
                warnings.warn(f"clôture du suivi MLflow en échec : {erreur}", stacklevel=2)


def plis(n_plis: int) -> StratifiedKFold:
    """Mêmes plis stratifiés, ici et dans le réglage (`tuning.regler`) : la comparaison et le
    réglage jugent sur le même découpage, à graine fixée."""
    return StratifiedKFold(n_splits=n_plis, shuffle=True, random_state=config.GRAINE)


def comparer(
    table: pd.DataFrame,
    familles: Mapping[str, Callable[[], BaseEstimator]],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
    suivi: bool = True,
) -> pd.DataFrame:
    """Précision moyenne et AUC ROC de chaque famille, en validation croisée stratifiée.

    `familles` associe un nom à une fabrique (comme `pipelines.FAMILLES`, ou `RegleUneVariable`
    enveloppée) : chaque fabrique est appelée une fois par famille, jamais réutilisée entre elles.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    plis_ = plis(n_plis)
    empreinte = manifeste.empreinte_table(table)

    lignes = []
    for nom, fabrique in familles.items():
        parametres = {"famille": nom, "n_plis": n_plis, "empreinte_gold": empreinte}
        with suivre(nom, parametres, actif=suivi) as suivi_essai:
            resultats = cross_validate(fabrique(), X, y, cv=plis_, scoring=METRIQUES)
            # Dans `suivi_essai.mesure` avant la sortie du bloc : c'est ce dictionnaire que
            # `suivre()` enregistre comme métriques du run. Sans cela, le run ne porterait que le
            # coût (durée, énergie), jamais ce qui a été comparé — la moitié de la preuve.
            mesure = suivi_essai.mesure
            mesure["precision_moyenne"] = float(resultats["test_precision_moyenne"].mean())
            mesure["precision_moyenne_ecart_type"] = float(
                resultats["test_precision_moyenne"].std()
            )
            mesure["auc_roc"] = float(resultats["test_auc_roc"].mean())
            mesure["auc_roc_ecart_type"] = float(resultats["test_auc_roc"].std())
        lignes.append(
            {
                "famille": nom,
                "precision_moyenne": mesure["precision_moyenne"],
                "precision_moyenne_ecart_type": mesure["precision_moyenne_ecart_type"],
                "auc_roc": mesure["auc_roc"],
                "auc_roc_ecart_type": mesure["auc_roc_ecart_type"],
                "duree_s": mesure.get("duree_s"),
                "energie_kwh": mesure.get("energie_kwh"),
                "run_id": suivi_essai.run_id,
            }
        )
    return pd.DataFrame(lignes).set_index("famille")


def predictions_hors_pli(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
) -> pd.Series:
    """Probabilité de chaque compte, obtenue par le pli où il n'a pas servi à l'ajustement.

    Support des courbes ROC et précision-rappel : une probabilité mesurée sur un pli d'ajustement
    serait optimiste, la comparaison en serait faussée.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    probabilites = cross_val_predict(fabrique(), X, y, cv=plis(n_plis), method="predict_proba")
    return pd.Series(probabilites[:, 1], index=table.index, name="probabilite")


def ablation(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    colonnes: Iterable[str],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
    suivi: bool = True,
) -> pd.DataFrame:
    """Même protocole, colonnes retirées — pour mesurer ce qu'elles apportent (7.3).

    Deux lignes en retour, `avec` et `sans` : le même appel sert la question posée en 7.3 sur les
    trois variables construites, et toute autre comparaison « avec / sans » à venir.
    """
    colonnes = list(colonnes)
    absentes = [c for c in colonnes if c not in table.columns]
    if absentes:
        raise ValueError(f"colonne(s) absente(s) de la table : {absentes}")

    kwargs: dict[str, Any] = dict(
        cible=cible, decoupage_table=decoupage_table, n_plis=n_plis, suivi=suivi
    )
    avec = comparer(table, {"avec": fabrique}, **kwargs)
    sans = comparer(table.drop(columns=colonnes), {"sans": fabrique}, **kwargs)
    return pd.concat([avec, sans])
