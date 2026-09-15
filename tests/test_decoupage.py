"""Tests saas_churn.data.decoupage — découpage entraînement / test."""

from __future__ import annotations

import pandas as pd
import pytest

from saas_churn import config
from saas_churn.data import cleaning
from saas_churn.data.decoupage import (
    ENTRAINEMENT,
    TEST,
    charger_decoupage,
    decouper,
    extraire,
    fixer_decoupage,
)
from saas_churn.data.loaders import charger_clients


@pytest.fixture
def clients():
    """1 000 comptes dont 200 résiliations."""
    return pd.DataFrame(
        {
            "client_id": [f"CLI-{i:06d}" for i in range(1000)],
            "churn": [1 if i % 5 == 0 else 0 for i in range(1000)],
        }
    )


def test_proportions_et_stratification(clients):
    decoupage = decouper(clients)
    test = extraire(clients, decoupage, TEST)
    assert len(test) == 200
    assert len(extraire(clients, decoupage, ENTRAINEMENT)) == 800
    # 20 % des 200 résiliations, à un compte près
    assert abs(int(test["churn"].sum()) - 40) <= 1


def test_aucun_compte_dans_les_deux_jeux(clients):
    decoupage = decouper(clients)
    ids_test = set(extraire(clients, decoupage, TEST)["client_id"])
    ids_entrainement = set(extraire(clients, decoupage, ENTRAINEMENT)["client_id"])
    assert not ids_test & ids_entrainement
    assert len(ids_test | ids_entrainement) == len(clients)


def test_reproductible_et_independant_de_l_ordre(clients):
    melange = clients.sample(frac=1, random_state=7)
    pd.testing.assert_frame_equal(decouper(clients), decouper(clients))
    pd.testing.assert_frame_equal(decouper(clients), decouper(melange))


def test_identifiant_repete_rejete(clients):
    with pytest.raises(ValueError, match="dédoublonner"):
        decouper(pd.concat([clients, clients.head(1)]))


def test_fichier_cree_puis_relu_et_faisant_foi(clients, tmp_path):
    chemin = tmp_path / "decoupage.csv"
    premier = fixer_decoupage(clients, chemin)
    assert chemin.exists()
    pd.testing.assert_frame_equal(charger_decoupage(chemin), premier)

    # Modification du fichier : c'est lui qui fait foi, pas un nouveau tirage.
    modifie = premier.copy()
    modifie["jeu"] = modifie["jeu"].where(modifie.index != 0, "modifié")
    modifie.to_csv(chemin, index=False, lineterminator="\n")
    assert fixer_decoupage(clients, chemin).loc[0, "jeu"] == "modifié"


def test_fichier_ne_couvrant_pas_les_comptes_rejete(clients, tmp_path):
    chemin = tmp_path / "decoupage.csv"
    fixer_decoupage(clients.head(500), chemin)
    with pytest.raises(ValueError, match="ne couvre pas"):
        fixer_decoupage(clients, chemin)


def test_extraire_rejette_compte_absent_et_jeu_inconnu(clients):
    decoupage = decouper(clients.head(10))
    with pytest.raises(ValueError, match="absent"):
        extraire(clients, decoupage, TEST)
    with pytest.raises(ValueError, match="jeu inconnu"):
        extraire(clients.head(10), decoupage, "validation")


def test_fichier_versionne_conforme_au_code():
    """Le découpage enregistré correspond au tirage que produit le code sur les données réelles."""
    if not config.DECOUPAGE.exists():
        pytest.skip("découpage pas encore enregistré")
    silver = cleaning.construire_silver_clients(charger_clients())
    enregistre = charger_decoupage()
    pd.testing.assert_frame_equal(enregistre, decouper(silver))
    assert (enregistre["jeu"] == TEST).sum() == 1000
