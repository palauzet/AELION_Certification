"""Tests saas_churn.data.features — recalculs déterministes et variables construites."""

from __future__ import annotations

import pandas as pd
import pytest

from saas_churn.data import features


@pytest.fixture
def plans():
    """Deux formules du catalogue, avec des entiers nullables comme en silver."""
    return pd.DataFrame(
        {
            "plan": pd.array(["Starter", "Pro"], dtype="string"),
            "prix_mensuel_par_siege_eur": pd.array([12, 25], dtype="Int64"),
            "fonctionnalites_incluses": pd.array([8, 16], dtype="Int64"),
            "sla_reponse_h": pd.array([24, 12], dtype="Int64"),
        }
    )


@pytest.fixture
def clients():
    """Trois comptes ; le deuxième a un taux d'adoption et un délai de support manquants."""
    return pd.DataFrame(
        {
            "plan": pd.array(["Starter", "Pro", "Pro"], dtype="string"),
            "sieges_souscrits": [10, 4, 3],
            "utilisateurs_actifs": [5, 1, 1],
            "taux_adoption_pct": [50.0, None, 90.0],
            "delai_reponse_support_h": [30.0, None, 9.5],
            "revenu_mensuel_recurrent_eur": [108.0, 100.0, 75.0],
            "fonctionnalites_total": [8, 16, 16],
            "fonctionnalites_utilisees": [2, 8, 4],
        }
    )


def test_recalculer_taux_adoption_complete_les_manquants(clients):
    # 1 actif sur 4 sièges : 25,0 %
    complete = features.recalculer_taux_adoption(clients)
    assert complete["taux_adoption_pct"].tolist() == [50.0, 25.0, 90.0]


def test_recalculer_taux_adoption_arrondit_comme_la_source(clients):
    # 1 actif sur 3 sièges : 33,333… arrondi au dixième, comme les valeurs fournies
    un_tiers = clients.assign(sieges_souscrits=[10, 3, 3], taux_adoption_pct=[50.0, None, 90.0])
    assert features.recalculer_taux_adoption(un_tiers)["taux_adoption_pct"][1] == 33.3


def test_recalculer_taux_adoption_ne_touche_pas_aux_valeurs_presentes(clients):
    # Le compte 3 affiche 90 % là où la formule donnerait 33,3 % : la valeur fournie prime,
    # le recalcul ne corrige rien, il complète.
    complete = features.recalculer_taux_adoption(clients)
    assert complete["taux_adoption_pct"][2] == 90.0


def test_variables_construites_valeurs_calculees_a_la_main(clients, plans):
    gold = features.ajouter_variables_construites(clients, plans)
    # Compte 1, Starter : 30 h de délai pour un SLA de 24 h ; 108 € pour 12 € × 10 sièges ;
    # 2 fonctionnalités utilisées sur 8 incluses.
    assert gold["ecart_sla_h"][0] == pytest.approx(6.0)
    assert gold["ratio_mrr"][0] == pytest.approx(0.9)
    assert gold["part_fonctionnalites"][0] == pytest.approx(0.25)
    # Compte 3, Pro : 9,5 h pour un SLA de 12 h ; 75 € pour 25 € × 3 sièges.
    assert gold["ecart_sla_h"][2] == pytest.approx(-2.5)
    assert gold["ratio_mrr"][2] == pytest.approx(1.0)


def test_variables_construites_en_flottants_ordinaires(clients, plans):
    gold = features.ajouter_variables_construites(clients, plans)
    assert [gold[colonne].dtype for colonne in features.VARIABLES_CONSTRUITES] == ["float64"] * 3


def test_ingredient_manquant_donne_une_variable_manquante(clients, plans):
    # Le délai de support du compte 2 est absent : l'écart au SLA l'est aussi, il ne vaut pas 0.
    gold = features.ajouter_variables_construites(clients, plans)
    assert pd.isna(gold["ecart_sla_h"][1])
    assert gold["ecart_sla_h"].notna().sum() == 2


def test_colonnes_du_catalogue_non_conservees(clients, plans):
    gold = features.ajouter_variables_construites(clients, plans)
    assert not set(features.COLONNES_CATALOGUE) & set(gold.columns)


def test_absence_etat(clients, plans):
    """Une ligne traitée seule donne le même résultat que dans le lot."""
    lot = features.ajouter_variables_construites(
        features.recalculer_taux_adoption(clients), plans
    )
    for position in range(len(clients)):
        seule = clients.iloc[[position]]
        isolee = features.ajouter_variables_construites(
            features.recalculer_taux_adoption(seule), plans
        )
        pd.testing.assert_frame_equal(isolee, lot.iloc[[position]])


def test_plan_absent_du_catalogue_leve_une_erreur(clients, plans):
    inconnu = clients.assign(plan=pd.array(["Starter", "Pro", "Ultimate"], dtype="string"))
    with pytest.raises(ValueError, match="absent du catalogue"):
        features.ajouter_variables_construites(inconnu, plans)


def test_plan_manquant_leve_une_erreur(clients, plans):
    sans_plan = clients.assign(plan=pd.array(["Starter", None, "Pro"], dtype="string"))
    with pytest.raises(ValueError, match="plan manquant"):
        features.ajouter_variables_construites(sans_plan, plans)
