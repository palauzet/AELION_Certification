"""Tests saas_churn.ml.pipelines — fabriques non ajustées, une par famille comparée."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from saas_churn import config
from saas_churn.ml import pipelines


@pytest.fixture(scope="module")
def gold() -> pd.DataFrame:
    """Un extrait réel de la table gold : dtypes fidèles (`string`, `Int64`), manquants compris."""
    return pd.read_parquet(config.GOLD_CHURN).head(200)


@pytest.fixture(scope="module")
def X(gold: pd.DataFrame) -> pd.DataFrame:
    return gold.drop(columns=[config.TARGET_CLASSIFICATION])


@pytest.fixture(scope="module")
def y(gold: pd.DataFrame) -> pd.Series:
    return gold[config.TARGET_CLASSIFICATION]


def test_colonnes_par_type_separe_selon_le_dtype(X: pd.DataFrame) -> None:
    numeriques, categorielles = pipelines.colonnes_par_type(X)
    assert set(numeriques) | set(categorielles) == set(X.columns)
    assert set(numeriques).isdisjoint(categorielles)
    assert all(X[c].dtype == "string" for c in categorielles)
    assert all(X[c].dtype != "string" for c in numeriques)


def test_colonnes_par_type_ignore_une_colonne_ajoutee(X: pd.DataFrame) -> None:
    """Une colonne inconnue de ce module apparaît quand même dans l'un des deux groupes."""
    enrichi = X.assign(nouvelle_variable=1.5)
    numeriques, _ = pipelines.colonnes_par_type(enrichi)
    assert "nouvelle_variable" in numeriques


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_pipeline_ajuste_et_produit_des_probabilites(
    nom: str, X: pd.DataFrame, y: pd.Series
) -> None:
    modele = pipelines.FAMILLES[nom]()
    modele.fit(X, y)
    probabilites = modele.predict_proba(X)[:, 1]
    assert probabilites.shape == (len(X),)
    assert ((probabilites >= 0) & (probabilites <= 1)).all()


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_absence_d_etat_une_ligne_seule_donne_le_meme_resultat(
    nom: str, X: pd.DataFrame, y: pd.Series
) -> None:
    modele = pipelines.FAMILLES[nom]()
    modele.fit(X, y)
    en_lot = modele.predict_proba(X)[:, 1]
    ligne_isolee = modele.predict_proba(X.iloc[[5]])[:, 1]
    assert ligne_isolee[0] == pytest.approx(en_lot[5])


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_un_lot_de_scoring_traverse_un_pipeline_ajuste(
    nom: str, X: pd.DataFrame, y: pd.Series
) -> None:
    """Un lot à scorer porte les mêmes colonnes explicatives, sans cible — c'est déjà le cas ici."""
    modele = pipelines.FAMILLES[nom]()
    modele.fit(X, y)
    lot = X.tail(10)
    probabilites = modele.predict_proba(lot)[:, 1]
    assert probabilites.shape == (10,)


def test_modalite_inconnue_ne_fait_pas_echouer_le_lineaire(X: pd.DataFrame, y: pd.Series) -> None:
    modele = pipelines.pipeline_lineaire()
    modele.fit(X, y)
    inedit = X.iloc[[0]].copy()
    inedit["secteur"] = pd.array(["Secteur jamais vu à l'ajustement"], dtype="string")
    probabilite = modele.predict_proba(inedit)[:, 1]
    assert probabilite.shape == (1,)
    assert 0 <= probabilite[0] <= 1


def test_modalite_inconnue_produit_des_indicatrices_nulles(X: pd.DataFrame, y: pd.Series) -> None:
    """Comportement documenté : `handle_unknown="ignore"` met à 0 toutes les indicatrices du
    groupe plutôt que d'échouer — la ligne perd l'information de secteur, elle n'arrête rien."""
    modele = pipelines.pipeline_lineaire()
    modele.fit(X, y)
    encodeur = modele.named_steps["pretraitement"].named_transformers_["categorielle"].named_steps[
        "encodage"
    ]
    colonnes_secteur = [i for i, c in enumerate(encodeur.get_feature_names_out()) if "secteur" in c]

    connu = X.iloc[[0]].copy()
    inedit = connu.copy()
    inedit["secteur"] = pd.array(["Secteur jamais vu à l'ajustement"], dtype="string")

    matrice = modele.named_steps["pretraitement"].transform(inedit)
    assert (matrice[0, colonnes_secteur] == 0).all()


def test_variables_construites_absentes_ne_font_pas_echouer_les_pipelines(
    X: pd.DataFrame, y: pd.Series
) -> None:
    """`ecart_sla_h` compte des valeurs manquantes réelles dans gold — le comblement doit les
    couvrir sans intervention particulière, y compris pour les colonnes `Int64` nullables."""
    assert X[["ecart_sla_h", "nb_integrations"]].isna().any().all()
    for nom in ("lineaire", "foret", "boosting"):
        modele = pipelines.FAMILLES[nom]()
        modele.fit(X, y)
        probabilites = modele.predict_proba(X)[:, 1]
        assert not np.isnan(probabilites).any()


