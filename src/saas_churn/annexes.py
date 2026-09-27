"""Annexes du notebook (15) : versions, dépendances, paramètres, index des modules.

Rien n'y est recopié : chaque tableau est produit à partir de l'environnement en cours d'exécution,
de `pyproject.toml`, des constantes du package et des docstrings de ses modules. Une annexe écrite
à la main vieillirait sans que personne s'en aperçoive ; celle-ci se régénère à chaque exécution.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import platform
import re
import tomllib
from importlib import metadata
from pathlib import Path
from types import ModuleType

import pandas as pd

ABSENT = "absent"

# Paramètres du projet : module (relatif à `saas_churn`), nom, rôle, sous-partie qui l'établit.
# La liste est choisie ; les valeurs, elles, sont lues dans le code au moment de l'exécution.
PARAMETRES: tuple[tuple[str, str, str, str], ...] = (
    ("config", "GRAINE", "Graine de tous les tirages aléatoires", "6.1"),
    ("config", "PART_TEST", "Part des comptes réservée au jeu de test", "6.1"),
    ("config", "TARGET_CLASSIFICATION", "Cible principale (classification)", "8.1"),
    ("config", "TARGET_REGRESSION", "Cible secondaire (régression)", "8.1"),
    ("data.cleaning", "TOLERANCE_TAUX", "Écart toléré au taux d'adoption recalculé", "5.5"),
    ("analysis.eda", "NIVEAU_CONFIANCE", "Niveau des intervalles de Wilson", "6.3"),
    ("ml.explain", "LEURRES_PRESUMES", "Leurres présumés, exclus du modèle final", "7.5, 9.6"),
    ("ml.pipelines", "COLONNES_ECHELLE_LOG", "Colonnes compressées par un logarithme", "7.4"),
    ("ml.evaluation", "N_PLIS", "Nombre de plis de la validation croisée", "8.2"),
    ("ml.tuning", "N_ESSAIS", "Budget de réglage par famille", "8.5.3"),
    ("ml.evaluation", "CAPACITES_COMPAREES", "Capacités du rappel à capacité fixée", "8.5.4"),
    ("config", "PART_CAPACITE", "Part du portefeuille contactée chaque mois", "8.6"),
    (
        "config",
        "RATIO_COUT",
        "Coût d'un faux négatif en faux positifs (None : non fourni)",
        "8.6.3",
    ),
    ("ml.tuning", "MAX_ITER_APPROFONDI", "Itérations du solveur au réglage approfondi", "9.2"),
    ("ml.training", "CONFIGURATION_FINALE", "Modèle de résiliation servi", "9.2, 9.6"),
    ("ml.training", "CONFIGURATION_FINALE_CLV", "Modèle de valeur vie client servi", "8.7"),
    ("serving.model", "N_QUANTILES", "Quantiles de référence conservés pour le centile", "10.2"),
    ("serving.scoring", "N_RAISONS", "Raisons affichées par compte", "10.3"),
    ("config", "SERVE_HOST", "Adresse d'écoute de l'API", "10.5"),
    ("config", "SERVE_PORT", "Port de l'API", "10.5"),
    (
        "serving.planificateur",
        "INTERVALLE_DEFAUT_S",
        "Intervalle du planificateur, en secondes",
        "11.3",
    ),
    ("serving.cycle", "QUANTILES", "Quantiles des probabilités publiés par le cycle", "11.4"),
    ("serving.cycle", "CENTILE_SEUIL", "Centile de référence suivi par le cycle", "11.4"),
    ("ml.impacts", "N_TIRAGES", "Tirages du bootstrap", "12.2"),
    ("ml.impacts", "SEUIL_ETABLI", "Seuil de la p-valeur ajustée pour un écart établi", "12.5"),
)


def environnement() -> dict[str, str]:
    """Version de Python, système et architecture de la machine qui exécute le notebook."""
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "systeme": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
    }


def version_installee(paquet: str) -> str:
    """Version installée d'un paquet, ou `ABSENT` s'il ne l'est pas."""
    try:
        return metadata.version(paquet)
    except metadata.PackageNotFoundError:
        return ABSENT


def _nom_et_contrainte(exigence: str) -> tuple[str, str]:
    """`"uvicorn[standard]>=0.30"` → `("uvicorn", ">=0.30")` : nom sans extras, contrainte."""
    nom = re.match(r"[A-Za-z0-9_.-]+", exigence)
    if nom is None:
        raise ValueError(f"dépendance illisible : {exigence!r}")
    reste = re.sub(r"^\[[^\]]*\]", "", exigence[nom.end():]).strip()
    return nom.group(0), reste


