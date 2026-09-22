"""Nettoyage : typage, valeurs manquantes, doublons, incohérences — C3.

Couche silver : version fidèle de la source, formats corrigés. Chaque règle corrige un
**format**, jamais une **valeur** : aucune imputation, aucune colonne retirée, aucune valeur
aberrante corrigée. Modifier une valeur est une décision de préparation, prise et justifiée
sur la couche gold.

Chaque règle s'arrête sur une erreur plutôt que de produire silencieusement des NaN : une
donnée inattendue doit être examinée, pas absorbée.

Les transformations sont ligne à ligne et sans état, à l'exception du dédoublonnage, qui
compare les lignes entre elles sans rien apprendre. Rien ici ne peut donc créer de fuite
entre entraînement et test.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from saas_churn.data.loaders import COLONNE_LIGNE_SOURCE

# Connues seulement à la fin de la période observée : un lot à scorer ne les porte pas.
COLONNES_FIN_DE_PERIODE = ("churn", "sante_compte_fin_periode", "valeur_vie_client_eur")

# Référentiels de modalités (reports/dictionnaire_donnees.md).
REFERENTIELS = {
    "secteur": ("Tech", "Finance", "Commerce", "Santé", "Industrie", "Public", "Éducation"),
    "pays": ("France", "Espagne", "Canada", "Allemagne", "Suisse", "Belgique"),
    "taille_entreprise": ("TPE", "PME", "ETI", "GE"),
    "plan": ("Starter", "Pro", "Business", "Enterprise"),
}

# Colonnes décimales, avec l'unité que chacune peut porter en suffixe (None : aucune).
DECIMAUX = {
    "taux_adoption_pct": "%",
    "heures_usage_30j": None,
    "delai_reponse_support_h": "h",
    "revenu_mensuel_recurrent_eur": "€",
    "valeur_vie_client_eur": None,
}

ENTIERS = (
    "anciennete_mois",
    "sieges_souscrits",
    "utilisateurs_actifs",
    "connexions_30j",
    "fonctionnalites_total",
    "fonctionnalites_utilisees",
    "nb_integrations",
    "derniere_connexion_jours",
    "tickets_support_90j",
    "csat",
    "retards_paiement_12m",
    "sante_compte_fin_periode",
    "churn",
)

ENTIERS_PLANS = (
    "prix_mensuel_par_siege_eur",
    "fonctionnalites_incluses",
    "sla_reponse_h",
    "quota_stockage_go",
)

MOIS_ANGLAIS = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
    "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
}

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")

# Le taux d'adoption est arrondi au dixième : un écart de 0,05 point est normal.
TOLERANCE_TAUX = 0.1


def _erreur_si(rejet: pd.Series, serie: pd.Series, regle: str) -> None:
    """Lève une erreur citant quelques valeurs fautives si `rejet` en désigne."""
    if rejet.any():
        exemples = sorted(serie.loc[rejet].astype(str).unique())[:5]
        raise ValueError(
            f"{serie.name} — {regle} : {int(rejet.sum())} valeur(s) rejetée(s), ex. {exemples}"
        )


def vides_en_nan(df: pd.DataFrame) -> pd.DataFrame:
    """Règle 5 — une cellule vide devient NaN (retourne une copie).

    Pour `commentaire_csm`, le vide signifie « pas de commentaire » et non « valeur
    inconnue » : la distinction est documentée et traitée en préparation.
    """
    resultat = df.copy()
    texte = resultat.select_dtypes("object").columns
    resultat[texte] = resultat[texte].mask(resultat[texte].eq(""))
    return resultat


def convertir_decimal(serie: pd.Series, unite: str | None) -> pd.Series:
    """Règle 1 — nombre en texte → float : unité retirée, virgule remplacée par un point.

    Garde-fou : au plus deux chiffres après le séparateur. « 1,234 » serait ambigu
    (décimale ou milliers) : la valeur est rejetée plutôt que devinée. Une unité autre que
    celle de la colonne est rejetée aussi.
    """
    suffixe = rf"(?:\s*{unite})?" if unite else ""
    extrait = serie.str.extract(rf"^(-?\d+(?:[.,]\d{{1,2}})?){suffixe}$", expand=False)
    _erreur_si(serie.notna() & extrait.isna(), serie, "format numérique")
    return extrait.str.replace(",", ".", regex=False).astype(float)


def convertir_entier(serie: pd.Series) -> pd.Series:
    """Règle 4 — entier en texte → `int64`, ou `Int64` (entier nullable) s'il y a des manquants."""
    _erreur_si(~serie.str.fullmatch(r"-?\d+", na=True), serie, "format entier")
    entiers = serie.astype(float).astype("Int64")
    return entiers if entiers.isna().any() else entiers.astype("int64")


