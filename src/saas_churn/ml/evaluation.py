"""Comparaison des familles de modèles : deux références, un protocole, une trace — C4.

Une famille n'est comparée à une autre qu'à travers ce protocole : validation croisée stratifiée,
mêmes plis pour toutes, sur les seuls comptes d'entraînement — `comparer` refuse toute table qui
contiendrait un compte du jeu de test. Chaque comparaison est tracée (MLflow) et son coût mesuré
(CodeCarbon, 4.6) ; l'un comme l'autre s'effacent proprement si indisponibles, sans interrompre le
calcul.

`evaluer()` est la brique commune : elle rend le résultat **pli par pli**. `resumer()` en tire la
moyenne et l'écart-type — `comparer()` n'est que `resumer(evaluer(...))`, avec une seule répétition.
Le détail pli par pli sert à la lecture appariée (8.5.5) : deux familles jugées sur les mêmes plis
se comparent pli à pli, pas seulement par leurs moyennes.
"""

from __future__ import annotations

import functools
import os
import time
import warnings
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    make_scorer,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import (
    RepeatedKFold,
    RepeatedStratifiedKFold,
    cross_val_predict,
    cross_validate,
    learning_curve,
)

from saas_churn import config
from saas_churn.data import decoupage, manifeste
from saas_churn.ml import seuil

N_PLIS = 5


def rappel_a_capacite(y_true: np.ndarray, y_score: np.ndarray, part: float) -> float:
    """Part des résiliations captées si l'on contacte les `part` comptes les mieux classés.

    Traduit directement la contrainte posée en 2.3 : un CSM contacte une fraction du portefeuille,
    pas un seuil de probabilité. Les ex æquo comptent au prorata de la part de leur groupe qui
    tombe dans la capacité — sans ce traitement, un score constant (la référence triviale)
    dépendrait de l'ordre des lignes plutôt que de rendre exactement `part` : par tirage uniforme
    dans un groupe entièrement ex æquo, l'espérance du rappel est exactement la part contactée.

    `y_true` n'est pas tenu d'être binaire : avec un poids continu et positif (8.7, la valeur vie
    client), la somme se fait sur ce poids plutôt que sur un compte de positifs, et le résultat
    devient la part de la **valeur totale** captée plutôt que la part des résiliations — même
    calcul, même preuve par les ex æquo, une autre grandeur additionnée.
    """
    y_true = np.asarray(y_true)
    y_score = np.asarray(y_score)
    total_positifs = float(y_true.sum())
    if total_positifs == 0:
        return 0.0

    capacite = part * len(y_true)
    groupes = pd.DataFrame({"score": y_score, "positif": y_true}).groupby("score", sort=True)[
        "positif"
    ].agg(taille="size", positifs="sum")
    groupes = groupes.sort_index(ascending=False)  # scores décroissants : les plus à risque d'abord

    captes = 0.0
    position = 0.0
    for taille, positifs_groupe in zip(groupes["taille"], groupes["positifs"], strict=True):
        if position + taille <= capacite:
            captes += positifs_groupe
            position += taille
        else:
            captes += positifs_groupe * (capacite - position) / taille
            break
    return captes / total_positifs


def cle_rappel(part: float) -> str:
    """Nom de la métrique « rappel à capacité fixée » pour une part du portefeuille.

    Exemple : 0,2 → `rappel_20`."""
    return f"rappel_{round(part * 100)}"


# Trois capacités de sensibilité, plus celle de l'hypothèse de travail si elle n'en fait pas
# partie : la validation croisée mesure ainsi toujours le rappel à la capacité retenue
# (`config.PART_CAPACITE`).
CAPACITES_COMPAREES = (0.10, 0.20, 0.30)

METRIQUES_METIER = {
    "precision_moyenne": "average_precision",
    "auc_roc": "roc_auc",
    **{
        cle_rappel(part): make_scorer(rappel_a_capacite, response_method="predict_proba", part=part)
        for part in sorted({*CAPACITES_COMPAREES, config.PART_CAPACITE})
    },
}

