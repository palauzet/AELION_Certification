"""Tests saas_churn.serving — sérialisation, scoring d'un lot, API — sur les vraies données.

Les deux modèles finaux sont ajustés une fois pour tout le module, dans un dossier temporaire :
aucun test n'écrit dans `models/`, dont le contenu n'est produit que par
`churn-train --etape final`.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from saas_churn import config
from saas_churn.data import loaders, preparation
from saas_churn.data.decoupage import ENTRAINEMENT, charger_decoupage, extraire
from saas_churn.ml import training
from saas_churn.serving import app as application
from saas_churn.serving import model, scoring

DATE_EXTRACTION = "2025-02-15"


@pytest.fixture(scope="module")
def dossier(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dossier = tmp_path_factory.mktemp("modeles")
    training.entrainer_et_sauvegarder(
        suivi=False,
        destinations={"churn": dossier / "churn.joblib", "clv": dossier / "clv.joblib"},
        chemin_fiche=dossier / "fiche.json",
    )
    return dossier


@pytest.fixture(scope="module")
def chemins(dossier: Path) -> dict[str, Path]:
    return {"churn": dossier / "churn.joblib", "clv": dossier / "clv.joblib"}


@pytest.fixture(scope="module")
def modeles(dossier: Path, chemins: dict[str, Path]) -> model.Modeles:
    return model.charger_tous(chemins, dossier / "fiche.json")


@pytest.fixture(scope="module")
def lot() -> pd.DataFrame:
    """L'échantillon de 50 comptes, préparé comme un lot à scorer."""
    return preparation.construire("scoring", DATE_EXTRACTION, config.BRONZE_CLIENTS_SAMPLE)


# --- sérialisation --------------------------------------------------------------------------


