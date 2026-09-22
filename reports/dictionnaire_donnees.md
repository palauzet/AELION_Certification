# Dictionnaire des données — churn SaaS

> Source : `Enonce cas usage_churn_saas.pdf` (cf. [`PROJECT.md`](../PROJECT.md) § 2).
> Vérifié contre les en-têtes réels des CSV le 2026-07-28.
> Encodage des 3 fichiers : UTF-8 **avec BOM** (`EF BB BF`) → lire avec `encoding="utf-8-sig"`.

## Vue d'ensemble

| Fichier                                  | Rôle                   | Lignes | Colonnes | Clé         |
| ---------------------------------------- | ---------------------- | ------ | -------- | ----------- |
| `data/bronze/churn_saas_complet.csv`     | jeu principal          | ~5000  | 29       | `client_id` |
| `data/bronze/churn_saas_echantillon.csv` | extrait de contrôle    | 50     | 29       | `client_id` |
| `data/bronze/catalogue_plans.csv`        | référentiel des offres | 4      | 6        | `plan`      |

## `churn_saas_complet.csv` / `churn_saas_echantillon.csv` — 29 variables

| #   | Variable                       | Type                    | Description                                  | Exemple / Plage réelle                                       |
| --- | ------------------------------ | ----------------------- | -------------------------------------------- | ------------------------------------------------------------ |
| 1   | `client_id`                    | texte                   | Identifiant unique du compte client          | ex. CLI-000001                                               |
| 2   | `date_souscription`            | date                    | Date de souscription (formats mêlés)         | AAAA-MM-JJ, JJ/MM/AAAA, JJ mois AAAA                         |
| 3   | `jour_souscription`            | catégoriel              | Jour de semaine de la souscription           | lundi … dimanche                                             |
| 4   | `secteur`                      | catégoriel              | Secteur d'activité du client                 | Tech, Finance, Commerce, Santé, Industrie, Public, Éducation |
| 5   | `pays`                         | catégoriel              | Pays de facturation                          | France, Espagne, Canada, Allemagne, Suisse, Belgique         |
| 6   | `taille_entreprise`            | catégoriel              | Segment de taille (TPE/PME/ETI/GE)           | TPE, PME, ETI, GE                                            |
| 7   | `plan`                         | catégoriel              | Formule d'abonnement (référentiel catalogue) | Pro, Business, Starter, Enterprise                           |
| 8   | `anciennete_mois`              | entier                  | Ancienneté du compte en mois                 | 1 – 36                                                       |
| 9   | `sieges_souscrits`             | entier                  | Nombre de licences souscrites                | 1 – 898                                                      |
| 10  | `utilisateurs_actifs`          | entier                  | Utilisateurs actifs (<= sièges)              | 0 – 829                                                      |
| 11  | `taux_adoption_pct`            | décimal                 | Taux d'adoption (%) = actifs/sièges          | 0.0 – 100.0                                                  |
| 12  | `connexions_30j`               | entier                  | Connexions sur 30 jours                      | 0 – 156                                                      |
| 13  | `heures_usage_30j`             | décimal                 | Heures d'usage cumulées 30 j                 | 0.0 – 170.4                                                  |
| 14  | `fonctionnalites_total`        | entier                  | Fonctionnalités offertes par le plan         | 8 – 40                                                       |
| 15  | `fonctionnalites_utilisees`    | entier                  | Fonctionnalités effectivement utilisées      | 0 – 40                                                       |
| 16  | `nb_integrations`              | entier                  | Intégrations tierces connectées              | 0 – 16                                                       |
| 17  | `derniere_connexion_jours`     | entier                  | Jours depuis la dernière connexion           | 0 – 200                                                      |
| 18  | `tickets_support_90j`          | entier                  | Tickets support sur 90 j                     | 0 – 17                                                       |
| 19  | `delai_reponse_support_h`      | décimal                 | Délai moyen de réponse support (h)           | 0.5 – 56.5                                                   |
| 20  | `csat`                         | entier                  | Satisfaction client (1-5)                    | 1 – 5                                                        |
| 21  | `retards_paiement_12m`         | entier                  | Retards de paiement sur 12 mois              | 0 – 7                                                        |
| 22  | `revenu_mensuel_recurrent_eur` | décimal                 | MRR — revenu mensuel récurrent (€)           | 9.1 – 89402.9                                                |
| 23  | `couleur_theme_interface`      | catégoriel              | Thème d'interface choisi                     | clair, vert, bleu, violet, sombre                            |
| 24  | `code_datacenter`              | catégoriel              | Datacenter d'hébergement                     | eu-w3, us-e1, ap-s1, eu-w1                                   |
| 25  | `groupe_experimentation`       | catégoriel              | Bucket A/B test                              | B, A, control                                                |
| 26  | `commentaire_csm`              | texte libre             | Note libre du Customer Success Manager       | champ libre (souvent vide)                                   |
| 27  | `sante_compte_fin_periode`     | entier                  | Score santé calculé en FIN de période        | 0 – 100                                                      |
| 28  | `valeur_vie_client_eur`        | numérique (cible régr.) | Valeur vie client estimée (€)                | 300 – 2 000 000                                              |
| 29  | `churn`                        | binaire                 | Résiliation à l'échéance (1) ou non (0)      | {0, 1}                                                       |

