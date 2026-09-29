"""Génère (ou régénère) le sommaire du notebook de certification.

Le sommaire est de niveau 2 : les sections (`## n. Titre`) et leurs
sous-sections (`### n.m Titre`). Les sous-sous-sections (`#### n.m.p`) sont
volontairement exclues — à cette profondeur la table reproduirait le document —,
sauf dans les sous-sections listées dans `DETAILLEES` (le lexique : ses tableaux
sont des points d'entrée pour le lecteur).

Le script pose une ancre HTML explicite (`<a id="sec-4-6"></a>`) devant chaque
titre plutôt que de s'appuyer sur les ancres auto-générées : celles-ci sont
calculées différemment selon le moteur de rendu (JupyterLab, nbconvert,
GitHub) et les titres contiennent des accents, des apostrophes et des crochets
`[C1]` qui cassent les identifiants automatiques.

Le script est idempotent : il retire le sommaire et les ancres existants avant
de les réécrire. Le relancer après tout changement de structure.

Usage, depuis la racine du dépôt :

    uv run python tools/generer_sommaire.py
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # accents lisibles sur console Windows

NOTEBOOK = Path(__file__).resolve().parent.parent / "notebooks" / "churn_saas_certification.ipynb"
ID_SOMMAIRE = "toc-sommaire"
ANCRE = re.compile(r'^<a id="sec-[^"]*"></a>\n\n', re.M)
DETAILLEES = {"sec-15-lexique"}  # sous-sections dont les titres #### entrent au sommaire


def slug(texte):
    """Identifiant ASCII pour un titre sans numéro (ex. « Lexique »)."""
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", texte.lower())).strip("-")


def nettoyer(nb):
    """Retire le sommaire et les ancres d'une génération précédente."""
    nb["cells"] = [c for c in nb["cells"] if c.get("id") != ID_SOMMAIRE]
    for cellule in nb["cells"]:
        if cellule["cell_type"] == "markdown":
            source = ANCRE.sub("", "".join(cellule["source"]))
            cellule["source"] = source.splitlines(keepends=True)


def poser_ancres(nb):
    """Insère une ancre devant chaque titre et retourne les entrées du sommaire."""
    entrees = []
    section = None
    parent = None
    for cellule in nb["cells"]:
        if cellule["cell_type"] != "markdown":
            continue
        sortie = []
        for ligne in "".join(cellule["source"]).split("\n"):
            titre_section = re.match(r"^## (\d+)\. (.+)$", ligne)
            sous_section = re.match(r"^### (?:(\d+)\.(\d+) )?(.+)$", ligne)
            detail = re.match(r"^#### (.+)$", ligne)
            if titre_section:
                section = titre_section.group(1)
                ancre = f"sec-{section}"
                entrees.append((1, ancre, f"{section}. {titre_section.group(2)}"))
                parent = None
            elif sous_section and section:
                if sous_section.group(1):
                    ancre = f"sec-{sous_section.group(1)}-{sous_section.group(2)}"
                    libelle = (
                        f"{sous_section.group(1)}.{sous_section.group(2)} {sous_section.group(3)}"
                    )
                else:
                    ancre = f"sec-{section}-{slug(sous_section.group(3))}"
                    libelle = sous_section.group(3)
                entrees.append((2, ancre, libelle))
                parent = ancre
            elif detail and parent in DETAILLEES:
                ancre = f"{parent}-{slug(detail.group(1))}"
                entrees.append((3, ancre, detail.group(1)))
            else:
                sortie.append(ligne)
                continue
            sortie += [f'<a id="{ancre}"></a>', "", ligne]
        cellule["source"] = "\n".join(sortie).splitlines(keepends=True)
    return entrees


def construire(entrees):
    """Construit la cellule markdown du sommaire."""
    lignes = ["### Sommaire", ""]
    for niveau, ancre, libelle in entrees:
        # les crochets de « [C1] » casseraient la syntaxe du lien markdown
        libelle = libelle.replace("`", "").replace("[", "\\[").replace("]", "\\]")
        indent = "    " * (niveau - 1)
        lignes.append(f"{indent}- [{libelle}](#{ancre})")
    return {
        "cell_type": "markdown",
        "id": ID_SOMMAIRE,
        "metadata": {},
        "source": "\n".join(lignes).splitlines(keepends=True),
    }


def verifier(nb):
    """Contrôle que chaque lien du sommaire pointe vers une ancre existante."""
    tout = "".join("".join(c["source"]) for c in nb["cells"])
    ancres = set(re.findall(r'<a id="(sec-[^"]+)"></a>', tout))
    liens = set(re.findall(r"\]\(#(sec-[^)]+)\)", tout))
    orphelins = liens - ancres
    if orphelins:
        raise SystemExit(f"liens sans ancre : {sorted(orphelins)}")
    return len(ancres), len(liens)


def main():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    nettoyer(nb)
    entrees = poser_ancres(nb)
    nb["cells"].insert(1, construire(entrees))

    ancres, liens = verifier(nb)
    NOTEBOOK.write_text(
        json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    niveau1 = sum(1 for e in entrees if e[0] == 1)
    print(f"{NOTEBOOK.name} : {len(nb['cells'])} cellules")
    niveau3 = sum(1 for e in entrees if e[0] == 3)
    print(
        f"sommaire : {niveau1} sections, {len(entrees) - niveau1 - niveau3} sous-sections, "
        f"{niveau3} entrées de détail"
    )
    print(f"ancres : {ancres} posées, {liens} liens, aucun orphelin")


if __name__ == "__main__":
    main()
