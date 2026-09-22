"""Manifeste de construction : de quoi prouver qu'une table gold est bien celle qu'on croit — C9.

La couche gold n'est pas versionnée, et n'a pas à l'être : elle est une fonction déterministe de
la couche bronze, du code et de la date d'extraction, tous trois versionnés. Reste à pouvoir le
**prouver** pour une exécution donnée. C'est l'objet de ce fichier, lui versionné et long de
quelques centaines d'octets, là où les tables pèsent plusieurs centaines de kilooctets.

Deux partis pris.

**Aucun horodatage.** Le contenu du manifeste ne change donc que si les données changent :
« manifeste inchangé » signifie « tables inchangées », ce qu'une date de construction rendrait
illisible en produisant un écart à chaque exécution. La date de chaque construction reste
disponible dans l'historique git.

**L'empreinte porte sur le contenu des tables**, pas sur les octets du fichier parquet : ceux-ci
peuvent varier d'une version de pyarrow à l'autre à contenu strictement égal. En contrepartie,
l'empreinte dépend de la fonction de hachage de pandas, dont la version est figée par `uv.lock`.

La révision de code enregistrée est celle qui a produit les tables, donc antérieure au commit
qui contiendra le manifeste lui-même.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pandas as pd

from saas_churn import config


def empreinte_fichier(chemin: Path) -> str:
    """Empreinte SHA-256 d'un fichier source."""
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def empreinte_table(table: pd.DataFrame) -> str:
    """Empreinte du contenu d'une table, index compris, indépendante du format de stockage."""
    lignes = pd.util.hash_pandas_object(table, index=True).to_numpy()
    return hashlib.sha256(lignes.tobytes()).hexdigest()


def revision_du_code() -> dict[str, object]:
    """Révision git du dépôt, et si des modifications non commitées l'accompagnent.

    Hors dépôt git, ou sans git installé, les deux champs restent vides : le manifeste perd en
    précision mais reste exploitable.
    """
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=config.PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        etat = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=config.PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return {"revision": None, "modifications_locales": None}
    return {"revision": revision, "modifications_locales": bool(etat)}


def decrire(
    table: pd.DataFrame, date_extraction: str, sources: dict[str, Path]
) -> dict[str, object]:
    """Description d'une table produite : entrées, code, dimensions, colonnes, empreinte."""
    return {
        "date_extraction": date_extraction,
        "sources": {nom: empreinte_fichier(chemin) for nom, chemin in sorted(sources.items())},
        "code": revision_du_code(),
        "lignes": int(table.shape[0]),
        "colonnes": list(table.columns),
        "empreinte": empreinte_table(table),
    }


def enregistrer(
    sortie: str, description: dict[str, object], chemin: Path | None = None
) -> Path:
    """Inscrit la description sous le nom de la sortie, en conservant celles des autres sorties.

    Le manifeste décrit l'état courant de `data/gold/`, une entrée par table ; chaque exécution
    remplace la sienne et laisse les autres intactes.
    """
    chemin = chemin if chemin is not None else config.MANIFESTE
    manifeste: dict[str, object] = {}
    if chemin.exists():
        manifeste = json.loads(chemin.read_text(encoding="utf-8"))
    manifeste[sortie] = description
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(manifeste, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return chemin