## `catalogue_plans.csv` — référentiel des offres

| #   | Variable                     | Type   | Description                        | Valeurs (vérifiées)                |
| --- | ---------------------------- | ------ | ---------------------------------- | ---------------------------------- |
| 1   | `plan`                       | texte  | Nom du plan                        | Starter, Pro, Business, Enterprise |
| 2   | `prix_mensuel_par_siege_eur` | entier | Prix mensuel par siège (€)         | 12, 25, 45, 80                     |
| 3   | `fonctionnalites_incluses`   | entier | Nombre de fonctionnalités incluses | 8, 16, 26, 40                      |
| 4   | `sla_reponse_h`              | entier | SLA de réponse support (h)         | 24, 12, 6, 3                       |
| 5   | `quota_stockage_go`          | entier | Quota de stockage (Go)             | 10, 100, 500, 2000                 |
| 6   | `support_dedie`              | texte  | Support dédié (Oui/Non)            | Non, Non, Oui, Oui                 |

## Couche gold — `data/gold/churn.parquet` et `clv.parquet`

Tables produites par `churn-prepare` (cf. [`README.md`](../README.md)), **non versionnées** : elles
se reconstruisent à l'identique depuis `data/bronze/`, le code et la date d'extraction. L'empreinte
de chacune est enregistrée dans [`manifeste_gold.json`](manifeste_gold.json), lui versionné.

Chaque table compte **5 000 lignes et 27 colonnes** : 26 variables explicatives, identiques d'une
table à l'autre, et une cible — `churn` pour l'une, `valeur_vie_client_eur` pour l'autre.
`client_id` est en **index** et non en colonne, si bien qu'une table gold n'expose que la cible et
les variables explicatives.

### Les 27 colonnes

Les descriptions sont celles du tableau bronze ci-dessus ; seules les variables construites en
reçoivent une nouvelle, plus bas. La dernière ligne remplace `churn` dans `clv.parquet`.