def convertir_date(serie: pd.Series) -> pd.Series:
    """Règle 2 — date en texte → datetime, en essayant explicitement trois formats.

    Pas d'inférence (`format="mixed"`) : devant « 04/03/2024 », elle devrait deviner entre
    le 4 mars et le 3 avril. Le format JJ/MM/AAAA est imposé ; si le fichier était en
    MM/JJ, toute date au second champ supérieur à 12 échouerait et lèverait une erreur.
    Les mois abrégés en anglais passent par une table explicite, indépendante de la locale.
    """
    iso = pd.to_datetime(serie, format="%Y-%m-%d", errors="coerce")
    jjmm = pd.to_datetime(serie, format="%d/%m/%Y", errors="coerce")
    parties = serie.str.extract(r"^(\d{1,2}) ([A-Za-z]{3}) (\d{4})$")
    mois = parties[1].map(MOIS_ANGLAIS)
    en_toutes_lettres = pd.to_datetime(
        parties[0] + "/" + mois + "/" + parties[2], format="%d/%m/%Y", errors="coerce"
    )
    resultat = iso.fillna(jjmm).fillna(en_toutes_lettres)
    _erreur_si(serie.notna() & resultat.isna(), serie, "format de date")
    return resultat


def normaliser_categorie(serie: pd.Series, referentiel: tuple[str, ...]) -> pd.Series:
    """Règle 3 — modalité ramenée à sa forme de référence, espaces et casse ignorés.

    Garde-fou : une modalité absente du référentiel (faute de frappe, variante non
    accentuée) est rejetée plutôt que rapprochée approximativement.
    """
    formes = {modalite.lower(): modalite for modalite in referentiel}
    normalisee = serie.str.strip().str.lower().map(formes)
    _erreur_si(serie.notna() & normalisee.isna(), serie, "modalité hors référentiel")
    return normalisee


def supprimer_doublons(clients: pd.DataFrame) -> pd.DataFrame:
    """Règle 6 — suppression des doublons exacts, à appliquer **après** les conversions.

    L'ordre compte : sur les données brutes, deux lignes ne différant que par « 42,9 » et
    « 42.9 » ne seraient pas reconnues comme doublons. `_ligne_source` est exclue de la
    comparaison ; la première occurrence est conservée.

    Garde-fou : `client_id` doit être unique ensuite. Deux lignes au même identifiant mais
    aux valeurs différentes sont un conflit à trancher, pas un doublon.
    """
    colonnes = [c for c in clients.columns if c != COLONNE_LIGNE_SOURCE]
    resultat = clients.drop_duplicates(subset=colonnes, keep="first").reset_index(drop=True)
    identifiants = resultat["client_id"]
    _erreur_si(identifiants.duplicated(keep=False), identifiants, "identifiant en conflit")
    return resultat


def _a_convertir(silver: pd.DataFrame, colonnes: Iterable[str]) -> list[str]:
    """Colonnes présentes à convertir ; seule l'absence d'une colonne de fin de période passe.

    Un lot à scorer n'a ni `churn`, ni `sante_compte_fin_periode`, ni `valeur_vie_client_eur` :
    ces valeurs n'existent pas au moment où l'on prédit. Toute autre colonne manquante reste une
    anomalie du fichier, et arrête le traitement.
    """
    manquantes = [colonne for colonne in colonnes if colonne not in silver.columns]
    inattendues = [c for c in manquantes if c not in COLONNES_FIN_DE_PERIODE]
    if inattendues:
        raise ValueError(f"colonne(s) absente(s) du fichier : {inattendues}")
    return [colonne for colonne in colonnes if colonne in silver.columns]