# Cible secondaire (8.7) : RMSE et MAE calculées en euros, après retour de l'échelle log portée
# par chaque pipeline de régression (`pipelines.FAMILLES_REGRESSION`) — les trois familles et la
# référence sont donc comparées sur la même échelle, malgré l'entraînement en log pour les trois
# premières.
METRIQUES_REGRESSION = {
    "rmse": make_scorer(root_mean_squared_error),
    "mae": make_scorer(mean_absolute_error),
    "r2": make_scorer(r2_score),
}


# Score de Brier (9.5) : erreur quadratique moyenne entre la probabilité prédite et l'issue
# observée. Valeur brute, **plus bas vaut mieux** — à l'inverse des autres métriques métier, d'où
# un écart apparié « défavorable » lu comme un intervalle entièrement positif.
BRIER = make_scorer(brier_score_loss, response_method="predict_proba")
METRIQUES_CALIBRATION = {"brier": BRIER}


def courbe_gain(y_true: np.ndarray, y_score: np.ndarray, resolution: int = 101) -> pd.DataFrame:
    """Rappel à capacité fixée sur une grille de parts contactées — la courbe de gain cumulé
    (8.5.6), support de `figures.tracer_gain`. Une seule fonction, réutilisée pour `rappel_10`,
    `rappel_20` et `rappel_30` : c'est le même calcul, à une part différente."""
    parts = np.linspace(0.0, 1.0, resolution)
    return pd.DataFrame(
        {"part": parts, "rappel": [rappel_a_capacite(y_true, y_score, p) for p in parts]}
    )


def courbe_fiabilite(
    y_true: np.ndarray, y_proba: np.ndarray, n_groupes: int = 10
) -> pd.DataFrame:
    """Probabilité moyenne prédite et fréquence réellement observée, par groupe de comptes (9.5).

    Les comptes sont classés par probabilité puis coupés en `n_groupes` groupes de même effectif
    (quantiles) : sur un groupe, une probabilité bien calibrée se retrouve dans la fréquence
    observée. Support de `figures.tracer_fiabilite`.
    """
    donnees = pd.DataFrame({"y": np.asarray(y_true), "p": np.asarray(y_proba)})
    donnees["groupe"] = pd.qcut(donnees["p"], q=n_groupes, labels=False, duplicates="drop")
    resume = donnees.groupby("groupe").agg(
        probabilite_moyenne=("p", "mean"), frequence_observee=("y", "mean"), effectif=("y", "size")
    )
    return resume.reset_index(drop=True)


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


def verifier_test_seul(table: pd.DataFrame, decoupage_table: pd.DataFrame) -> None:
    """Refuse une table qui contiendrait un compte d'entraînement — symétrique de
    `verifier_entrainement_seul`.

    Le jeu de test ne s'ouvre qu'une fois (9.9) : évaluer sur une table mêlant les deux jeux
    rendrait la mesure optimiste, et le mélange passerait inaperçu sans ce contrôle.
    """
    ids_test = {
        str(i) for i in decoupage_table.loc[decoupage_table["jeu"] == decoupage.TEST, "client_id"]
    }
    presents = {str(i) for i in table.index}
    hors = presents - ids_test
    if hors:
        raise ValueError(
            f"{len(hors)} compte(s) hors du jeu de test — "
            "le jeu d'entraînement n'a pas sa place dans une évaluation finale"
        )