| #   | Variable                       | Type              | Origine                   | Manquants |
| --- | ------------------------------ | ----------------- | ------------------------- | --------- |
| 1   | `jour_souscription`            | catégoriel        | silver                    | —         |
| 2   | `secteur`                      | catégoriel        | silver                    | 250       |
| 3   | `pays`                         | catégoriel        | silver                    | 200       |
| 4   | `taille_entreprise`            | catégoriel        | silver                    | —         |
| 5   | `plan`                         | catégoriel        | silver                    | —         |
| 6   | `anciennete_mois`              | entier            | silver                    | —         |
| 7   | `sieges_souscrits`             | entier            | silver                    | —         |
| 8   | `utilisateurs_actifs`          | entier            | silver                    | —         |
| 9   | `taux_adoption_pct`            | décimal           | silver, complétée         | —         |
| 10  | `connexions_30j`               | entier            | silver                    | —         |
| 11  | `heures_usage_30j`             | décimal           | silver                    | 300       |
| 12  | `fonctionnalites_total`        | entier            | silver                    | —         |
| 13  | `fonctionnalites_utilisees`    | entier            | silver                    | —         |
| 14  | `nb_integrations`              | entier (nullable) | silver                    | 200       |
| 15  | `derniere_connexion_jours`     | entier            | silver                    | —         |
| 16  | `tickets_support_90j`          | entier            | silver                    | —         |
| 17  | `delai_reponse_support_h`      | décimal           | silver                    | 500       |
| 18  | `csat`                         | entier (nullable) | silver                    | 400       |
| 19  | `retards_paiement_12m`         | entier (nullable) | silver                    | 250       |
| 20  | `revenu_mensuel_recurrent_eur` | décimal           | silver                    | 150       |
| 21  | `couleur_theme_interface`      | catégoriel        | silver                    | —         |
| 22  | `code_datacenter`              | catégoriel        | silver                    | —         |
| 23  | `groupe_experimentation`       | catégoriel        | silver                    | —         |
| 24  | `churn`                        | entier            | cible (churn)             | —         |
| 25  | `ecart_sla_h`                  | décimal           | construite                | 500       |
| 26  | `ratio_mrr`                    | décimal           | construite                | 150       |
| 27  | `part_fonctionnalites`         | décimal           | construite                | —         |
| 27′ | `valeur_vie_client_eur`        | décimal           | cible (valeur vie client) | —         |

### Variables construites

| Variable               | Définition                                                                           | Type    | Manquants              |
| ---------------------- | ------------------------------------------------------------------------------------ | ------- | ---------------------- |
| `ecart_sla_h`          | `delai_reponse_support_h` − `sla_reponse_h` du plan                                  | décimal | 500, hérités du délai  |
| `ratio_mrr`            | `revenu_mensuel_recurrent_eur` / (`prix_mensuel_par_siege_eur` × `sieges_souscrits`) | décimal | 150, hérités du revenu |
| `part_fonctionnalites` | `fonctionnalites_utilisees` / `fonctionnalites_total`                                | décimal | —                      |

Une valeur manquante dans un ingrédient donne une variable construite manquante : elle n'est pas
comblée en gold, le comblement appartenant au pipeline. Les colonnes du catalogue qui servent au
calcul — `sla_reponse_h`, `prix_mensuel_par_siege_eur` — sont retirées ensuite, étant déductibles
de `plan`.

### Ce qui a été retiré de silver

| Colonne                    | Motif                                       | Table         |
| -------------------------- | ------------------------------------------- | ------------- |
| `client_id`                | identifiant — passé en index                | les deux      |
| `_ligne_source`            | lignage — numéro de ligne du fichier source | les deux      |
| `sante_compte_fin_periode` | fuite — calculée en fin de période          | les deux      |
| `commentaire_csm`          | fuite — date de rédaction inconnue          | les deux      |
| `date_souscription`        | sans apport — déductible de l'ancienneté    | les deux      |
| `date_extraction`          | sans apport — constante sur un instantané   | les deux      |
| `valeur_vie_client_eur`    | fuite — cible du second cas d'usage         | `churn` seule |
| `churn`                    | fuite symétrique — issue connue après coup  | `clv` seule   |

Les motifs complets vivent dans `EXCLUSIONS_CHURN` et `EXCLUSIONS_CLV`
(`src/saas_churn/data/leakage.py`), dont `justifier()` produit le tableau affiché en section 7 du
notebook. Ils ne sont pas recopiés ici.

`lot_scoring.parquet` porte les mêmes 26 variables explicatives, sans aucune cible : un lot à
scorer ne connaît pas encore l'issue.

## Notes de lecture

- Descriptions et types : reprises telles quelles depuis l'énoncé (cf. `PROJECT.md` § 2).
- La colonne « Type » indique le type *attendu métier*, pas le dtype pandas : « catégoriel » y qualifie une variable dont les valeurs sont des modalités, quel que soit son stockage — en gold, ces colonnes sont stockées en `string`, aucune n'est au dtype `category` (les écarts de typage et de format relèvent des sections 5 et 7 du notebook).
- Mis à jour le 2026-09-22 pour la couche gold.
- Ce document décrit les données ; il ne les analyse pas. Les jugements de qualité (leurres, piège de fuite, imputation) relèvent des sections 5 à 7 du notebook.
