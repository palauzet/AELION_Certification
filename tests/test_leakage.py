"""Tests saas_churn.data.leakage — exclusions par cas d'usage et garde-fous anti-fuite."""

from __future__ import annotations

import warnings

import pandas as pd
import pytest

from saas_churn.data import cleaning, features, leakage

# Variables sans lien détectable avec la résiliation : elles restent en gold, leur exclusion
# éventuelle demandera une démonstration par l'importance des variables.
LEURRES_PRESUMES = ("pays", "code_datacenter", "couleur_theme_interface", "groupe_experimentation")


@pytest.fixture
def silver():
    """Deux comptes portant toutes les colonnes que les exclusions visent."""
    return pd.DataFrame(
        {
            "_ligne_source": [2, 3],
            "client_id": pd.array(["CLI-000001", "CLI-000002"], dtype="string"),
            "date_souscription": pd.to_datetime(["2024-06-01", "2024-09-01"]),
            "plan": pd.array(["Starter", "Pro"], dtype="string"),
            "pays": pd.array(["France", "Suisse"], dtype="string"),
            "code_datacenter": pd.array(["eu-w1", "us-e1"], dtype="string"),
            "couleur_theme_interface": pd.array(["bleu", "vert"], dtype="string"),
            "groupe_experimentation": pd.array(["A", "B"], dtype="string"),
            "sieges_souscrits": [10, 4],
            "utilisateurs_actifs": [5, 1],
            "taux_adoption_pct": [50.0, None],
            "delai_reponse_support_h": [30.0, 9.5],
            "revenu_mensuel_recurrent_eur": [108.0, 100.0],
            "fonctionnalites_total": [8, 16],
            "fonctionnalites_utilisees": [2, 8],
            "commentaire_csm": pd.array(["RAS.", None], dtype="string"),
            "sante_compte_fin_periode": [60, 5],
            "valeur_vie_client_eur": [1200.0, 300.0],
            "churn": [0, 1],
            "date_extraction": pd.to_datetime(["2025-02-15", "2025-02-15"]),
        }
    )


@pytest.fixture
def plans():
    return pd.DataFrame(
        {
            "plan": pd.array(["Starter", "Pro"], dtype="string"),
            "prix_mensuel_par_siege_eur": pd.array([12, 25], dtype="Int64"),
            "sla_reponse_h": pd.array([24, 12], dtype="Int64"),
        }
    )


def test_gold_churn_ne_contient_aucune_colonne_exclue(silver, plans):
    gold = features.construire_gold_churn(silver, plans)
    assert not set(leakage.EXCLUSIONS_CHURN) & set(gold.columns)
    assert leakage.IDENTIFIANT not in gold.columns
    assert "churn" in gold.columns


def test_gold_clv_exclut_le_churn(silver, plans):
    """La règle anti-fuite s'applique symétriquement : l'issue est connue après coup."""
    gold = features.construire_gold_clv(silver, plans)
    assert "churn" not in gold.columns
    assert "valeur_vie_client_eur" in gold.columns


def test_identifiant_en_index_donc_jamais_variable(silver, plans):
    gold = features.construire_gold_churn(silver, plans)
    assert gold.index.name == leakage.IDENTIFIANT
    assert gold.index.tolist() == ["CLI-000001", "CLI-000002"]


def test_leurres_presumes_conserves(silver, plans):
    """Une variable sans pouvoir prédictif s'écarte après démonstration, pas avant."""
    gold = features.construire_gold_churn(silver, plans)
    assert set(LEURRES_PRESUMES) <= set(gold.columns)


def test_variables_construites_presentes(silver, plans):
    gold = features.construire_gold_churn(silver, plans)
    assert set(features.VARIABLES_CONSTRUITES) <= set(gold.columns)


def test_aucune_ligne_perdue(silver, plans):
    assert len(features.construire_gold_churn(silver, plans)) == len(silver)
    assert len(features.construire_gold_clv(silver, plans)) == len(silver)


def test_colonne_a_exclure_absente_leve_une_erreur(silver):
    ampute = silver.drop(columns=["date_souscription"])
    with pytest.raises(ValueError, match="absente"):
        leakage.appliquer(ampute, leakage.EXCLUSIONS_CHURN)


def test_colonne_de_fin_de_periode_absente_toleree(silver):
    """Un lot à scorer ne porte pas ces colonnes : leur absence n'est pas une anomalie."""
    lot = silver.drop(columns=list(cleaning.COLONNES_FIN_DE_PERIODE))
    gold = leakage.appliquer(lot, leakage.EXCLUSIONS_CHURN)
    assert not set(leakage.EXCLUSIONS_CHURN) & set(gold.columns)
    assert "churn" not in gold.columns


def test_justifier_donne_un_motif_par_colonne():
    table = leakage.justifier(leakage.EXCLUSIONS_CHURN)
    assert list(table.index) == list(leakage.EXCLUSIONS_CHURN)
    assert table.index.name == "colonne"
    assert table["motif de l'exclusion"].str.len().min() > 0


def test_gold_relu_a_l_identique_depuis_parquet(silver, plans, tmp_path):
    """L'identifiant est en index : son type doit survivre à l'enregistrement, sans warning."""
    gold = features.construire_gold_churn(silver, plans)
    chemin = tmp_path / "churn.parquet"
    gold.to_parquet(chemin)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        pd.testing.assert_frame_equal(pd.read_parquet(chemin), gold)


def test_les_deux_tables_ont_les_memes_variables_explicatives(silver, plans):
    """Seules les cibles diffèrent : les deux cas d'usage partagent les mêmes entrées."""
    churn = features.construire_gold_churn(silver, plans).drop(columns="churn")
    clv = features.construire_gold_clv(silver, plans).drop(columns="valeur_vie_client_eur")
    assert set(churn.columns) == set(clv.columns)
