"""Tests saas_churn.data.cleaning — couche silver."""

from __future__ import annotations

import warnings

import pandas as pd
import pytest

from saas_churn.data import cleaning
from saas_churn.data.loaders import charger_clients, charger_plans


def texte(*valeurs):
    """Série telle que produite par le bronze : objets texte, None pour un manquant."""
    return pd.Series(valeurs, dtype=object, name="colonne")


# --- Règle 1 : décimaux ---------------------------------------------------------------


def test_decimal_formats_point_virgule_unite():
    resultat = cleaning.convertir_decimal(texte("42.9", "42,9", "42.9%", "42,9 %", None), "%")
    attendu = pd.Series([42.9, 42.9, 42.9, 42.9, float("nan")], name="colonne")
    pd.testing.assert_series_equal(resultat, attendu)


def test_decimal_unite_apres_espace_insecable():
    resultat = cleaning.convertir_decimal(texte("494.07 €", "494,07 €"), "€")
    assert resultat.tolist() == [494.07, 494.07]


@pytest.mark.parametrize("valeur", ["1,234", "1.234", "1 234,56"])
def test_decimal_separateur_de_milliers_rejete(valeur):
    with pytest.raises(ValueError, match="format numérique"):
        cleaning.convertir_decimal(texte(valeur), "€")


def test_decimal_unite_etrangere_a_la_colonne_rejetee():
    with pytest.raises(ValueError, match="format numérique"):
        cleaning.convertir_decimal(texte("42.9 €"), "%")
    with pytest.raises(ValueError, match="format numérique"):
        cleaning.convertir_decimal(texte("4.1 h"), None)


# --- Règle 2 : dates ------------------------------------------------------------------


def test_date_trois_formats():
    resultat = cleaning.convertir_date(texte("2024-03-04", "04/03/2024", "04 Mar 2024", None))
    assert resultat.iloc[:3].tolist() == [pd.Timestamp("2024-03-04")] * 3
    assert pd.isna(resultat.iloc[3])


def test_date_jjmm_imposee_une_date_mmjj_est_rejetee():
    with pytest.raises(ValueError, match="format de date"):
        cleaning.convertir_date(texte("03/25/2024"))


@pytest.mark.parametrize("valeur", ["04 Mars 2024", "2024/03/04", "4 mars"])
def test_date_inconvertible_rejetee(valeur):
    with pytest.raises(ValueError, match="format de date"):
        cleaning.convertir_date(texte(valeur))


# --- Règle 3 : catégories -------------------------------------------------------------


def test_categorie_casse_et_espaces_ignores():
    resultat = cleaning.normaliser_categorie(
        texte(" santé ", "SANTÉ", "Santé", None), cleaning.REFERENTIELS["secteur"]
    )
    assert resultat.iloc[:3].tolist() == ["Santé"] * 3
    assert pd.isna(resultat.iloc[3])


def test_categorie_hors_referentiel_rejetee():
    with pytest.raises(ValueError, match="hors référentiel"):
        cleaning.normaliser_categorie(texte("Sante"), cleaning.REFERENTIELS["secteur"])


# --- Règle 4 : entiers ----------------------------------------------------------------


def test_entier_sans_manquant_en_int64():
    assert cleaning.convertir_entier(texte("3", "0")).dtype == "int64"


def test_entier_avec_manquant_en_int64_nullable():
    resultat = cleaning.convertir_entier(texte("3", None))
    assert resultat.dtype == "Int64"
    assert pd.isna(resultat.iloc[1])


def test_entier_decimal_rejete():
    with pytest.raises(ValueError, match="format entier"):
        cleaning.convertir_entier(texte("3.0"))


# --- Règle 5 : vides ------------------------------------------------------------------


def test_vides_en_nan_sans_toucher_au_lignage():
    bronze = pd.DataFrame({"_ligne_source": [2, 3], "csat": ["4", ""]})
    silver = cleaning.vides_en_nan(bronze)
    assert pd.isna(silver.loc[1, "csat"])
    assert silver["_ligne_source"].dtype == "int64"
    assert bronze.loc[1, "csat"] == ""  # le bronze n'est pas modifié


# --- Règle 6 : doublons ---------------------------------------------------------------