def _compter_les_sockets_une_seule_fois() -> None:
    """Met en cache le comptage des sockets physiques de codecarbon.

    Sous Windows, chaque création de suivi relance une commande PowerShell pour compter les
    processeurs — une constante de la machine, redemandée à chaque essai (plusieurs centaines par
    exécution du notebook). Un délai dépassé y est journalisé en erreur dans la sortie. Le
    résultat ne change pas d'un appel à l'autre : il n'est demandé qu'une fois par session.
    """
    from codecarbon import emissions_tracker

    fonction = emissions_tracker.count_physical_cpus
    if not hasattr(fonction, "cache_info"):
        emissions_tracker.count_physical_cpus = functools.cache(fonction)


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
def mesurer(suivi: Suivi | None = None) -> Generator[Suivi]:
    """Durée et énergie d'un bloc, avec CodeCarbon — sans MLflow.

    C'est ce que l'exploitation utilise pour mesurer un cycle mensuel (11) : MLflow est le journal
    d'expérimentation du projet, non un outil de production. `suivre()` s'appuie sur cette
    fonction. La mesure d'empreinte s'efface devant le calcul, jamais l'inverse : un outil
    indisponible sur la machine n'interrompt rien, il produit un avertissement.
    """
    suivi = suivi if suivi is not None else Suivi()
    tracker = None
    try:
        # codecarbon fixe son niveau de log à l'import du module (`external/logger.py`, lu depuis
        # la variable d'environnement `CODECARBON_LOG_LEVEL`, "INFO" par défaut) — avant que le
        # `log_level` passé au constructeur ci-dessous ne s'applique. Deux messages (« offline
        # tracker init », « Multiple instances... ») s'échappent donc quel que soit ce paramètre,
        # sauf à fixer la variable d'environnement avant le tout premier import du module.
        os.environ.setdefault("CODECARBON_LOG_LEVEL", "ERROR")
        from codecarbon import OfflineEmissionsTracker

        _compter_les_sockets_une_seule_fois()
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

    try:
        with mesurer(suivi):
            yield suivi
    finally:
        if run_mlflow is not None:
            try:
                import mlflow

                mlflow.log_metrics(suivi.mesure)
                mlflow.end_run()
            except Exception as erreur:  # noqa: BLE001
                warnings.warn(f"clôture du suivi MLflow en échec : {erreur}", stacklevel=2)


def plis(
    n_plis: int, n_repetitions: int = 1, stratifie: bool = True
) -> RepeatedStratifiedKFold | RepeatedKFold:
    """Mêmes plis, ici, dans le réglage (`tuning.regler`) et la comparaison approfondie (8.5.4) :
    tous jugent sur le même découpage, à graine fixée.

    `n_repetitions > 1` répète le découpage en plis avec un tirage différent à chaque fois — les
    mêmes 5 plis qu'une comparaison simple, répétés, pas 25 plis indépendants. C'est ce qui permet
    l'appariement de 8.5.5 : le pli 0 de la répétition 2 partage son tirage entre toutes les
    familles comparées dans le même appel.

    `stratifie=False` (8.7) : la cible secondaire est continue, pas une classe — la stratification
    n'a pas de sens et `RepeatedStratifiedKFold` échouerait (chaque valeur y formerait sa propre
    « classe » à un seul membre).
    """
    cv = RepeatedStratifiedKFold if stratifie else RepeatedKFold
    return cv(n_splits=n_plis, n_repeats=n_repetitions, random_state=config.GRAINE)