def dependances(pyproject: Path) -> pd.DataFrame:
    """Les dépendances déclarées dans `pyproject.toml`, avec la version installée de chacune.

    Deux groupes : `execution` (le package lui-même) et `developpement` (notebook, tests, qualité).
    La version installée vient de l'environnement en cours, figé par `uv.lock`.
    """
    projet = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    groupes = {"execution": projet["project"].get("dependencies", [])}
    groupes |= {
        "developpement" if nom == "dev" else nom: exigences
        for nom, exigences in projet.get("dependency-groups", {}).items()
    }
    lignes = []
    for groupe, exigences in groupes.items():
        for exigence in exigences:
            nom, contrainte = _nom_et_contrainte(exigence)
            lignes.append(
                {
                    "groupe": groupe,
                    "paquet": nom,
                    "contrainte": contrainte,
                    "version_installee": version_installee(nom),
                }
            )
    return pd.DataFrame(lignes)


def paquets_verrouilles(uv_lock: Path) -> int:
    """Nombre de paquets dont `uv.lock` fixe la version, dépendances indirectes comprises."""
    return len(tomllib.loads(uv_lock.read_text(encoding="utf-8")).get("package", []))


def comparer_a_la_fiche(versions_fiche: dict[str, str]) -> pd.DataFrame:
    """Versions enregistrées à l'ajustement des modèles (fiche, 10.2), face à celles en cours."""
    en_cours = {"python": platform.python_version()}
    lignes = []
    for nom, a_l_ajustement in versions_fiche.items():
        installee = en_cours.get(nom) or version_installee(nom)
        lignes.append(
            {
                "bibliotheque": nom,
                "a_l_ajustement": a_l_ajustement,
                "en_cours": installee,
                "identique": installee == a_l_ajustement,
            }
        )
    return pd.DataFrame(lignes).set_index("bibliotheque")


def _valeur_lisible(valeur: object) -> str:
    """Une valeur de paramètre en texte court : tuples et listes en liste, le reste tel quel."""
    if isinstance(valeur, tuple | list):
        return ", ".join(str(v) for v in valeur)
    if isinstance(valeur, dict):
        return "; ".join(f"{cle} = {_valeur_lisible(v)}" for cle, v in valeur.items())
    return str(valeur)


def parametres(liste: tuple[tuple[str, str, str, str], ...] = PARAMETRES) -> pd.DataFrame:
    """Les paramètres du projet, leur valeur **lue dans le code** au moment de l'exécution."""
    lignes = []
    for module, nom, role, sous_partie in liste:
        valeur = getattr(importlib.import_module(f"saas_churn.{module}"), nom)
        lignes.append(
            {
                "parametre": f"{module}.{nom}",
                "valeur": _valeur_lisible(valeur),
                "role": role,
                "sous_partie": sous_partie,
            }
        )
    return pd.DataFrame(lignes).set_index("parametre")


def _premiere_ligne(objet: object) -> str:
    """Première ligne de la docstring, ou une chaîne vide."""
    doc = inspect.getdoc(objet)
    return doc.splitlines()[0].strip() if doc else ""


def _modules(paquet: ModuleType) -> list[ModuleType]:
    """Le paquet et tous ses sous-modules, par ordre alphabétique."""
    noms = [paquet.__name__] + [
        info.name for info in pkgutil.walk_packages(paquet.__path__, prefix=f"{paquet.__name__}.")
    ]
    return [importlib.import_module(nom) for nom in sorted(noms)]


def index_des_modules(paquet: ModuleType) -> pd.DataFrame:
    """Un module par ligne, avec la première ligne de sa docstring : le rôle, sans le code."""
    return pd.DataFrame(
        [{"module": m.__name__, "role": _premiere_ligne(m)} for m in _modules(paquet)]
    ).set_index("module")


def index_des_fonctions(paquet: ModuleType) -> pd.DataFrame:
    """Les fonctions et classes publiques définies dans chaque module, avec leur rôle.

    Seuls les objets **définis** dans le module comptent (un import n'y figure pas), et seuls les
    noms publics (sans tiret bas initial) : c'est l'interface du package, non son détail.
    """
    lignes = []
    for module in _modules(paquet):
        for nom, objet in vars(module).items():
            if nom.startswith("_") or not (inspect.isfunction(objet) or inspect.isclass(objet)):
                continue
            if getattr(objet, "__module__", None) != module.__name__:
                continue
            lignes.append(
                {
                    "module": module.__name__.removeprefix(f"{paquet.__name__}."),
                    "nom": nom,
                    "nature": "classe" if inspect.isclass(objet) else "fonction",
                    "role": _premiere_ligne(objet),
                }
            )
    return pd.DataFrame(lignes).set_index(["module", "nom"])


def commandes(pyproject: Path) -> pd.DataFrame:
    """Les commandes déclarées dans `pyproject.toml` et la fonction que chacune appelle."""
    projet = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    lignes = []
    for commande, cible in projet["project"].get("scripts", {}).items():
        module = cible.split(":")[0]
        lignes.append(
            {
                "commande": commande,
                "appelle": cible,
                "role": _premiere_ligne(importlib.import_module(module)),
            }
        )
    return pd.DataFrame(lignes).set_index("commande")
