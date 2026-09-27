"""Annexes générées par le code (15) : dépendances, paramètres, index des modules."""

from __future__ import annotations

import platform
from pathlib import Path

import pytest

import saas_churn
from saas_churn import annexes, config

PYPROJECT = """\
[project]
name = "essai"
dependencies = [
    "pandas>=2.2",
    "uvicorn[standard]>=0.30",   # un commentaire
    "paquet-introuvable-xyz>=1.0",
]

[project.scripts]
churn-prepare = "saas_churn.data.preparation:main"

[dependency-groups]
dev = ["pytest>=8.3"]
"""


@pytest.fixture
def pyproject(tmp_path: Path) -> Path:
    chemin = tmp_path / "pyproject.toml"
    chemin.write_text(PYPROJECT, encoding="utf-8")
    return chemin


def test_dependances_lit_les_deux_groupes_sans_les_extras(pyproject: Path) -> None:
    table = annexes.dependances(pyproject)
    assert list(table["paquet"]) == ["pandas", "uvicorn", "paquet-introuvable-xyz", "pytest"]
    assert list(table["groupe"]) == ["execution"] * 3 + ["developpement"]
    assert table.set_index("paquet").loc["uvicorn", "contrainte"] == ">=0.30"


def test_dependances_signale_un_paquet_absent(pyproject: Path) -> None:
    table = annexes.dependances(pyproject).set_index("paquet")
    assert table.loc["paquet-introuvable-xyz", "version_installee"] == annexes.ABSENT
    assert table.loc["pandas", "version_installee"] != annexes.ABSENT


def test_paquets_verrouilles(tmp_path: Path) -> None:
    verrou = tmp_path / "uv.lock"
    verrou.write_text(
        'version = 1\n\n[[package]]\nname = "a"\n\n[[package]]\nname = "b"\n', encoding="utf-8"
    )
    assert annexes.paquets_verrouilles(verrou) == 2


def test_comparer_a_la_fiche() -> None:
    table = annexes.comparer_a_la_fiche({"python": platform.python_version(), "pandas": "0.0.1"})
    assert table.loc["python", "identique"]
    assert not table.loc["pandas", "identique"]


def test_parametres_lit_les_valeurs_dans_le_code() -> None:
    liste = (
        ("config", "GRAINE", "graine", "6.1"),
        ("ml.explain", "LEURRES_PRESUMES", "leurres", "9.6"),
    )
    table = annexes.parametres(liste)
    assert table.loc["config.GRAINE", "valeur"] == str(config.GRAINE)
    assert "pays" in table.loc["ml.explain.LEURRES_PRESUMES", "valeur"]


def test_chaque_parametre_liste_existe() -> None:
    table = annexes.parametres()
    assert len(table) == len(annexes.PARAMETRES)


def test_index_des_modules_couvre_le_package() -> None:
    index = annexes.index_des_modules(saas_churn)
    attendus = {"saas_churn.config", "saas_churn.data.decoupage", "saas_churn.annexes"}
    assert attendus <= set(index.index)
    assert (index["role"] != "").all()


def test_index_des_fonctions_ne_liste_que_les_objets_publics_definis_dans_le_module() -> None:
    index = annexes.index_des_fonctions(saas_churn)
    assert ("data.decoupage", "decouper") in index.index
    noms = index.index.get_level_values("nom")
    assert not any(nom.startswith("_") for nom in noms)
    # `Path` est importé par de nombreux modules : il n'est défini dans aucun
    assert "Path" not in set(noms)


def test_toutes_les_fonctions_publiques_sont_documentees() -> None:
    index = annexes.index_des_fonctions(saas_churn)
    assert (index["role"] != "").all(), index[index["role"] == ""].index.tolist()


def test_commandes(pyproject: Path) -> None:
    table = annexes.commandes(pyproject)
    assert table.loc["churn-prepare", "appelle"] == "saas_churn.data.preparation:main"
    assert table.loc["churn-prepare", "role"]
