"""Tests saas_churn.data.loaders — couche bronze."""

from __future__ import annotations

from pathlib import Path

import pytest

from saas_churn import config
from saas_churn.data.loaders import COLONNE_LIGNE_SOURCE, charger_clients, charger_plans

CSV_BRUT = (
    "client_id,taux_adoption_pct,csat,commentaire_csm\n"
    'CLI-000001,"42,9",NA,\n'
    "CLI-000002,55.0%,4,Compte dans la moyenne.\n"
)


@pytest.fixture
def bronze(tmp_path: Path):
    chemin = tmp_path / "brut.csv"
    chemin.write_text(CSV_BRUT, encoding="utf-8-sig")
    return charger_clients(chemin)


def test_tout_est_lu_en_texte(bronze):
    source = bronze.drop(columns=COLONNE_LIGNE_SOURCE)
    assert all(isinstance(v, str) for v in source.to_numpy().ravel())
    assert bronze.loc[0, "taux_adoption_pct"] == "42,9"
    assert bronze.loc[1, "taux_adoption_pct"] == "55.0%"


def test_vides_et_na_conserves_tels_quels(bronze):
    assert bronze.loc[0, "csat"] == "NA"
    assert bronze.loc[0, "commentaire_csm"] == ""
    assert not bronze.isna().any().any()


def test_ligne_source_en_tete_et_numerotee_depuis_2(bronze):
    assert bronze.columns[0] == COLONNE_LIGNE_SOURCE
    assert bronze[COLONNE_LIGNE_SOURCE].tolist() == [2, 3]


def test_bom_retire_du_nom_de_colonne(bronze):
    assert "client_id" in bronze.columns


@pytest.mark.parametrize(
    ("chemin", "charger"),
    [
        (config.BRONZE_CLIENTS, charger_clients),
        (config.BRONZE_CLIENTS_SAMPLE, charger_clients),
        (config.BRONZE_PLANS, charger_plans),
    ],
    ids=["complet", "echantillon", "catalogue"],
)
def test_fichiers_reels(chemin, charger):
    """Aucun champ multiligne ni ligne vide : `_ligne_source` suit bien le fichier."""
    df = charger(chemin)
    nb_lignes = len(chemin.read_text(encoding=config.BRONZE_ENCODING).splitlines())
    assert df[COLONNE_LIGNE_SOURCE].iloc[-1] == nb_lignes
    assert not df.isna().any().any()