def construire_silver_clients(bronze: pd.DataFrame) -> pd.DataFrame:
    """Règles 1 à 6 appliquées au jeu clients bronze, à l'échantillon ou à un lot à scorer."""
    silver = vides_en_nan(bronze)
    for colonne in _a_convertir(silver, DECIMAUX):
        silver[colonne] = convertir_decimal(silver[colonne], DECIMAUX[colonne])
    for colonne in _a_convertir(silver, ENTIERS):
        silver[colonne] = convertir_entier(silver[colonne])
    for colonne in _a_convertir(silver, ("date_souscription",)):
        silver[colonne] = convertir_date(silver[colonne])
    for colonne in _a_convertir(silver, REFERENTIELS):
        silver[colonne] = normaliser_categorie(silver[colonne], REFERENTIELS[colonne])
    # Texte en type chaîne : valeur manquante unique (pd.NA), relue à l'identique depuis parquet.
    texte = silver.select_dtypes("object").columns
    silver[texte] = silver[texte].astype("string")
    return supprimer_doublons(silver)


def construire_silver_plans(bronze: pd.DataFrame) -> pd.DataFrame:
    """Catalogue : `plan` normalisé (clé de jointure), entiers, `support_dedie` en booléen."""
    silver = vides_en_nan(bronze)
    silver["plan"] = normaliser_categorie(silver["plan"], REFERENTIELS["plan"])
    for colonne in ENTIERS_PLANS:
        silver[colonne] = convertir_entier(silver[colonne])
    oui_non = silver["support_dedie"].map({"Oui": True, "Non": False})
    _erreur_si(silver["support_dedie"].notna() & oui_non.isna(), silver["support_dedie"], "Oui/Non")
    silver["support_dedie"] = oui_non.astype("boolean")
    silver["plan"] = silver["plan"].astype("string")
    return silver


def ajouter_date_extraction(silver: pd.DataFrame, date_extraction: str) -> pd.DataFrame:
    """Règle 7 — date d'extraction de l'instantané.

    Elle n'est pas fournie avec les données livrées : sa valeur est une hypothèse, estimée dans
    le notebook à partir de la date de souscription et de l'ancienneté. En exploitation, elle
    est connue à l'ingestion. La colonne permettra d'empiler plusieurs instantanés sans refonte.
    """
    # Même résolution que `date_souscription` : un Timestamp lu depuis du texte est à la seconde.
    return silver.assign(date_extraction=pd.Timestamp(date_extraction).as_unit("ns"))


def controler_coherence(clients: pd.DataFrame, plans: pd.DataFrame) -> pd.DataFrame:
    """Contrôles de cohérence sur silver : ils signalent, ils ne corrigent rien.

    Chaque contrôle ne porte que sur les lignes où ses colonnes sont renseignées. Les
    violations éventuelles sont tranchées en préparation.
    """
    c = clients
    taux_calcule = 100 * c["utilisateurs_actifs"] / c["sieges_souscrits"]
    incluses = c["plan"].map(plans.set_index("plan")["fonctionnalites_incluses"])
    jour_calcule = c["date_souscription"].dt.dayofweek.map(dict(enumerate(JOURS)))
    controles = [
        (
            "utilisateurs_actifs ≤ sieges_souscrits",
            ["utilisateurs_actifs", "sieges_souscrits"],
            c["utilisateurs_actifs"] > c["sieges_souscrits"],
        ),
        (
            "fonctionnalites_utilisees ≤ fonctionnalites_total",
            ["fonctionnalites_utilisees", "fonctionnalites_total"],
            c["fonctionnalites_utilisees"] > c["fonctionnalites_total"],
        ),
        (
            "taux_adoption_pct = 100 × actifs / sièges",
            ["taux_adoption_pct", "utilisateurs_actifs", "sieges_souscrits"],
            (c["taux_adoption_pct"] - taux_calcule).abs() > TOLERANCE_TAUX,
        ),
        (
            "jour_souscription = jour de date_souscription",
            ["jour_souscription", "date_souscription"],
            c["jour_souscription"] != jour_calcule,
        ),
        (
            "connexions_30j > 0 ⇒ derniere_connexion_jours ≤ 30",
            ["connexions_30j", "derniere_connexion_jours"],
            (c["connexions_30j"] > 0) & (c["derniere_connexion_jours"] > 30),
        ),
        (
            "fonctionnalites_total = fonctionnalites_incluses du plan",
            ["fonctionnalites_total", "plan"],
            c["fonctionnalites_total"] != incluses,
        ),
    ]
    lignes = []
    for libelle, colonnes, violation in controles:
        renseigne = c[colonnes].notna().all(axis=1)
        lignes.append(
            {
                "controle": libelle,
                "lignes_verifiees": int(renseigne.sum()),
                "violations": int((violation & renseigne).sum()),
            }
        )
    return pd.DataFrame(lignes)
