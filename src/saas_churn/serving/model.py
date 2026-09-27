"""Sérialisation et chargement des modèles entraînés — C6 (10.2).

Deux artefacts (résiliation, valeur vie client) et une fiche. Un artefact est un fichier joblib
qui contient un dictionnaire de types simples : le pipeline **ajusté** (prétraitement et modèle
sérialisés ensemble, comme le promet 7.4), la liste ordonnée des colonnes vues à l'ajustement,
et, pour la résiliation, ce qu'il faut pour scorer un lot et expliquer un compte sans aucun compte
d'entraînement : la moyenne de la matrice transformée et les 101 quantiles des probabilités hors
pli (le centile d'un compte se lit dedans).

**Charger un fichier joblib exécute du code.** L'empreinte SHA-256 enregistrée dans la fiche est
donc vérifiée **avant** tout chargement, sur les octets lus : un fichier qui n'est pas celui produit
par `churn-train --etape final` est refusé sans avoir été ouvert. La version de scikit-learn est
vérifiée de la même manière : la bibliothèque ne garantit pas le chargement d'un modèle entre deux
versions. `skops`, qui limite ce que le chargement peut exécuter, a été écarté : il demande de
déclarer les types de confiance, dont la fonction d'exclusion des leurres du pipeline.

**La fiche suit la convention du manifeste gold** (`data/manifeste.py`) : aucun horodatage, aucune
métrique (les mesures du test sont en 9.9 et dans le run `evaluation_test`). Elle ne change que si
le modèle, le code ou les données changent.
"""

from __future__ import annotations

import hashlib
import io
import json
import platform
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator

from saas_churn import config
from saas_churn.data import manifeste

CHEMINS = {"churn": config.MODELE_CHURN, "clv": config.MODELE_CLV}
N_QUANTILES = 101  # 0 %, 1 %, … 100 % : le centile se lit par interpolation entre eux
CLES_ARTEFACT = {
    "churn": ("modele", "colonnes", "moyenne_transformee", "quantiles_reference"),
    "clv": ("modele", "colonnes"),
}


class ArtefactInvalide(ValueError):
    """Le fichier n'est pas celui que la fiche décrit, ou ne peut pas être chargé ici."""


class ContratDeColonnes(ValueError):
    """Le lot n'a pas exactement les colonnes, dans l'ordre, vues à l'ajustement."""


def versions() -> dict[str, str]:
    """Versions des bibliothèques dont dépend le chargement du modèle."""
    return {
        "python": platform.python_version(),
        "scikit-learn": sklearn.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "joblib": joblib.__version__,
    }


def quantiles_de_reference(probabilites: Sequence[float] | np.ndarray) -> np.ndarray:
    """Les 101 quantiles (0 à 100 %) d'une distribution de probabilités."""
    return np.quantile(np.asarray(probabilites, dtype=float), np.linspace(0.0, 1.0, N_QUANTILES))


def centile(probabilites: Sequence[float] | np.ndarray, quantiles: np.ndarray) -> np.ndarray:
    """Position, de 0 à 100, d'une ou plusieurs probabilités dans la distribution de référence.

    Interpolation entre les quantiles ; hors de leur étendue, 0 ou 100. Croissante en la
    probabilité : un compte plus risqué n'a jamais un centile plus bas.
    """
    positions = np.linspace(0, 100, N_QUANTILES)
    return np.interp(np.asarray(probabilites, dtype=float), quantiles, positions)


def verifier_colonnes(recues: Sequence[str], attendues: Sequence[str]) -> None:
    """Refuse un lot dont les colonnes diffèrent par le nom ou par l'ordre de celles de
    l'ajustement : complément, côté modèle, de la garantie tenue côté données par
    `features.construire_lot_scoring`."""
    recues, attendues = list(recues), list(attendues)
    if recues == attendues:
        return
    manquantes = [c for c in attendues if c not in recues]
    en_trop = [c for c in recues if c not in attendues]
    if manquantes or en_trop:
        detail = f"manquantes : {manquantes} ; en trop : {en_trop}"
    else:
        detail = "mêmes colonnes, mais dans un autre ordre"
    raise ContratDeColonnes(f"colonnes différentes de celles de l'ajustement ({detail})")


