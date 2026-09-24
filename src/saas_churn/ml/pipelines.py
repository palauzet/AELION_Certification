"""Pipelines scikit-learn non ajustés, un par famille de modèles comparée — C4.

Un pipeline ici est une fabrique : il assemble comblement, transformation et modèle, sans rien
ajuster. C'est la traduction en code des décisions écrites en 7.2 (comblement) et 7.4 (échelle,
encodage) — chaque décision qui dépend de la famille de modèles, et non de la donnée, vit ici et
non dans la couche gold, qui reste identique pour tous les modèles comparés.

Chaque fabrique reçoit la matrice **explicative** (la cible déjà séparée par l'appelant, à la
manière `pipeline.fit(X, y)`) : les colonnes numériques et catégorielles sont déterminées par
leur dtype à l'ajustement, pas par une liste recopiée ici. Une variable ajoutée en gold apparaît
donc dans l'un des deux groupes sans qu'il faille modifier ce module.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    FunctionTransformer,
    OneHotEncoder,
    OrdinalEncoder,
    StandardScaler,
)
from xgboost import XGBClassifier, XGBRegressor

from saas_churn import config
from saas_churn.data import cleaning

# Seuil retenu en 7.4 : asymétrie avant transformation supérieure à 2, ce qui isole exactement
# les cinq variables les plus déséquilibrées mesurées dans cette section. Liste figée et non
# recalculée à chaque appel : une décision de préparation ne dépend pas du jeu qui appelle ce
# module (entraînement, réglage, ou un lot à scorer plus tard).
COLONNES_ECHELLE_LOG = (
    "utilisateurs_actifs",
    "revenu_mensuel_recurrent_eur",
    "derniere_connexion_jours",
    "sieges_souscrits",
    "heures_usage_30j",
)

MODALITE_INCONNUE = "inconnu"


def colonnes_par_type(table: pd.DataFrame) -> tuple[list[str], list[str]]:
    """Sépare numériques et catégorielles d'après le dtype de la table reçue.

    Les colonnes catégorielles de gold sont de type `string` (silver ne relâche jamais cette
    convention) ; tout le reste est numérique, entier nullable compris.
    """
    categorielles = [c for c in table.columns if table[c].dtype == "string"]
    numeriques = [c for c in table.columns if c not in categorielles]
    return numeriques, categorielles


def _numeriques_log(table: pd.DataFrame) -> list[str]:
    numeriques, _ = colonnes_par_type(table)
    return [c for c in numeriques if c in COLONNES_ECHELLE_LOG]


def _numeriques_brutes(table: pd.DataFrame) -> list[str]:
    numeriques, _ = colonnes_par_type(table)
    return [c for c in numeriques if c not in COLONNES_ECHELLE_LOG]


def _numeriques_toutes(table: pd.DataFrame) -> list[str]:
    numeriques, _ = colonnes_par_type(table)
    return numeriques


def _categorielles(table: pd.DataFrame) -> list[str]:
    _, categorielles = colonnes_par_type(table)
    return categorielles


def _categorielles_sans_plan(table: pd.DataFrame) -> list[str]:
    return [c for c in _categorielles(table) if c != "plan"]


def _colonne_plan(table: pd.DataFrame) -> list[str]:
    return [c for c in _categorielles(table) if c == "plan"]


def _vers_flottant(table: pd.DataFrame) -> pd.DataFrame:
    """Entier nullable (`Int64`) → `float64` : `pd.NA` devient un `NaN` lisible en aval.

    Sans conversion, un comblement ou une compression logarithmique appliqués à une colonne
    `Int64` produiraient un résultat de type `object`, que les étapes suivantes ne savent pas
    lire.
    """
    return table.astype("float64")


def _vers_categorie(table: pd.DataFrame) -> pd.DataFrame:
    """`string` → `category` : le format que le gradient boosting sait lire nativement."""
    return table.astype("category")


def _vers_objet(table: pd.DataFrame) -> pd.DataFrame:
    """`string` (marqueur `pd.NA`) → `object` (marqueur `NaN`).

    Comparer `pd.NA` à lui-même lève `TypeError: boolean value of NA is ambiguous` dans
    `SimpleImputer`, qui attend le marqueur `NaN` habituel de scikit-learn. Une conversion
    directe en `object` ne suffit pas : elle conserve `pd.NA` tel quel, sans le remplacer.
    """
    return table.astype(object).where(table.notna(), np.nan)


def _retirer_colonnes(table: pd.DataFrame, colonnes: Sequence[str]) -> pd.DataFrame:
    """Retire les colonnes exclues ; une colonne absente (lot à scorer) est ignorée."""
    return table.drop(columns=[c for c in colonnes if c in table.columns])


def _avec_exclusion(pipeline: Pipeline, exclure: Sequence[str]) -> Pipeline:
    """Ajoute, en tête de pipeline, une étape qui écarte des colonnes brutes.

    L'exclusion vit **dans le pipeline** et non dans la couche gold : les leurres présumés y restent
    (7.5, la démonstration qu'en demande le cahier des charges suppose de les garder), et un lot à
    scorer garde exactement les mêmes colonnes brutes que la table d'entraînement. Sans colonne à
    exclure, le pipeline est rendu tel quel.
    """
    if not exclure:
        return pipeline
    exclusion = FunctionTransformer(_retirer_colonnes, kw_args={"colonnes": tuple(exclure)})
    return Pipeline([("exclusion", exclusion), *pipeline.steps])


def pipeline_lineaire(plan_ordinal: bool = False, exclure: Sequence[str] = ()) -> Pipeline:
    """Comblement → compression log ciblée → encodage disjonctif → échelle → régression.

    Ordre annoncé en 7.4 : l'échelle porte sur la matrice entière, indicatrices comprises, une
    fois l'encodage fait — une régression logistique subit chaque colonne à proportion de son
    coefficient, indicatrices y compris.

    `plan_ordinal=True` (8.5.8) : `plan` seul passe par un encodage ordinal, dans l'ordre des prix
    (`cleaning.REFERENTIELS["plan"]`) plutôt que par le disjonctif — l'hypothèse envisagée en 7.4
    sans être mise en œuvre. Les sept autres catégorielles restent en disjonctif, sans hypothèse
    d'ordre à leur sujet.

    `exclure` (9.6) : colonnes brutes écartées en tête de pipeline (voir `_avec_exclusion`).
    """
    categorielle_disjonctive = (
        "categorielle",
        Pipeline(
            [
                ("objet", FunctionTransformer(_vers_objet)),
                (
                    "comblement",
                    SimpleImputer(strategy="constant", fill_value=MODALITE_INCONNUE),
                ),
                ("encodage", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        ),
        _categorielles_sans_plan if plan_ordinal else _categorielles,
    )
    transformateurs = [
        (
            "numerique_log",
            Pipeline(
                [
                    ("flottant", FunctionTransformer(_vers_flottant)),
                    ("comblement", SimpleImputer(strategy="median")),
                    ("log", FunctionTransformer(np.log1p)),
                ]
            ),
            _numeriques_log,
        ),
        (
            "numerique_brute",
            Pipeline(
                [
                    ("flottant", FunctionTransformer(_vers_flottant)),
                    ("comblement", SimpleImputer(strategy="median")),
                ]
            ),
            _numeriques_brutes,
        ),
        categorielle_disjonctive,
    ]
    if plan_ordinal:
        modalites_plan = [*cleaning.REFERENTIELS["plan"], MODALITE_INCONNUE]
        transformateurs.append(
            (
                "plan_ordinal",
                Pipeline(
                    [
                        ("objet", FunctionTransformer(_vers_objet)),
                        (
                            "comblement",
                            SimpleImputer(strategy="constant", fill_value=MODALITE_INCONNUE),
                        ),
                        (
                            "encodage",
                            OrdinalEncoder(
                                categories=[modalites_plan],
                                handle_unknown="use_encoded_value",
                                unknown_value=-1,
                            ),
                        ),
                    ]
                ),
                _colonne_plan,
            )
        )
    pretraitement = ColumnTransformer(transformers=transformateurs)
    return _avec_exclusion(
        Pipeline(
            [
                ("pretraitement", pretraitement),
                ("echelle", StandardScaler()),
                ("modele", LogisticRegression(max_iter=1000, random_state=config.GRAINE)),
            ]
        ),
        exclure,
    )


def pipeline_foret(exclure: Sequence[str] = ()) -> Pipeline:
    """Comblement → encodage disjonctif → forêt aléatoire.

    Ni échelle ni compression : un arbre ne découpe que sur des seuils, insensibles à l'ordre de
    grandeur d'une variable.
    """
    pretraitement = ColumnTransformer(
        transformers=[
            (
                "numerique",
                Pipeline(
                    [
                        ("flottant", FunctionTransformer(_vers_flottant)),
                        ("comblement", SimpleImputer(strategy="median")),
                    ]
                ),
                _numeriques_toutes,
            ),
            (
                "categorielle",
                Pipeline(
                    [
                        ("objet", FunctionTransformer(_vers_objet)),
                        (
                            "comblement",
                            SimpleImputer(strategy="constant", fill_value=MODALITE_INCONNUE),
                        ),
                        ("encodage", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                _categorielles,
            ),
        ]
    )
    return _avec_exclusion(
        Pipeline(
            [
                ("pretraitement", pretraitement),
                ("modele", RandomForestClassifier(random_state=config.GRAINE)),
            ]
        ),
        exclure,
    )


def pipeline_boosting(exclure: Sequence[str] = ()) -> Pipeline:
    """Comblement des numériques → stockage `category` des catégorielles → gradient boosting.

    Aucun encodage disjonctif : XGBoost traite `category` nativement, à la meilleure coupure
    trouvée à chaque nœud. Aucune imputation des numériques n'est nécessaire non plus — XGBoost
    apprend une direction de coupure dédiée aux valeurs manquantes plutôt que de les combler par
    une valeur choisie d'avance ; combler ici effacerait cette information sans raison. Seul le
    passage en `category` reste nécessaire, ce n'est pas une transformation apprise.
    """
    pretraitement = ColumnTransformer(
        transformers=[
            ("numerique", FunctionTransformer(_vers_flottant), _numeriques_toutes),
            ("categorielle", FunctionTransformer(_vers_categorie), _categorielles),
        ]
    ).set_output(transform="pandas")
    return _avec_exclusion(
        Pipeline(
            [
                ("pretraitement", pretraitement),
                (
                    "modele",
                    XGBClassifier(
                        enable_categorical=True,
                        tree_method="hist",
                        random_state=config.GRAINE,
                    ),
                ),
            ]
        ),
        exclure,
    )


FAMILLES: dict[str, Callable[..., Pipeline]] = {
    "lineaire": pipeline_lineaire,
    "foret": pipeline_foret,
    "boosting": pipeline_boosting,
}


def pipeline_lineaire_regression() -> TransformedTargetRegressor:
    """Même prétraitement que `pipeline_lineaire`, régression Ridge plutôt que logistique.

    La cible (valeur vie client) est enveloppée en `log1p` / `expm1` : son asymétrie brute (5,6)
    tombe à 0,18 en log — sans cette transformation, l'erreur quadratique serait dominée par une
    poignée de comptes à très forte valeur, pour les trois familles (8.7).
    """
    categorielle_disjonctive = (
        "categorielle",
        Pipeline(
            [
                ("objet", FunctionTransformer(_vers_objet)),
                (
                    "comblement",
                    SimpleImputer(strategy="constant", fill_value=MODALITE_INCONNUE),
                ),
                ("encodage", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        ),
        _categorielles,
    )
    transformateurs = [
        (
            "numerique_log",
            Pipeline(
                [
                    ("flottant", FunctionTransformer(_vers_flottant)),
                    ("comblement", SimpleImputer(strategy="median")),
                    ("log", FunctionTransformer(np.log1p)),
                ]
            ),
            _numeriques_log,
        ),
        (
            "numerique_brute",
            Pipeline(
                [
                    ("flottant", FunctionTransformer(_vers_flottant)),
                    ("comblement", SimpleImputer(strategy="median")),
                ]
            ),
            _numeriques_brutes,
        ),
        categorielle_disjonctive,
    ]
    pretraitement = ColumnTransformer(transformers=transformateurs)
    pipeline = Pipeline(
        [
            ("pretraitement", pretraitement),
            ("echelle", StandardScaler()),
            ("modele", Ridge(random_state=config.GRAINE)),
        ]
    )
    return TransformedTargetRegressor(regressor=pipeline, func=np.log1p, inverse_func=np.expm1)


def pipeline_foret_regression() -> TransformedTargetRegressor:
    """Même prétraitement que `pipeline_foret`, forêt de régression — cible en `log1p` (8.7),
    comme les deux autres familles de régression, pour une comparaison à métriques comparables."""
    pretraitement = ColumnTransformer(
        transformers=[
            (
                "numerique",
                Pipeline(
                    [
                        ("flottant", FunctionTransformer(_vers_flottant)),
                        ("comblement", SimpleImputer(strategy="median")),
                    ]
                ),
                _numeriques_toutes,
            ),
            (
                "categorielle",
                Pipeline(
                    [
                        ("objet", FunctionTransformer(_vers_objet)),
                        (
                            "comblement",
                            SimpleImputer(strategy="constant", fill_value=MODALITE_INCONNUE),
                        ),
                        ("encodage", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                _categorielles,
            ),
        ]
    )
    pipeline = Pipeline(
        [
            ("pretraitement", pretraitement),
            ("modele", RandomForestRegressor(random_state=config.GRAINE)),
        ]
    )
    return TransformedTargetRegressor(regressor=pipeline, func=np.log1p, inverse_func=np.expm1)


def pipeline_boosting_regression() -> TransformedTargetRegressor:
    """Même prétraitement que `pipeline_boosting`, gradient boosting de régression — cible en
    `log1p` (8.7), comme les deux autres familles de régression."""
    pretraitement = ColumnTransformer(
        transformers=[
            ("numerique", FunctionTransformer(_vers_flottant), _numeriques_toutes),
            ("categorielle", FunctionTransformer(_vers_categorie), _categorielles),
        ]
    ).set_output(transform="pandas")
    pipeline = Pipeline(
        [
            ("pretraitement", pretraitement),
            (
                "modele",
                XGBRegressor(
                    enable_categorical=True,
                    tree_method="hist",
                    random_state=config.GRAINE,
                ),
            ),
        ]
    )
    return TransformedTargetRegressor(regressor=pipeline, func=np.log1p, inverse_func=np.expm1)


FAMILLES_REGRESSION = {
    "lineaire": pipeline_lineaire_regression,
    "foret": pipeline_foret_regression,
    "boosting": pipeline_boosting_regression,
}
