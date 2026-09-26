"""Conventions graphiques et enregistrement des figures (notebook et support de soutenance).

Palette de référence du skill dataviz, fond clair. Deux séries au plus en couleur d'identité ; une
série unique garde une seule teinte ; les liens positifs / négatifs utilisent une échelle divergente
bleu ↔ rouge à milieu gris neutre. Le module n'importe pas `pyplot`, pour rester utilisable hors
notebook.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from pathlib import Path

import matplotlib as mpl
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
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
# Rampe séquentielle à une seule teinte (skill dataviz, paliers 100 à 700 du bleu de référence) :
# une matrice de confusion ou une grandeur ordonnée (un ratio de coût croissant, 8.6) ne sont pas
# des identités catégorielles, mais une magnitude — clair vers foncé, jamais une palette cyclée.
SEQUENTIELLE = LinearSegmentedColormap.from_list("bleu_sequentiel", ["#cde2fb", "#0d366b"])

# Palette catégorielle à 3 slots (skill dataviz), un par famille comparée en 8.5 — ordre fixe,
# jamais recalculé. Validée : `node scripts/validate_palette.js "#2a78d6,#eb6834,#1baf7a"` passe
# les six contrôles (avertissement de contraste sur l'aqua, couvert par le tableau qui accompagne
# chaque figure). Les références (triviale, règle à une variable) n'ont pas de slot : elles se
# tracent en `ENCRE_ATTENUEE`, trait pointillé.
FAMILLES_COULEURS = {
    "lineaire": "#2a78d6",
    "foret": "#eb6834",
    "boosting": "#1baf7a",
}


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


def tracer_plis_apparies(
    ax: Axes, evalue: pd.DataFrame, colonne: str, titre: str, etiquette_y: str
) -> Axes:
    """Score de chaque famille, pli par pli — la lecture appariée de 8.5.5.

    Une ligne par famille comparée (couleur fixe, `FAMILLES_COULEURS`), sur le même axe des plis :
    si une ligne domine systématiquement une autre, l'écart entre moyennes ne doit rien au hasard
    du découpage — c'est ce que l'œil doit pouvoir voir avant le calcul de `ecart_apparie`.
    """
    for nom, sous_table in evalue.sort_values("pli").groupby("famille", sort=False):
        couleur = FAMILLES_COULEURS.get(nom, ENCRE_ATTENUEE)
        ax.plot(
            sous_table["pli"],
            sous_table[colonne],
            color=couleur,
            marker="o",
            markersize=3,
            linewidth=1.2,
            label=nom,
        )
    ax.set_xlabel("pli (répétitions concaténées)")
    ax.set_ylabel(etiquette_y)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_roc_pr(
    ax: Axes,
    courbes: dict[str, tuple[pd.Series, pd.Series]],
    titre: str,
    etiquette_x: str,
    etiquette_y: str,
    diagonale: bool = False,
    valeurs: dict[str, float] | None = None,
    prevalence: float | None = None,
) -> Axes:
    """Courbes ROC ou précision-rappel, une par famille (8.5.6).

    `courbes` associe un nom à un couple `(x, y)` déjà calculé (`sklearn.metrics.roc_curve` ou
    `precision_recall_curve`, appelés dans le notebook — ce module ne fait que dessiner). Un nom
    présent dans `FAMILLES_COULEURS` reçoit sa couleur pleine ; sinon, encre atténuée et trait
    pointillé — c'est ainsi que les références se distinguent des familles comparées.

    `valeurs` (8.6) : associe un nom à un chiffre ajouté à la légende — l'AUC pour la ROC, la
    précision moyenne pour la PR ; ce module ne nomme pas la métrique, le titre du graphique le
    fait déjà. `prevalence` : horizontale de référence sur la courbe PR — ce qu'un score constant
    y obtiendrait, l'équivalent de la diagonale sur la ROC.
    """
    for nom, (x, y) in courbes.items():
        etiquette = f"{nom} ({valeurs[nom]:.3f})" if valeurs and nom in valeurs else nom
        if nom in FAMILLES_COULEURS:
            ax.plot(x, y, color=FAMILLES_COULEURS[nom], linewidth=1.5, label=etiquette)
        else:
            ax.plot(x, y, color=ENCRE_ATTENUEE, linewidth=1, linestyle=":", label=etiquette)
    if diagonale:
        ax.plot([0, 1], [0, 1], color=AXE, linewidth=1, linestyle="--")
    if prevalence is not None:
        ax.axhline(prevalence, color=AXE, linewidth=1, linestyle="--")
    ax.set_xlabel(etiquette_x)
    ax.set_ylabel(etiquette_y)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.legend(loc="lower right" if diagonale else "lower left", fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_gain(
    ax: Axes,
    courbes: dict[str, pd.DataFrame],
    titre: str,
    etiquette_x: str = "part du portefeuille contactée",
    etiquette_y: str = "résiliations captées",
    courbes_reference: dict[str, pd.DataFrame] | None = None,
    style_reference: str = ":",
) -> Axes:
    """Courbe de gain cumulé : rappel à capacité fixée, sur toute la plage des capacités (8.5.6).

    `courbes` associe un nom à la table rendue par `evaluation.courbe_gain` (colonnes `part`,
    `rappel`). La diagonale — rappel = part contactée — est la référence du hasard : c'est
    exactement ce que rendrait un score constant (`rappel_a_capacite`, la référence triviale).

    `courbes_reference` (8.7, courbe de valeur captée) : tracées en `ENCRE_ATTENUEE` pointillé —
    par exemple l'oracle (`courbe_gain(valeur, valeur)`, le classement parfait). Sans ce repère,
    une courbe haute pourrait ne refléter que la concentration de la valeur sur quelques comptes,
    pas la qualité du modèle. `style_reference` en fixe le trait : à changer quand une courbe
    non tracée en couleur (une règle de comparaison) partage l'axe avec l'oracle (12.3), pour que
    deux courbes grises ne se distinguent pas par leur seule légende.
    """
    ax.plot([0, 1], [0, 1], color=AXE, linewidth=1, linestyle="--", label="hasard")
    for nom, courbe in (courbes_reference or {}).items():
        ax.plot(
            courbe["part"], courbe["rappel"], color=ENCRE_ATTENUEE, linewidth=1,
            linestyle=style_reference, label=nom,
        )
    for nom, courbe in courbes.items():
        couleur = FAMILLES_COULEURS.get(nom, ENCRE_ATTENUEE)
        style = "-" if nom in FAMILLES_COULEURS else ":"
        epaisseur = 1.5 if nom in FAMILLES_COULEURS else 1
        ax.plot(
            courbe["part"],
            courbe["rappel"],
            color=couleur,
            linewidth=epaisseur,
            linestyle=style,
            label=nom,
        )
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel(etiquette_x)
    ax.set_ylabel(etiquette_y)
    ax.legend(loc="lower right", fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_matrices_confusion(axes: Sequence[Axes], matrices: dict[str, pd.DataFrame]) -> None:
    """Une matrice de confusion par seuil comparé, sur une échelle de comptage partagée (8.6).

    `matrices` associe un titre (le seuil, ou ce qu'il signifie) à la table 2×2 rendue par
    `seuil.matrice_confusion`. Rampe séquentielle d'une seule teinte, partagée entre les
    matrices : une case plus foncée signale un effectif plus grand, comparable d'une matrice à
    l'autre. Les effectifs sont écrits dans chaque case — la lecture ne dépend jamais de la seule
    couleur.
    """
    vmax = max(matrice.to_numpy().max() for matrice in matrices.values())
    for ax, (titre, matrice) in zip(axes, matrices.items(), strict=True):
        valeurs = matrice.to_numpy()
        ax.imshow(valeurs, cmap=SEQUENTIELLE, vmin=0, vmax=vmax)
        for i in range(valeurs.shape[0]):
            for j in range(valeurs.shape[1]):
                couleur_texte = FOND if valeurs[i, j] > vmax * 0.6 else ENCRE
                ax.text(
                    j, i, f"{valeurs[i, j]:,}".replace(",", " "),
                    ha="center", va="center", color=couleur_texte, fontsize=9,
                )
        ax.set_xticks(range(matrice.shape[1]), matrice.columns, rotation=20, ha="right")
        ax.set_yticks(range(matrice.shape[0]), matrice.index)
        ax.grid(visible=False)
        ax.set_title(titre, pad=10, fontsize=10)


def tracer_cout_seuil(
    ax: Axes, couts: dict[float, pd.Series], seuil_capacite: float, titre: str
) -> Axes:
    """Coût attendu selon le seuil, une courbe par ratio de coût faux négatif / faux positif (8.6).

    Les ratios forment une grandeur ordonnée (un coût relatif croissant), donc une rampe
    séquentielle d'une seule teinte, du clair (ratio faible) au foncé (ratio élevé) — jamais une
    palette catégorielle, qui suggérerait des identités indépendantes plutôt qu'un ordre. `couts`
    associe un ratio à la table rendue par `seuil.cout_attendu` (index = seuil).
    """
    ratios = sorted(couts)
    for i, ratio in enumerate(ratios):
        fraction = i / (len(ratios) - 1) if len(ratios) > 1 else 1.0
        couleur = SEQUENTIELLE(0.25 + 0.75 * fraction)  # évite le pas le plus clair, peu lisible
        ax.plot(
            couts[ratio].index, couts[ratio].to_numpy(),
            color=couleur, linewidth=1.5, label=f"ratio {ratio:g}",
        )
    ax.axvline(seuil_capacite, color=ENCRE_ATTENUEE, linewidth=1, linestyle="--")
    ax.annotate(
        "seuil de capacité",
        xy=(seuil_capacite, 1.0),
        xycoords=("data", "axes fraction"),
        xytext=(3, 0),
        textcoords="offset points",
        va="bottom",
        fontsize=7,
        color=ENCRE_ATTENUEE,
    )
    ax.set_xlabel("seuil de décision")
    ax.set_ylabel("coût attendu (unités de coût d'un faux positif)")
    ax.legend(loc="upper right", fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_predit_observe(ax: Axes, observe: pd.Series, predit: pd.Series, titre: str) -> Axes:
    """Valeur prédite contre valeur observée, hors pli — la cible secondaire (8.7).

    Échelle log-log : la cible est très asymétrique (maximum 2 000 000 €, médiane 11 200 €), une
    échelle linéaire écraserait la masse des petits comptes dans un coin du graphique. La diagonale
    marque la prédiction parfaite, pas une régression ajustée sur le nuage de points.
    """
    ax.scatter(observe, predit, s=10, color=SERIE_UNIQUE, alpha=0.4, edgecolors="none")
    limite_basse = min(observe.min(), predit.min())
    limite_haute = max(observe.max(), predit.max())
    ax.plot(
        [limite_basse, limite_haute],
        [limite_basse, limite_haute],
        color=AXE,
        linewidth=1,
        linestyle="--",
    )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("valeur observée (€)")
    ax.set_ylabel("valeur prédite (€)")
    ax.set_title(titre, pad=10)
    return ax


# Forme du marqueur par type de pénalité (9.2) : la forme, pas la couleur, distingue les trois.
MARQUEURS_PENALITE = {"l2": "o", "l1": "^", "elasticnet": "s"}
LIBELLES_PENALITE = {"l2": "L2", "l1": "L1", "elasticnet": "elastic-net"}


def tracer_essais_reglage(
    ax: Axes,
    essais: pd.DataFrame,
    titre: str,
    reference: float | None = None,
    marge: float = 0.02,
) -> Axes:
    """Précision moyenne de chaque essai du réglage approfondi selon `C` (9.2).

    `essais` porte les colonnes `C`, `penalite` (`l2`, `l1`, `elasticnet`) et `precision_moyenne`.
    Une seule teinte ; le type de pénalité est distingué par la **forme** du marqueur. `reference`
    trace en pointillé la précision moyenne de la configuration déjà retenue, le seuil à dépasser.

    Avec une `reference`, le cadre s'arrête `marge` en dessous : quelques essais aberrants (un `C`
    si petit que tous les coefficients s'annulent) écraseraient sinon tous les autres. Le nombre
    d'essais laissés hors cadre est écrit sur la figure.
    """
    for penalite, marqueur in MARQUEURS_PENALITE.items():
        sous_table = essais[essais["penalite"] == penalite]
        if sous_table.empty:
            continue
        ax.scatter(
            sous_table["C"],
            sous_table["precision_moyenne"],
            marker=marqueur,
            s=36,
            color=SERIE_UNIQUE,
            alpha=0.85,
            label=LIBELLES_PENALITE[penalite],
        )
    if reference is not None:
        ax.axhline(reference, color=ENCRE_ATTENUEE, linewidth=1, linestyle=":")
        ax.annotate(
            "configuration actuelle",
            xy=(1.0, reference),
            xycoords=("axes fraction", "data"),
            xytext=(-3, 3),
            textcoords="offset points",
            ha="right",
            fontsize=7,
            color=ENCRE_ATTENUEE,
        )
    if reference is not None:
        plancher = reference - marge
        ax.set_ylim(bottom=plancher)
        caches = int((essais["precision_moyenne"] < plancher).sum())
        if caches:
            ax.annotate(
                f"{caches} essai(s) sous {plancher:.3f}, hors cadre",
                xy=(0.01, 0.03),
                xycoords="axes fraction",
                fontsize=7,
                color=ENCRE_ATTENUEE,
            )
    ax.set_xscale("log")
    ax.set_xlabel("C (inverse de la force de régularisation)")
    ax.set_ylabel("précision moyenne (25 plis)")
    ax.legend(title="pénalité", loc="lower right", fontsize=7, title_fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_courbe_apprentissage(
    ax: Axes,
    tailles: Sequence[int],
    entrainement: tuple[Sequence[float], Sequence[float]],
    validation: tuple[Sequence[float], Sequence[float]],
    titre: str,
) -> Axes:
    """Score d'entraînement et de validation selon la taille du jeu d'entraînement (9.3).

    Chaque argument `entrainement` et `validation` est un couple `(moyennes, écarts-types)` par
    taille. L'écart entre les deux courbes mesure le sur-apprentissage ; leur pente en fin de
    course dit si davantage de comptes aideraient. Entraînement en pointillé orange, validation en
    trait plein bleu : deux séries, deux teintes du module, et deux styles de trait.
    """
    for (moyennes, ecarts), couleur, style, nom in (
        (entrainement, CHURN, "--", "entraînement"),
        (validation, NON_CHURN, "-", "validation"),
    ):
        moyennes_ = pd.Series(list(moyennes), index=list(tailles))
        ecarts_ = pd.Series(list(ecarts), index=list(tailles))
        ax.plot(moyennes_.index, moyennes_, color=couleur, linestyle=style, marker="o",
                markersize=4, linewidth=1.5, label=nom)
        ax.fill_between(moyennes_.index, moyennes_ - ecarts_, moyennes_ + ecarts_,
                        color=couleur, alpha=0.15, linewidth=0)
    ax.set_xlabel("comptes d'entraînement")
    ax.set_ylabel("précision moyenne")
    ax.legend(loc="lower right", fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_coefficients_par_ajustement(
    ax: Axes, coefficients: pd.DataFrame, colonnes: Sequence[str], titre: str
) -> Axes:
    """Coefficient de chaque colonne à chaque ajustement de la validation croisée (9.4).

    `coefficients` : une ligne par ajustement, une colonne par colonne encodée
    (`explain.coefficients_par_ajustement`). `colonnes` fixe l'ordre, de haut en bas. Un point par
    ajustement : si les points d'une colonne restent du même côté de zéro, son signe est stable.
    """
    ax.axvline(0, color=ENCRE_ATTENUEE, linewidth=1)
    for position, colonne in enumerate(colonnes):
        valeurs = coefficients[colonne]
        ax.scatter(valeurs, [position] * len(valeurs), s=14, color=SERIE_UNIQUE, alpha=0.5,
                   edgecolors="none")
    ax.set_yticks(range(len(colonnes)), list(colonnes))
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("coefficient (matrice standardisée)")
    ax.set_title(titre, pad=10)
    return ax


def tracer_fiabilite(ax: Axes, courbes: dict[str, pd.DataFrame], titre: str) -> Axes:
    """Courbe de fiabilité : fréquence observée selon la probabilité prédite (9.5).

    `courbes` associe un nom de famille à la table rendue par `evaluation.courbe_fiabilite`
    (colonnes `probabilite_moyenne`, `frequence_observee`). La diagonale est la calibration
    parfaite : une probabilité de 0,3 se réalise dans 30 % des cas.
    """
    ax.plot([0, 1], [0, 1], color=AXE, linewidth=1, linestyle="--", label="calibration parfaite")
    for nom, courbe in courbes.items():
        ax.plot(courbe["probabilite_moyenne"], courbe["frequence_observee"],
                color=FAMILLES_COULEURS.get(nom, ENCRE_ATTENUEE), marker="o", markersize=4,
                linewidth=1.5, label=nom)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("probabilité prédite (moyenne du groupe)")
    ax.set_ylabel("fréquence observée")
    ax.legend(loc="upper left", fontsize=7)
    ax.set_title(titre, pad=10)
    return ax


def tracer_importances(
    ax: Axes, resume: pd.DataFrame, leurres: Collection[str], titre: str
) -> Axes:
    """Importance par permutation de chaque variable, avec son intervalle à 95 % (9.6).

    `resume` : le résultat de `explain.resumer_importance` (colonnes `moyenne`, `borne_basse`,
    `borne_haute`). Les leurres présumés sont distingués par la **forme** — marqueur creux — et
    non par la seule couleur.
    """
    ax.axvline(0, color=ENCRE_ATTENUEE, linewidth=1)
    for position, (variable, ligne) in enumerate(resume.iterrows()):
        creux = variable in leurres
        bas = ligne["moyenne"] - ligne["borne_basse"]
        haut = ligne["borne_haute"] - ligne["moyenne"]
        ax.errorbar(
            ligne["moyenne"], position, xerr=[[bas], [haut]],
            fmt="o", color=SERIE_UNIQUE, markerfacecolor=FOND if creux else SERIE_UNIQUE,
            markersize=6, elinewidth=1.2, capsize=2,
        )
    ax.set_yticks(range(len(resume)), [str(v) for v in resume.index])
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("perte de précision moyenne si la variable est permutée")
    ax.legend(
        handles=[
            Line2D([], [], marker="o", linestyle="", color=SERIE_UNIQUE, label="variable"),
            Line2D([], [], marker="o", linestyle="", color=SERIE_UNIQUE, markerfacecolor=FOND,
                   label="leurre présumé"),
        ],
        loc="lower right", fontsize=7,
    )
    ax.set_title(titre, pad=10)
    return ax


def tracer_contributions(ax: Axes, contributions: pd.DataFrame, titre: str) -> Axes:
    """Contributions signées d'un compte à son score, avec la valeur brute de chaque variable (9.7).

    `contributions` : le résultat de `explain.contributions_compte` (index = variable, colonnes
    `valeur` et `contribution`). Rouge : la variable **augmente** le risque ; bleu : elle le
    **diminue** — les deux pôles de l'échelle divergente du module, le signe étant aussi porté par
    le sens de la barre.
    """
    positions = range(len(contributions))
    couleurs = ["#e34948" if c > 0 else "#2a78d6" for c in contributions["contribution"]]
    ax.barh(list(positions), contributions["contribution"], color=couleurs, height=0.6)
    ax.axvline(0, color=ENCRE_ATTENUEE, linewidth=1)
    etiquettes = [
        f"{variable} = {ligne['valeur']}" for variable, ligne in contributions.iterrows()
    ]
    ax.set_yticks(list(positions), etiquettes)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("contribution au score (log-cotes)")
    ax.set_title(titre, pad=10)
    return ax


def tracer_ecarts_segments(
    axes: Sequence[Axes],
    tables: dict[str, pd.DataFrame],
    tests: pd.DataFrame,
    rappel_global: float,
) -> None:
    """Rappel par modalité, un axe par variable : la mesure de l'égalité des chances (12.5).

    `tables` associe une variable au résultat de `impacts.ecarts_par_segment` ; `tests` est celui de
    `impacts.tester_ecarts_de_rappel` (index `variable`, `modalite`, colonne `etabli`). Un point par
    modalité, avec son intervalle de Wilson à 95 % et, en étiquette, le nombre de résiliations sur
    lequel il repose. Le **marqueur** porte le verdict, non la couleur : plein, l'écart au rappel
    hors de la modalité est établi (Holm, 5 %) ; creux, il ne l'est pas. Une seule teinte.
    """
    for ax, (variable, table) in zip(axes, tables.items(), strict=True):
        positions = list(range(len(table)))
        ax.axvline(rappel_global, color=ENCRE_ATTENUEE, linewidth=1, linestyle="--")
        for position, (modalite, ligne) in zip(positions, table.iterrows(), strict=True):
            if pd.isna(ligne["rappel"]):
                continue
            etabli = bool(tests.loc[(variable, modalite), "etabli"])
            ax.errorbar(
                ligne["rappel"],
                position,
                xerr=[
                    [ligne["rappel"] - ligne["rappel_ic_bas"]],
                    [ligne["rappel_ic_haut"] - ligne["rappel"]],
                ],
                fmt="o",
                color=SERIE_UNIQUE,
                markerfacecolor=SERIE_UNIQUE if etabli else FOND,
                markersize=6,
                elinewidth=1.5,
                capsize=3,
            )
        ax.set_yticks(
            positions, [f"{modalite} (n={int(n)})" for modalite, n in table["resiliations"].items()]
        )
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("rappel (part des résiliations signalées)")
        ax.set_title(variable, pad=8)
    legende = [
        Line2D([], [], color=ENCRE_ATTENUEE, linestyle="--", label="rappel global"),
        Line2D([], [], color=SERIE_UNIQUE, marker="o", linestyle="", label="écart établi"),
        Line2D(
            [], [], color=SERIE_UNIQUE, marker="o", markerfacecolor=FOND, linestyle="",
            label="écart non établi",
        ),
    ]
    axes[0].legend(handles=legende, loc="lower left", fontsize=7)


def enregistrer_figure(fig: Figure, nom: str) -> Path:
    """Enregistre la figure en PNG dans `reports/figures/` et renvoie son chemin.

    La métadonnée « Software » est retirée : le fichier ne change pas d'une version de matplotlib à
    l'autre si le dessin est identique.
    """
    chemin = config.FIGURES_DIR / f"{nom}.png"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(chemin, metadata={"Software": None})
    return chemin