def sauvegarder(nom: str, artefact: dict[str, Any], chemin: Path | None = None) -> str:
    """Écrit l'artefact `nom` et rend son SHA-256. Refuse un contenu qui n'est pas celui attendu."""
    if nom not in CLES_ARTEFACT:
        raise ValueError(f"artefact inconnu : {nom!r}")
    if set(artefact) != set(CLES_ARTEFACT[nom]):
        raise ValueError(
            f"contenu de l'artefact {nom!r} : attendu {sorted(CLES_ARTEFACT[nom])}, "
            f"reçu {sorted(artefact)}"
        )
    chemin = chemin if chemin is not None else CHEMINS[nom]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artefact, chemin)
    return manifeste.empreinte_fichier(chemin)


def ecrire_fiche(
    modeles: dict[str, dict[str, Any]], regle_de_decision: str, chemin: Path | None = None
) -> Path:
    """Fiche des modèles : versions, révision du code, règle de décision, un bloc par modèle."""
    chemin = chemin if chemin is not None else config.FICHE_MODELES
    fiche = {
        "versions": versions(),
        "code": manifeste.revision_du_code(),
        "regle_de_decision": regle_de_decision,
        "modeles": modeles,
    }
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(fiche, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return chemin


def lire_fiche(chemin: Path | None = None) -> dict[str, Any]:
    """La fiche des modèles (versions, empreintes, configuration), lue sur disque."""
    chemin = chemin if chemin is not None else config.FICHE_MODELES
    return json.loads(chemin.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@dataclass(frozen=True)
class ModeleServi:
    """Un modèle chargé, avec ce qui prouve d'où il vient."""

    nom: str
    modele: BaseEstimator
    colonnes: list[str]
    sha256: str
    moyenne_transformee: np.ndarray | None = None
    quantiles_reference: np.ndarray | None = None

    @property
    def version(self) -> str:
        """Douze premiers caractères du SHA-256 : de quoi reconnaître la version d'un coup d'œil."""
        return self.sha256[:12]

    def verifier(self, lot: pd.DataFrame) -> None:
        verifier_colonnes(list(lot.columns), self.colonnes)


def charger(
    nom: str, chemin: Path | None = None, chemin_fiche: Path | None = None
) -> ModeleServi:
    """Charge l'artefact `nom` après avoir vérifié la version de scikit-learn et l'empreinte.

    L'empreinte est calculée sur les octets lus, **avant** le chargement, puis ce sont ces mêmes
    octets qui sont chargés : entre la vérification et l'ouverture, le fichier ne peut pas
    changer.
    """
    if nom not in CHEMINS:
        raise ValueError(f"artefact inconnu : {nom!r}")
    chemin = chemin if chemin is not None else CHEMINS[nom]
    fiche = lire_fiche(chemin_fiche)
    attendue = fiche["versions"]["scikit-learn"]
    if attendue != sklearn.__version__:
        raise ArtefactInvalide(
            f"scikit-learn {sklearn.__version__} installé, {attendue} à l'ajustement : "
            "le chargement d'un modèle n'est pas garanti entre deux versions"
        )
    description = fiche["modeles"][nom]
    octets = chemin.read_bytes()
    empreinte = hashlib.sha256(octets).hexdigest()
    if empreinte != description["sha256"]:
        raise ArtefactInvalide(
            f"{chemin.name} : empreinte {empreinte[:12]}… au lieu de {description['sha256'][:12]}… "
            "(fiche) — ce n'est pas le fichier produit par la commande d'entraînement final"
        )
    # joblib exécute du code au chargement : ces octets viennent d'être comparés à l'empreinte de
    # la fiche versionnée (ci-dessus), et ce sont eux, non le fichier relu, qui sont chargés.
    contenu = joblib.load(io.BytesIO(octets))
    if set(contenu) != set(CLES_ARTEFACT[nom]):
        raise ArtefactInvalide(f"contenu inattendu pour {nom!r} : {sorted(contenu)}")
    return ModeleServi(
        nom=nom,
        modele=contenu["modele"],
        colonnes=list(contenu["colonnes"]),
        sha256=empreinte,
        moyenne_transformee=contenu.get("moyenne_transformee"),
        quantiles_reference=contenu.get("quantiles_reference"),
    )


@dataclass(frozen=True)
class Modeles:
    """Les deux modèles servis : la résiliation décide, la valeur vie client informe."""

    churn: ModeleServi
    clv: ModeleServi


def charger_tous(
    chemins: dict[str, Path] | None = None, chemin_fiche: Path | None = None
) -> Modeles:
    """Charge les deux modèles, résiliation et valeur vie client, chacun vérifié contre la fiche."""
    chemins = chemins or {}
    return Modeles(
        churn=charger("churn", chemins.get("churn"), chemin_fiche),
        clv=charger("clv", chemins.get("clv"), chemin_fiche),
    )