def evaluer(
    table: pd.DataFrame,
    familles: Mapping[str, Callable[[], BaseEstimator]],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
    n_repetitions: int = 1,
    suivi: bool = True,
    metriques: Mapping[str, Any] | None = None,
    stratifie: bool = True,
) -> pd.DataFrame:
    """Résultat **pli par pli** de chaque famille, sur les métriques métier — un run MLflow par
    famille (moyenne, comme avant), le détail pli par pli restant dans la table rendue.

    `familles` associe un nom à une fabrique (comme `pipelines.FAMILLES`, ou `RegleUneVariable`
    enveloppée) : chaque fabrique est appelée une fois par famille, jamais réutilisée entre elles.

    `metriques` et `stratifie=False` (8.7) : la cible secondaire, continue, se compare avec
    `METRIQUES_REGRESSION` sur des plis non stratifiés — tout le reste du protocole (suivi, coût,
    refus du jeu de test) reste identique à la cible principale.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    plis_ = plis(n_plis, n_repetitions, stratifie=stratifie)
    empreinte = manifeste.empreinte_table(table)
    metriques = metriques if metriques is not None else METRIQUES_METIER

    lignes = []
    for nom, fabrique in familles.items():
        parametres = {
            "famille": nom,
            "n_plis": n_plis,
            "n_repetitions": n_repetitions,
            "empreinte_gold": empreinte,
        }
        with suivre(nom, parametres, actif=suivi) as suivi_essai:
            resultats = cross_validate(fabrique(), X, y, cv=plis_, scoring=metriques)
            # Dans `suivi_essai.mesure` avant la sortie du bloc : c'est ce dictionnaire que
            # `suivre()` enregistre comme métriques du run. Sans cela, le run ne porterait que le
            # coût (durée, énergie), jamais ce qui a été comparé — la moitié de la preuve.
            mesure = suivi_essai.mesure
            for cle in metriques:
                colonne = f"test_{cle}"
                mesure[cle] = float(resultats[colonne].mean())
                mesure[f"{cle}_ecart_type"] = float(resultats[colonne].std())
        for i in range(n_plis * n_repetitions):
            lignes.append(
                {
                    "famille": nom,
                    "pli": i,
                    **{cle: resultats[f"test_{cle}"][i] for cle in metriques},
                    "duree_s": mesure.get("duree_s"),
                    "energie_kwh": mesure.get("energie_kwh"),
                    "run_id": suivi_essai.run_id,
                }
            )
    return pd.DataFrame(lignes)


def resumer(evalue: pd.DataFrame) -> pd.DataFrame:
    """Moyenne et écart-type par famille, à partir du détail pli par pli rendu par `evaluer`.

    L'énergie est convertie en **Wh** pour l'affichage (`energie_kwh × 1000`) : arrondie à quatre
    décimales en kWh, elle s'affiche `0.0` dans les tableaux — MLflow garde `energie_kwh`, la seule
    conversion ici est pour la lecture.
    """
    colonnes_hors_metriques = ("famille", "pli", "duree_s", "energie_kwh", "run_id")
    metriques = [c for c in evalue.columns if c not in colonnes_hors_metriques]
    agrege = evalue.groupby("famille")[metriques].agg(["mean", "std"])
    agrege.columns = [
        nom if statistique == "mean" else f"{nom}_ecart_type" for nom, statistique in agrege.columns
    ]
    constantes = evalue.groupby("famille")[["duree_s", "energie_kwh", "run_id"]].first()
    constantes = constantes.assign(energie_wh=constantes["energie_kwh"] * 1000).drop(
        columns=["energie_kwh"]
    )
    return pd.concat([agrege, constantes], axis=1)


def comparer(
    table: pd.DataFrame,
    familles: Mapping[str, Callable[[], BaseEstimator]],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
    suivi: bool = True,
    metriques: Mapping[str, Any] | None = None,
    stratifie: bool = True,
) -> pd.DataFrame:
    """Précision moyenne, AUC ROC et rappel à capacité fixée de chaque famille, en validation
    croisée stratifiée — moyenne et écart-type sur une seule répétition (`evaluer` + `resumer`)."""
    return resumer(
        evaluer(
            table,
            familles,
            cible=cible,
            decoupage_table=decoupage_table,
            n_plis=n_plis,
            n_repetitions=1,
            suivi=suivi,
            metriques=metriques,
            stratifie=stratifie,
        )
    )


def intervalle_corrige(valeurs: np.ndarray | pd.Series, n_plis: int) -> dict[str, float | bool]:
    """Moyenne de `valeurs` (une par pli) et intervalle à 95 % avec la correction de Nadeau-Bengio.

    Les plis d'une validation croisée partagent une grande partie de leurs données
    d'entraînement : l'erreur type usuelle (variance / n) sous-estime la variabilité réelle. Le
    facteur corrigé est `1/n + 1/(n_plis - 1)` — le second terme approxime ce recouvrement par le
    rapport test/train d'un pli (`1/(n_plis - 1)` pour `n_plis` plis). `departage` est vrai si
    zéro sort de l'intervalle.
    """
    valeurs = np.asarray(valeurs, dtype=float)
    n = len(valeurs)
    moyenne = float(valeurs.mean())
    variance = float(valeurs.var(ddof=1)) if n > 1 else 0.0
    correction = 1 / n + 1 / (n_plis - 1)
    erreur_type = (variance * correction) ** 0.5
    marge = float(stats.t.ppf(0.975, df=n - 1) * erreur_type) if n > 1 else 0.0

    borne_basse = moyenne - marge
    borne_haute = moyenne + marge
    return {
        "moyenne": moyenne,
        "borne_basse": borne_basse,
        "borne_haute": borne_haute,
        "departage": not (borne_basse <= 0 <= borne_haute),
    }


def ecart_apparie(
    evalue: pd.DataFrame, colonne: str, famille_a: str, famille_b: str, n_plis: int
) -> dict[str, float | bool]:
    """Écart moyen apparié entre deux familles, sur les plis partagés d'un même `evaluer`.

    Intervalle à 95 % de `intervalle_corrige` (correction de Nadeau et Bengio) sur les écarts
    pli par pli `famille_a − famille_b`.
    """
    a = evalue.loc[evalue["famille"] == famille_a].sort_values("pli").set_index("pli")[colonne]
    b = evalue.loc[evalue["famille"] == famille_b].sort_values("pli").set_index("pli")[colonne]
    if not a.index.equals(b.index):
        raise ValueError("les deux familles ne partagent pas les mêmes plis")

    resultat = intervalle_corrige((a - b).to_numpy(), n_plis)
    return {
        "ecart_moyen": resultat["moyenne"],
        "borne_basse": resultat["borne_basse"],
        "borne_haute": resultat["borne_haute"],
        "departage": resultat["departage"],
    }


def fabrique_recalibree(
    fabrique: Callable[[], BaseEstimator], plis_internes: int = 5
) -> Callable[[], BaseEstimator]:
    """Enveloppe une famille dans un recalibrage de Platt (9.5).

    Une régression logistique de la probabilité sur son propre logit (méthode « sigmoïde »), ajustée
    par validation croisée interne sur la partie d'apprentissage : la calibration se corrige
    sans jamais toucher au pli tenu à l'écart.
    """

    def recalibree() -> BaseEstimator:
        return CalibratedClassifierCV(fabrique(), method="sigmoid", cv=plis_internes)

    return recalibree


def intervalle_entierement_positif(ecart: Mapping[str, float | bool]) -> bool:
    """Vrai si l'intervalle à 95 % d'un écart apparié est strictement au-dessus de zéro.

    Le critère strict des règles de 9 : l'adoption d'un réglage (R0, écart « nouvelle − actuelle »
    de précision moyenne) et le constat d'une calibration défavorable (R2, écart « régression
    logistique − boosting » de Brier, où plus bas vaut mieux) se lisent tous deux ainsi.
    """
    return bool(ecart["borne_basse"] > 0)


def intervalle_entierement_negatif(ecart: Mapping[str, float | bool]) -> bool:
    """Vrai si l'intervalle à 95 % d'un écart apparié est strictement sous zéro (R3 : perte
    mesurable quand on retire des variables)."""
    return bool(ecart["borne_haute"] < 0)


def courbe_apprentissage(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
    n_repetitions: int = 1,
    parts: Iterable[float] = (0.2, 0.4, 0.6, 0.8, 1.0),
) -> pd.DataFrame:
    """Précision moyenne d'entraînement et de validation selon la taille d'apprentissage (9.3).

    Pour chaque part de la partie d'apprentissage de chaque pli, moyenne et écart-type des scores
    sur l'ensemble d'apprentissage lui-même et sur le pli tenu à l'écart. La taille maximale est
    celle d'une partie d'apprentissage entière (`(n_plis − 1) / n_plis` des comptes), pas la table.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    tailles, entrainement, validation = learning_curve(
        fabrique(),
        X,
        y,
        cv=plis(n_plis, n_repetitions),
        scoring="average_precision",
        train_sizes=list(parts),
    )
    return pd.DataFrame(
        {
            "taille": tailles,
            "entrainement_moyenne": entrainement.mean(axis=1),
            "entrainement_ecart_type": entrainement.std(axis=1),
            "validation_moyenne": validation.mean(axis=1),
            "validation_ecart_type": validation.std(axis=1),
        }
    ).set_index("taille")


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


