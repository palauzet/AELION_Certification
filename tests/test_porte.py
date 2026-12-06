"""Tests saas_churn.ml.porte — porte champion / challenger de l'intégration continue (13.4)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from saas_churn import config
from saas_churn.ml import porte, training


@pytest.fixture(scope="module")
def gold() -> pd.DataFrame:
    """Un extrait réel de gold/churn ; la porte n'en garde que les comptes d'entraînement."""
    return pd.read_parquet(config.GOLD_CHURN).head(600)


def test_le_champion_relu_dans_la_fiche_est_la_configuration_du_depot() -> None:
    champion = porte.configuration_du_champion()
    assert porte._normaliser(champion) == porte._normaliser(training.CONFIGURATION_FINALE)


def test_candidat_egal_au_champion_rend_inchange(gold: pd.DataFrame) -> None:
    champion = porte.configuration_du_champion()
    resultat = porte.evaluer_candidat(champion, champion, gold, n_plis=3, n_repetitions=1)
    assert resultat["candidat_egal_champion"]
    assert resultat["verdict"] == "INCHANGÉ"
    assert "candidat" not in resultat["precision_moyenne"]


def test_un_challenger_est_juge_sur_les_memes_plis(gold: pd.DataFrame) -> None:
    resultat = porte.evaluer_candidat(
        porte.CHALLENGERS["boosting"],
        porte.configuration_du_champion(),
        gold,
        n_plis=3,
        n_repetitions=1,
    )
    assert set(resultat["precision_moyenne"]) == {"champion", "candidat", "regle_une_variable"}
    assert resultat["verdict"] in {"ADOPTABLE", "REFUSÉ"}
    ecart = resultat["ecart_candidat_moins_champion"]
    assert ecart["borne_basse"] <= ecart["ecart_moyen"] <= ecart["borne_haute"]


def test_un_gain_non_demontre_est_refuse() -> None:
    resultat = {
        "verdict": "REFUSÉ",
        "raisons": ["gain de précision moyenne non démontré : l'intervalle contient zéro"],
        "candidat": {"famille": "boosting"},
        "champion": {"famille": "lineaire"},
        "plis": "5 x 5",
        "n_comptes": 4000,
        "precision_moyenne": {"champion": 0.77, "candidat": 0.78},
        "ecart_contre_reference": {"ecart_moyen": 0.3, "borne_basse": 0.28, "borne_haute": 0.32},
        "candidat_egal_champion": False,
        "ecart_candidat_moins_champion": {
            "ecart_moyen": 0.001, "borne_basse": -0.01, "borne_haute": 0.012,
        },
        "ecarts_etablis_champion": [],
        "ecarts_etablis_candidat": [],
    }
    texte = porte.resume_markdown(resultat, "boosting")
    assert "**Verdict : REFUSÉ**" in texte
    assert "[-0,0100 ; +0,0120]" in texte


def test_main_bloquant_sort_en_erreur_si_refuse(gold, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pd, "read_parquet", lambda *_a, **_k: gold)
    monkeypatch.setattr(
        porte, "evaluer_candidat", lambda *_a, **_k: {
            "verdict": "REFUSÉ", "raisons": ["test"], "candidat": {"famille": "boosting"},
            "champion": {"famille": "lineaire"}, "plis": "3 x 1", "n_comptes": 1,
            "precision_moyenne": {}, "candidat_egal_champion": True,
            "ecart_contre_reference": {"ecart_moyen": 0, "borne_basse": 0, "borne_haute": 0},
        },
    )
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    destination = tmp_path / "porte.json"
    assert porte.main(["--candidat", "boosting", "--destination", str(destination)]) == 0
    assert porte.main(
        ["--candidat", "boosting", "--bloquant", "--destination", str(destination)]
    ) == 1
    assert json.loads(destination.read_text(encoding="utf-8"))["verdict"] == "REFUSÉ"


def test_main_lit_le_champion_dans_la_fiche_fournie(gold, tmp_path, monkeypatch) -> None:
    fiche = json.loads((config.PROJECT_ROOT / "models" / "fiche_modeles.json").read_text("utf-8"))
    fiche["modeles"]["churn"]["hyperparametres"] = {"C": 1.0}
    chemin = tmp_path / "fiche_base.json"
    chemin.write_text(json.dumps(fiche), encoding="utf-8")
    vus = {}

    def capter(candidat, champion, *_a, **_k):
        vus["champion"] = champion
        return {
            "verdict": "INCHANGÉ", "raisons": ["test"], "candidat": candidat,
            "champion": champion, "plis": "3 x 1", "n_comptes": 1, "precision_moyenne": {},
            "candidat_egal_champion": True,
            "ecart_contre_reference": {"ecart_moyen": 0, "borne_basse": 0, "borne_haute": 0},
        }

    monkeypatch.setattr(pd, "read_parquet", lambda *_a, **_k: gold)
    monkeypatch.setattr(porte, "evaluer_candidat", capter)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    porte.main(["--fiche-champion", str(chemin), "--destination", str(tmp_path / "p.json")])
    assert vus["champion"]["hyperparametres"] == {"C": 1.0}