def test_le_modele_charge_a_les_coefficients_d_un_ajustement_direct(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    """`churn-train --etape final` produit ce que produit `entrainer_final` avec la configuration
    finale : coefficients identiques (égalité exacte) et mêmes probabilités."""
    gold = pd.read_parquet(config.GOLD_CHURN)
    entrainement = extraire(gold, charger_decoupage(), ENTRAINEMENT)
    direct, _ = training.entrainer_final(entrainement, training.fabrique_finale(), suivi=False)
    coef_charge = modeles.churn.modele.named_steps["modele"].coef_
    assert np.array_equal(coef_charge, direct.named_steps["modele"].coef_)
    assert np.array_equal(
        modeles.churn.modele.predict_proba(lot), direct.predict_proba(lot)
    )


def _cles(objet: object) -> set[str]:
    """Toutes les clés d'un document JSON, à tous les niveaux."""
    if isinstance(objet, dict):
        return set(objet) | {c for v in objet.values() for c in _cles(v)}
    if isinstance(objet, list):
        return {c for v in objet for c in _cles(v)}
    return set()


def test_la_fiche_decrit_les_artefacts_sans_horodatage_ni_metrique(
    dossier: Path, chemins: dict[str, Path]
) -> None:
    fiche = model.lire_fiche(dossier / "fiche.json")
    assert set(fiche) == {"versions", "code", "regle_de_decision", "modeles"}
    assert set(fiche["modeles"]) == {"churn", "clv"}
    for nom, chemin in chemins.items():
        assert fiche["modeles"][nom]["sha256"] == model.manifeste.empreinte_fichier(chemin)
        assert fiche["modeles"][nom]["fichier"] == chemin.name
    cles = _cles(fiche)
    for interdit in ("horodatage", "date", "timestamp", "run_id", "auc_roc", "precision_moyenne"):
        assert interdit not in cles
    assert fiche["modeles"]["churn"]["variables_exclues"] == list(
        training.CONFIGURATION_FINALE["exclure"]
    )
    assert fiche["modeles"]["churn"]["comptes"] == 4000


def test_un_fichier_altere_est_refuse_avant_d_etre_charge(
    dossier: Path, chemins: dict[str, Path], tmp_path: Path
) -> None:
    altere = tmp_path / "churn.joblib"
    octets = bytearray(chemins["churn"].read_bytes())
    octets[len(octets) // 2] ^= 0xFF
    altere.write_bytes(bytes(octets))
    with pytest.raises(model.ArtefactInvalide, match="empreinte"):
        model.charger("churn", altere, dossier / "fiche.json")


def test_une_autre_version_de_scikit_learn_est_refusee(
    dossier: Path, chemins: dict[str, Path], tmp_path: Path
) -> None:
    fiche = model.lire_fiche(dossier / "fiche.json")
    fiche["versions"]["scikit-learn"] = "0.0.0"
    autre = tmp_path / "fiche.json"
    autre.write_text(json.dumps(fiche), encoding="utf-8")
    with pytest.raises(model.ArtefactInvalide, match="scikit-learn"):
        model.charger("churn", chemins["churn"], autre)


def test_sauvegarder_refuse_un_contenu_inattendu(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="contenu de l'artefact"):
        model.sauvegarder("churn", {"modele": None}, tmp_path / "x.joblib")


def test_le_contrat_de_colonnes_refuse_ordre_ou_colonne_manquante(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    modeles.churn.verifier(lot)  # conforme : ne lève rien
    with pytest.raises(model.ContratDeColonnes, match="autre ordre"):
        modeles.churn.verifier(lot[list(reversed(lot.columns))])
    with pytest.raises(model.ContratDeColonnes, match="manquantes"):
        modeles.churn.verifier(lot.drop(columns=["csat"]))
    with pytest.raises(model.ContratDeColonnes, match="en trop"):
        modeles.churn.verifier(lot.assign(colonne_inattendue=1))


def test_le_centile_est_croissant_et_borne_par_la_reference() -> None:
    reference = np.linspace(0.0, 1.0, 1001)
    quantiles = model.quantiles_de_reference(reference)
    assert len(quantiles) == model.N_QUANTILES
    valeurs = model.centile([-1.0, 0.25, 0.5, 2.0], quantiles)
    assert valeurs == pytest.approx([0.0, 25.0, 50.0, 100.0])
    grille = model.centile(np.linspace(0, 1, 200), quantiles)
    assert (np.diff(grille) >= 0).all()


# --- scoring d'un lot -----------------------------------------------------------------------


def test_nombre_a_contacter_arrondit_la_demie_au_dessus() -> None:
    assert scoring.nombre_a_contacter(50, 0.2) == 10
    assert scoring.nombre_a_contacter(10, 0.25) == 3  # 2,5 → 3 (round() donnerait 2)
    assert scoring.nombre_a_contacter(5, 0.5) == 3
    for hors_borne in (0.0, -0.1, 1.2):
        with pytest.raises(ValueError, match="hors de"):
            scoring.nombre_a_contacter(50, hors_borne)


def test_la_liste_des_csm_est_classee_et_signale_la_capacite(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    liste = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION, part=0.2)
    assert len(liste) == 50
    assert liste["rang"].tolist() == list(range(1, 51))
    assert liste["a_contacter"].sum() == 10
    assert liste["a_contacter"].tolist() == [True] * 10 + [False] * 40
    assert (liste["probabilite"].diff().dropna() <= 0).all()
    assert (liste["centile_reference"].diff().dropna() <= 0).all()
    assert set(liste["date_extraction"]) == {DATE_EXTRACTION}
    assert set(liste["version_modele"]) == {modeles.churn.version}
    assert liste["valeur_vie_client_estimee"].gt(0).all()


def test_changer_la_part_change_la_liste_pas_le_classement(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    """La capacité est un paramètre du lot : le classement, lui, ne dépend pas d'elle."""
    vingt = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION, part=0.2)
    trente = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION, part=0.3)
    assert vingt["client_id"].tolist() == trente["client_id"].tolist()
    assert vingt["a_contacter"].sum() == 10 and trente["a_contacter"].sum() == 15


def test_les_raisons_sont_positives_au_plus_trois_et_lisibles(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    liste = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION)
    raisons = liste[["raison_1", "raison_2", "raison_3"]]
    for _, ligne in raisons.iterrows():
        presentes = [r for r in ligne if isinstance(r, str)]
        assert len(presentes) <= 3
        # les raisons s'enchaînent sans trou : pas de « raison_2 » sans « raison_1 »
        assert [isinstance(r, str) for r in ligne] == sorted(
            [isinstance(r, str) for r in ligne], reverse=True
        )
        for raison in presentes:
            assert " = " in raison and "(+" in raison  # contribution strictement positive
    # le compte le plus risqué a, lui, au moins une raison
    assert isinstance(liste.loc[0, "raison_1"], str)


def test_les_ex_aequo_a_la_coupure_se_departagent_par_client_id(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    doublon = pd.concat([lot.iloc[[0]], lot.iloc[[0]]])
    doublon.index = pd.Index(["CLI-B", "CLI-A"], name=lot.index.name)
    liste = scoring.scorer_lot(modeles, doublon, DATE_EXTRACTION, part=0.5)
    assert liste["probabilite"].nunique() == 1
    assert liste["client_id"].tolist() == ["CLI-A", "CLI-B"]
    assert liste["a_contacter"].tolist() == [True, False]


def test_un_lot_aux_colonnes_differentes_est_refuse(
    modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    with pytest.raises(model.ContratDeColonnes):
        scoring.scorer_lot(modeles, lot.drop(columns=["csat"]), DATE_EXTRACTION)


def test_un_lot_est_refuse_en_entier_sur_une_modalite_hors_referentiel(tmp_path: Path) -> None:
    """Une ligne fautive arrête tout le lot : écarter seulement cette ligne changerait qui tombe
    dans les X % contactés, sans que personne le voie."""
    lignes = config.BRONZE_CLIENTS_SAMPLE.read_text(encoding="utf-8-sig").splitlines()
    lignes[3] = lignes[3].replace("France", "Atlantide", 1)
    assert lignes[3] != config.BRONZE_CLIENTS_SAMPLE.read_text(encoding="utf-8-sig").splitlines()[3]
    fichier = tmp_path / "lot_defectueux.csv"
    fichier.write_text("\n".join(lignes) + "\n", encoding="utf-8-sig")
    with pytest.raises(ValueError, match="pays"):
        preparation.construire("scoring", DATE_EXTRACTION, fichier)


def test_la_commande_ecrit_la_liste_que_calcule_scorer_lot(
    modeles: model.Modeles,
    lot: pd.DataFrame,
    chemins: dict[str, Path],
    dossier: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for nom, chemin in chemins.items():
        monkeypatch.setitem(model.CHEMINS, nom, chemin)
    monkeypatch.setattr(config, "FICHE_MODELES", dossier / "fiche.json")
    parquet = tmp_path / "lot.parquet"
    lot.to_parquet(parquet)
    destination = tmp_path / "liste.csv"
    code = scoring.main(
        [
            "--lot", str(parquet),
            "--date-extraction", DATE_EXTRACTION,
            "--destination", str(destination),
            "--sans-suivi",
        ]
    )
    assert code == 0
    ecrite = pd.read_csv(destination)
    attendue = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION)
    assert ecrite["client_id"].tolist() == attendue["client_id"].tolist()
    assert ecrite["a_contacter"].tolist() == attendue["a_contacter"].tolist()
    assert ecrite["probabilite"].tolist() == pytest.approx(attendue["probabilite"].tolist())


# --- chargement depuis des enregistrements -------------------------------------------------


def _enregistrements_de_l_echantillon() -> list[dict[str, str]]:
    with config.BRONZE_CLIENTS_SAMPLE.open(encoding="utf-8-sig", newline="") as fichier:
        return list(csv.DictReader(fichier))


def test_depuis_enregistrements_a_la_forme_d_un_fichier_lu() -> None:
    attendu = loaders.charger_clients(config.BRONZE_CLIENTS_SAMPLE)
    obtenu = loaders.depuis_enregistrements(_enregistrements_de_l_echantillon())  # type: ignore[arg-type]
    pd.testing.assert_frame_equal(obtenu, attendu)


def test_depuis_enregistrements_remplace_une_valeur_absente_par_la_chaine_vide() -> None:
    table = loaders.depuis_enregistrements([{"a": "1", "b": None}])  # type: ignore[list-item]
    assert table.loc[0, "b"] == ""
    assert table.loc[0, loaders.COLONNE_LIGNE_SOURCE] == 2


# --- API ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client(modeles: model.Modeles) -> TestClient:
    service = application.Service(modeles, loaders.charger_plans())
    return TestClient(application.creer_app(service))


def _corps(**modifications: str | None) -> dict[str, object]:
    ligne = _enregistrements_de_l_echantillon()[0]
    for colonne in ("churn", "sante_compte_fin_periode", "valeur_vie_client_eur"):
        ligne.pop(colonne)
    ligne.update(modifications)
    return {"date_extraction": DATE_EXTRACTION, "compte": ligne}


def test_sante_rend_la_version_du_modele_servi(client: TestClient, dossier: Path) -> None:
    reponse = client.get("/sante")
    assert reponse.status_code == 200
    corps = reponse.json()
    fiche = model.lire_fiche(dossier / "fiche.json")
    assert corps["sha256_modele"] == fiche["modeles"]["churn"]["sha256"]
    assert corps["version_modele"] == fiche["modeles"]["churn"]["sha256"][:12]
    assert corps["colonnes_attendues"] == len(fiche["modeles"]["churn"]["colonnes"])


def test_score_d_un_compte_egale_celui_du_lot(
    client: TestClient, modeles: model.Modeles, lot: pd.DataFrame
) -> None:
    """Un compte de l'échantillon, envoyé au format brut du CSV, reçoit la probabilité qu'il a
    dans le lot : les deux chemins passent par la même chaîne."""
    reponse = client.post("/score", json=_corps())
    assert reponse.status_code == 200
    corps = reponse.json()
    attendu = scoring.scorer_lot(modeles, lot, DATE_EXTRACTION).set_index("client_id")
    compte = corps["client_id"]
    assert corps["probabilite"] == pytest.approx(attendu.loc[compte, "probabilite"])
    assert corps["centile_reference"] == pytest.approx(attendu.loc[compte, "centile_reference"])
    assert corps["valeur_vie_client_estimee"] == pytest.approx(
        attendu.loc[compte, "valeur_vie_client_estimee"]
    )
    assert "a_contacter" not in corps and "rang" not in corps  # une notion de lot
    assert 0 <= len(corps["raisons"]) <= 3


def test_une_modalite_inconnue_rend_422_avec_le_message_du_garde_fou(
    client: TestClient,
) -> None:
    reponse = client.post("/score", json=_corps(pays="Atlantide"))
    assert reponse.status_code == 422
    assert "pays" in str(reponse.json()["detail"])


def test_une_date_illisible_rend_422(client: TestClient) -> None:
    reponse = client.post("/score", json=_corps(date_souscription="pas une date"))
    assert reponse.status_code == 422


def test_une_colonne_de_fin_de_periode_est_interdite(client: TestClient) -> None:
    corps = _corps()
    corps["compte"]["churn"] = "1"  # type: ignore[index]
    assert client.post("/score", json=corps).status_code == 422


def test_un_compte_presque_vide_est_note_les_numeriques_absents_sont_combles(
    client: TestClient,
) -> None:
    """Limite documentée de l'esquisse (10.5) : la chaîne comble les valeurs numériques absentes,
    comme à l'entraînement (7.2), sans exiger de complétude minimale. Seules les colonnes que la
    chaîne exige (ici les catégorielles et la date) sont refusées quand elles manquent."""
    minimal = {
        "client_id": "CLI-X",
        "date_souscription": "02/12/2023",
        "secteur": "Industrie",
        "pays": "Suisse",
        "taille_entreprise": "TPE",
        "plan": "PRO",
        "anciennete_mois": "14",
    }
    corps = {"date_extraction": DATE_EXTRACTION, "compte": minimal}
    assert client.post("/score", json=corps).status_code == 200
    sans_plan = {**minimal, "plan": None}
    reponse = client.post("/score", json={**corps, "compte": sans_plan})
    assert reponse.status_code == 422 and "plan" in reponse.json()["detail"]


def test_la_documentation_openapi_liste_les_champs_du_compte(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()["components"]["schemas"]["Compte"]
    assert "client_id" in schema["properties"]
    assert "churn" not in schema["properties"]
    assert schema["additionalProperties"] is False