def predictions_hors_pli_regression(
    table: pd.DataFrame,
    fabrique: Callable[[], BaseEstimator],
    cible: str = config.TARGET_REGRESSION,
    decoupage_table: pd.DataFrame | None = None,
    n_plis: int = N_PLIS,
) -> pd.Series:
    """Valeur prédite de chaque compte, obtenue par le pli où il n'a pas servi à l'ajustement —
    homologue de `predictions_hors_pli` pour une cible continue (8.7, figure prédit / observé)."""
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_entrainement_seul(table, decoupage_table)

    X = table.drop(columns=[cible])
    y = table[cible]
    predictions = cross_val_predict(fabrique(), X, y, cv=plis(n_plis, stratifie=False))
    return pd.Series(predictions, index=table.index, name="prediction")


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


def confronter_au_test(
    estimation: pd.Series, metriques_test: Mapping[str, float]
) -> pd.DataFrame:
    """Confronte, métrique par métrique, la validation croisée au jeu de test (9.9).

    `estimation` est une ligne de `resumer` (moyenne et `<métrique>_ecart_type`). Rend la moyenne
    et l'écart-type d'un pli, la valeur mesurée sur le test, et l'écart entre les deux exprimé en
    écarts-types d'un pli : un écart de l'ordre de un est attendu, un écart nettement supérieur
    se dit et s'examine.
    """
    lignes = {}
    for cle, valeur in metriques_test.items():
        moyenne = float(estimation[cle])
        ecart_type = float(estimation[f"{cle}_ecart_type"])
        lignes[cle] = {
            "validation_croisee": moyenne,
            "ecart_type_pli": ecart_type,
            "test": float(valeur),
            "ecart_en_ecarts_types": (valeur - moyenne) / ecart_type if ecart_type else np.nan,
        }
    return pd.DataFrame(lignes).T