def test_plan_ordinal_donne_une_colonne_au_lieu_de_quatre(X: pd.DataFrame, y: pd.Series) -> None:
    """8.5.8 : `plan` en ordinal remplace ses quatre indicatrices par une seule colonne — les
    sept autres catégorielles restent en disjonctif, donc l'écart de colonnes vaut exactement 3."""
    disjonctif = pipelines.pipeline_lineaire(plan_ordinal=False)
    ordinal = pipelines.pipeline_lineaire(plan_ordinal=True)
    disjonctif.fit(X, y)
    ordinal.fit(X, y)
    colonnes_disjonctif = disjonctif.named_steps["pretraitement"].transform(X).shape[1]
    colonnes_ordinal = ordinal.named_steps["pretraitement"].transform(X).shape[1]
    assert colonnes_disjonctif - colonnes_ordinal == 3


def test_plan_ordinal_produit_des_probabilites(X: pd.DataFrame, y: pd.Series) -> None:
    modele = pipelines.pipeline_lineaire(plan_ordinal=True)
    modele.fit(X, y)
    probabilites = modele.predict_proba(X)[:, 1]
    assert ((probabilites >= 0) & (probabilites <= 1)).all()


# --- Exclusion de colonnes dans le pipeline (9.6) ------------------------------------------------


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_une_colonne_exclue_ne_change_aucune_prediction(
    nom: str, X: pd.DataFrame, y: pd.Series
) -> None:
    """Permuter une colonne exclue laisse toutes les prédictions inchangées : elle est ignorée."""
    modele = pipelines.FAMILLES[nom](exclure=("secteur", "pays"))
    modele.fit(X, y)
    reference = modele.predict_proba(X)[:, 1]

    permute = X.copy()
    for colonne in ("secteur", "pays"):
        permute[colonne] = permute[colonne].sample(frac=1, random_state=0).to_numpy()
    assert modele.predict_proba(permute)[:, 1] == pytest.approx(reference)


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_un_lot_sans_les_colonnes_exclues_traverse_le_pipeline(
    nom: str, X: pd.DataFrame, y: pd.Series
) -> None:
    modele = pipelines.FAMILLES[nom](exclure=("secteur", "pays"))
    modele.fit(X, y)
    lot = X.tail(10).drop(columns=["secteur", "pays"])
    assert modele.predict_proba(lot)[:, 1].shape == (10,)


def test_sans_exclusion_le_pipeline_est_inchange() -> None:
    assert [nom for nom, _ in pipelines.pipeline_lineaire().steps][0] == "pretraitement"
    assert [nom for nom, _ in pipelines.pipeline_lineaire(exclure=("pays",)).steps][0] == (
        "exclusion"
    )


# --- Régression, cible secondaire (8.7) --------------------------------------------------------


@pytest.fixture(scope="module")
def gold_clv() -> pd.DataFrame:
    return pd.read_parquet(config.GOLD_CLV).head(200)


@pytest.fixture(scope="module")
def X_clv(gold_clv: pd.DataFrame) -> pd.DataFrame:
    return gold_clv.drop(columns=[config.TARGET_REGRESSION])


@pytest.fixture(scope="module")
def y_clv(gold_clv: pd.DataFrame) -> pd.Series:
    return gold_clv[config.TARGET_REGRESSION]


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_pipeline_regression_ajuste_et_produit_des_valeurs_positives(
    nom: str, X_clv: pd.DataFrame, y_clv: pd.Series
) -> None:
    """La cible (valeur vie client) est strictement positive ; le retour de l'échelle log
    (`expm1`) doit le rester."""
    modele = pipelines.FAMILLES_REGRESSION[nom]()
    modele.fit(X_clv, y_clv)
    predictions = modele.predict(X_clv)
    assert predictions.shape == (len(X_clv),)
    assert (predictions > 0).all()


@pytest.mark.parametrize("nom", ["lineaire", "foret", "boosting"])
def test_absence_d_etat_regression_une_ligne_seule_donne_le_meme_resultat(
    nom: str, X_clv: pd.DataFrame, y_clv: pd.Series
) -> None:
    modele = pipelines.FAMILLES_REGRESSION[nom]()
    modele.fit(X_clv, y_clv)
    en_lot = modele.predict(X_clv)
    ligne_isolee = modele.predict(X_clv.iloc[[5]])
    assert ligne_isolee[0] == pytest.approx(en_lot[5])


def test_pipeline_regression_variables_construites_absentes_sans_echec(
    X_clv: pd.DataFrame, y_clv: pd.Series
) -> None:
    assert X_clv[["ecart_sla_h", "nb_integrations"]].isna().any().all()
    for nom in ("lineaire", "foret", "boosting"):
        modele = pipelines.FAMILLES_REGRESSION[nom]()
        modele.fit(X_clv, y_clv)
        predictions = modele.predict(X_clv)
        assert not np.isnan(predictions).any()
