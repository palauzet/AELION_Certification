"""Tests saas_churn.data.manifeste — empreintes et traçabilité des tables gold."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from saas_churn.data import manifeste


@pytest.fixture
def table():
    return pd.DataFrame({"a": [1, 2, 3], "b": [0.5, 1.5, 2.5]}, index=["x", "y", "z"])


@pytest.fixture
def sources(tmp_path):
    chemin = tmp_path / "clients.csv"
    chemin.write_text("client_id\nCLI-000001\n", encoding="utf-8")
    return {"clients": chemin}


def test_empreinte_table_stable_entre_deux_appels(table):
    assert manifeste.empreinte_table(table) == manifeste.empreinte_table(table.copy())


def test_empreinte_table_change_avec_une_valeur(table):
    modifiee = table.assign(a=[1, 2, 4])
    assert manifeste.empreinte_table(modifiee) != manifeste.empreinte_table(table)


def test_empreinte_table_change_avec_l_index(table):
    renommee = table.rename(index={"z": "w"})
    assert manifeste.empreinte_table(renommee) != manifeste.empreinte_table(table)


def test_empreinte_table_independante_du_format_de_stockage(table, tmp_path):
    """L'empreinte porte sur le contenu : un aller-retour parquet ne doit pas la changer."""
    chemin = tmp_path / "table.parquet"
    table.to_parquet(chemin)
    assert manifeste.empreinte_table(pd.read_parquet(chemin)) == manifeste.empreinte_table(table)


def test_description_complete(table, sources):
    description = manifeste.decrire(table, "2025-02-15", sources)
    assert description["date_extraction"] == "2025-02-15"
    assert description["lignes"] == 3
    assert description["colonnes"] == ["a", "b"]
    assert len(description["empreinte"]) == 64
    assert len(description["sources"]["clients"]) == 64


def test_enregistrer_conserve_les_autres_sorties(table, sources, tmp_path):
    chemin = tmp_path / "manifeste_gold.json"
    description = manifeste.decrire(table, "2025-02-15", sources)
    manifeste.enregistrer("churn", description, chemin)
    manifeste.enregistrer("clv", description, chemin)

    contenu = json.loads(chemin.read_text(encoding="utf-8"))
    assert sorted(contenu) == ["churn", "clv"]


def test_manifeste_inchange_si_les_donnees_ne_changent_pas(table, sources, tmp_path):
    """Sans horodatage, un fichier identique signifie des tables identiques."""
    chemin = tmp_path / "manifeste_gold.json"
    manifeste.enregistrer("churn", manifeste.decrire(table, "2025-02-15", sources), chemin)
    premier = chemin.read_text(encoding="utf-8")
    manifeste.enregistrer("churn", manifeste.decrire(table, "2025-02-15", sources), chemin)
    assert chemin.read_text(encoding="utf-8") == premier