def test_doublon_ne_differant_que_par_le_format_supprime_apres_conversion():
    brut = pd.DataFrame(
        {"_ligne_source": [2, 3], "client_id": ["CLI-1", "CLI-1"], "taux": ["42,9", "42.9"]}
    )
    # Sur le brut, les deux lignes paraissent différentes...
    assert len(brut.drop_duplicates(subset=["client_id", "taux"])) == 2
    # ...après conversion, ce sont bien des doublons.
    converti = brut.assign(taux=cleaning.convertir_decimal(brut["taux"], None))
    resultat = cleaning.supprimer_doublons(converti)
    assert resultat["_ligne_source"].tolist() == [2]


def test_meme_identifiant_valeurs_differentes_rejete():
    conflit = pd.DataFrame(
        {"_ligne_source": [2, 3], "client_id": ["CLI-1", "CLI-1"], "csat": [4, 2]}
    )
    with pytest.raises(ValueError, match="identifiant en conflit"):
        cleaning.supprimer_doublons(conflit)


# --- Règle 7 et contrôles -------------------------------------------------------------


def test_date_extraction_ajoutee():
    silver = cleaning.ajouter_date_extraction(pd.DataFrame({"a": [1, 2]}), "2025-02-01")
    assert (silver["date_extraction"] == pd.Timestamp("2025-02-01")).all()
    # même résolution que les dates converties, sinon parquet ne restitue pas le type
    assert silver["date_extraction"].dtype == "datetime64[ns]"


def test_controles_detectent_la_violation_et_elle_seule():
    plans = pd.DataFrame({"plan": ["Pro"], "fonctionnalites_incluses": [16]})
    clients = pd.DataFrame(
        {
            "utilisateurs_actifs": [5, 12],  # ligne 2 : plus d'actifs que de sièges
            "sieges_souscrits": [10, 10],
            "fonctionnalites_utilisees": [4, 4],
            "fonctionnalites_total": [16, 16],
            "taux_adoption_pct": [50.0, None],
            "jour_souscription": ["lundi", "lundi"],
            "date_souscription": pd.to_datetime(["2024-03-04", "2024-03-04"]),
            "connexions_30j": [3, 3],
            "derniere_connexion_jours": [2, 2],
            "plan": ["Pro", "Pro"],
        }
    )
    resultat = cleaning.controler_coherence(clients, plans).set_index("controle")
    assert resultat.at["utilisateurs_actifs ≤ sieges_souscrits", "violations"] == 1
    assert resultat["violations"].sum() == 1
    # le taux manquant de la ligne 2 n'est pas vérifié, donc pas compté comme violation
    assert resultat.at["taux_adoption_pct = 100 × actifs / sièges", "lignes_verifiees"] == 1


# --- Données réelles ------------------------------------------------------------------


@pytest.fixture(scope="module")
def bronze_reel():
    return charger_clients()


def test_silver_reel(bronze_reel):
    copie = bronze_reel.copy()
    silver = cleaning.construire_silver_clients(bronze_reel)

    pd.testing.assert_frame_equal(bronze_reel, copie)  # le bronze reste intact
    assert silver["client_id"].is_unique
    assert silver["date_souscription"].notna().all()
    assert silver["date_souscription"].dtype == "datetime64[ns]"
    for colonne, referentiel in cleaning.REFERENTIELS.items():
        assert set(silver[colonne].dropna()) == set(referentiel)
    pd.testing.assert_frame_equal(silver, cleaning.construire_silver_clients(bronze_reel))
    assert silver["commentaire_csm"].dtype == "string"


def test_silver_relu_a_l_identique_depuis_parquet(bronze_reel, tmp_path):
    """Types et valeurs manquantes survivent à l'enregistrement, sans avertissement."""
    clients = cleaning.ajouter_date_extraction(
        cleaning.construire_silver_clients(bronze_reel), "2025-02-15"
    )
    plans = cleaning.construire_silver_plans(charger_plans())
    for nom, df in {"clients": clients, "plans": plans}.items():
        chemin = tmp_path / f"{nom}.parquet"
        df.to_parquet(chemin, index=False)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            pd.testing.assert_frame_equal(pd.read_parquet(chemin), df)


def test_silver_plans_reel():
    plans = cleaning.construire_silver_plans(charger_plans())
    assert plans["plan"].tolist() == list(cleaning.REFERENTIELS["plan"])
    assert plans["support_dedie"].dtype == "boolean"
