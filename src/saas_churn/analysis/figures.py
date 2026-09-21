"""Conventions graphiques et enregistrement des figures (notebook et support de soutenance).

Palette de référence du skill dataviz, fond clair. Deux séries au plus en couleur d'identité ; une
série unique garde une seule teinte ; les liens positifs / négatifs utilisent une échelle divergente
bleu ↔ rouge à milieu gris neutre. Le module n'importe pas `pyplot`, pour rester utilisable hors
notebook.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

from saas_churn import config

NON_CHURN = "#2a78d6"
CHURN = "#eb6834"
SERIE_UNIQUE = "#2a78d6"
ENCRE = "#0b0b0b"
ENCRE_SECONDAIRE = "#52514e"
ENCRE_ATTENUEE = "#898781"
GRILLE = "#e1e0d9"
AXE = "#c3c2b7"
FOND = "#fcfcfb"
DIVERGENTE = LinearSegmentedColormap.from_list("bleu_gris_rouge", ["#2a78d6", "#f0efec", "#e34948"])


def appliquer_style() -> None:
    """Style commun : fond clair, grille discrète, traits fins, texte en encres neutres."""
    mpl.rcParams.update(
        {
            "figure.facecolor": FOND,
            "axes.facecolor": FOND,
            "savefig.facecolor": FOND,
            "axes.edgecolor": AXE,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlecolor": ENCRE,
            "axes.titlesize": 11,
            "axes.titlelocation": "left",
            "axes.labelcolor": ENCRE_SECONDAIRE,
            "axes.labelsize": 9,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": GRILLE,
            "grid.linewidth": 0.6,
            "grid.linestyle": "-",
            "xtick.color": AXE,
            "ytick.color": AXE,
            "xtick.labelcolor": ENCRE_SECONDAIRE,
            "ytick.labelcolor": ENCRE_SECONDAIRE,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.frameon": False,
            "legend.fontsize": 8,
            "lines.linewidth": 2,
            "patch.linewidth": 0,
            "font.size": 9,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def tracer_taux_par_groupe(
    ax: Axes, stats: pd.DataFrame, taux_global: float, titre: str
) -> Axes:
    """Taux de churn par modalité : un point par modalité, avec son intervalle de confiance.

    `stats` est le résultat de `eda.taux_par_groupe`. Le taux global sert de ligne de référence.
    Des points plutôt que des barres : l'information est la position du taux et la largeur de son
    intervalle, pas une surface.
    """
    positions = list(range(len(stats)))
    ax.axvline(taux_global, color=ENCRE_ATTENUEE, linewidth=1)
    ax.errorbar(
        stats["taux"],
        positions,
        xerr=[stats["taux"] - stats["ic_bas"], stats["ic_haut"] - stats["taux"]],
        fmt="o",
        color=SERIE_UNIQUE,
        markersize=6,
        elinewidth=1.5,
        capsize=3,
    )
    ax.annotate(
        "taux global",
        xy=(taux_global, 1.0),
        xycoords=("data", "axes fraction"),
        xytext=(3, 0),
        textcoords="offset points",
        va="bottom",
        fontsize=7,
        color=ENCRE_ATTENUEE,
    )
    ax.set_yticks(positions, [str(valeur) for valeur in stats.index])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", visible=False)
    ax.set_title(titre, pad=14)
    return ax


def tracer_taux_ordonne(
    ax: Axes, stats: pd.DataFrame, taux_global: float, titre: str, etiquette_x: str
) -> Axes:
    """Taux de churn le long d'un axe ordonné (ancienneté, position dans le cycle).

    Même contenu que `tracer_taux_par_groupe`, mais l'index porte un ordre numérique : il devient
    l'axe des abscisses, et le trait fin qui relie les points en donne la tendance.
    """
    abscisses = [float(valeur) for valeur in stats.index]
    ax.axhline(taux_global, color=ENCRE_ATTENUEE, linewidth=1)
    ax.errorbar(
        abscisses,
        stats["taux"],
        yerr=[stats["taux"] - stats["ic_bas"], stats["ic_haut"] - stats["taux"]],
        fmt="o-",
        color=SERIE_UNIQUE,
        markersize=4,
        linewidth=1,
        elinewidth=1,
        capsize=2,
    )
    ax.annotate(
        "taux global",
        xy=(1.0, taux_global),
        xycoords=("axes fraction", "data"),
        xytext=(0, 3),
        textcoords="offset points",
        ha="right",
        va="bottom",
        fontsize=7,
        color=ENCRE_ATTENUEE,
    )
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel(etiquette_x)
    ax.grid(axis="x", visible=False)
    ax.set_title(titre, pad=10)
    return ax


def tracer_correlations(fig: Figure, ax: Axes, correlations: pd.DataFrame, titre: str) -> Axes:
    """Carte des corrélations de rang, échelle divergente bleu ↔ gris ↔ rouge centrée sur zéro.

    L'échelle est fixée à [-1 ; 1] : deux cartes restent comparables, et le gris central marque
    bien l'absence de lien. La figure est fournie explicitement pour y poser la barre d'échelle.
    """
    image = ax.imshow(correlations, cmap=DIVERGENTE, vmin=-1, vmax=1)
    etiquettes = [str(colonne) for colonne in correlations.columns]
    ax.set_xticks(range(len(etiquettes)), etiquettes, rotation=90)
    ax.set_yticks(range(len(etiquettes)), etiquettes)
    ax.grid(visible=False)
    ax.set_title(titre, pad=10)
    barre = fig.colorbar(image, ax=ax, shrink=0.75)
    barre.outline.set_visible(False)
    barre.set_label("corrélation de Spearman", size=8)
    return ax


def enregistrer_figure(fig: Figure, nom: str) -> Path:
    """Enregistre la figure en PNG dans `reports/figures/` et renvoie son chemin.

    La métadonnée « Software » est retirée : le fichier ne change pas d'une version de matplotlib à
    l'autre si le dessin est identique.
    """
    chemin = config.FIGURES_DIR / f"{nom}.png"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(chemin, metadata={"Software": None})
    return chemin