def mesurer_sur_test(
    modele_ajuste: BaseEstimator,
    table_test: pd.DataFrame,
    cible: str = config.TARGET_CLASSIFICATION,
    decoupage_table: pd.DataFrame | None = None,
    part: float = config.PART_CAPACITE,
    seuil_probabilite: float | None = None,
    suivi: bool = True,
) -> dict[str, Any]:
    """Évaluation **finale** d'un modèle déjà ajusté sur le jeu de test — un run `evaluation_test`.

    Refuse toute table qui n'est pas exactement du jeu de test. Rend les métriques (précision
    moyenne, AUC ROC, rappel à capacité fixée `part`), les scores par compte, et la matrice de
    confusion de la **règle de rang** (contacter les `part` comptes les mieux classés du lot).
    `seuil_probabilite` (issu de l'entraînement) ajoute les indicateurs de la règle en probabilité.
    """
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_test_seul(table_test, decoupage_table)

    X = table_test.drop(columns=[cible])
    y = table_test[cible].to_numpy()
    scores = modele_ajuste.predict_proba(X)[:, 1]

    metriques = {
        "precision_moyenne": float(average_precision_score(y, scores)),
        "auc_roc": float(roc_auc_score(y, scores)),
        cle_rappel(part): float(rappel_a_capacite(y, scores, part)),
    }
    with suivre("evaluation_test", {"part": part, "n_comptes": len(y)}, actif=suivi) as suivi_test:
        suivi_test.mesure.update(metriques)

    seuil_rang = seuil.seuil_pour_capacite(scores, part)
    resultat: dict[str, Any] = {
        "metriques": metriques,
        "scores": pd.Series(scores, index=table_test.index, name="score"),
        "matrice_rang": seuil.matrice_confusion(y, scores, seuil_rang),
        "indicateurs_rang": seuil.indicateurs_au_seuil(y, scores, seuil_rang),
        "run_id": suivi_test.run_id,
    }
    if seuil_probabilite is not None:
        resultat["indicateurs_probabilite"] = seuil.indicateurs_au_seuil(
            y, scores, seuil_probabilite
        )
    return resultat


def mesurer_sur_test_regression(
    modele_ajuste: BaseEstimator,
    table_test: pd.DataFrame,
    cible: str = config.TARGET_REGRESSION,
    decoupage_table: pd.DataFrame | None = None,
    suivi: bool = True,
) -> dict[str, Any]:
    """Évaluation finale de la cible secondaire sur le jeu de test : RMSE, MAE et R² en euros."""
    decoupage_table = (
        decoupage_table if decoupage_table is not None else decoupage.charger_decoupage()
    )
    verifier_test_seul(table_test, decoupage_table)

    X = table_test.drop(columns=[cible])
    y = table_test[cible].to_numpy()
    predictions = modele_ajuste.predict(X)
    metriques = {
        "rmse": float(root_mean_squared_error(y, predictions)),
        "mae": float(mean_absolute_error(y, predictions)),
        "r2": float(r2_score(y, predictions)),
    }
    with suivre("evaluation_test_clv", {"n_comptes": len(y)}, actif=suivi) as suivi_test:
        suivi_test.mesure.update(metriques)
    return {
        "metriques": metriques,
        "predictions": pd.Series(predictions, index=table_test.index, name="prediction"),
        "run_id": suivi_test.run_id,
    }
