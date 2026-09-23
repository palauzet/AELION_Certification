# Journal de normalisation des données

> Suivi chronologique des actions et des choix de la normalisation bronze / silver / gold. Une entrée par étape, écrite à la fin de l'étape et avant tout commit. Les échecs de vérification sont consignés tels quels.
>
> Ce fichier trace **toutes** les actions, y compris celles sur le dépôt. Le journal de bord du notebook (sections 5 et 7) reprend uniquement les décisions sur les données, sous forme argumentée.

## 2026-09-15 — Étape 0 : ouverture du journal et décisions de cadrage

- **Action** : création de ce journal ; profilage en lecture seule des trois CSV pour dimensionner le plan.
- **Fichiers** : `reports/journal_normalisation.md` (créé).
- **Choix** :
  - discipline en trois couches bronze / silver / gold, **sans** infrastructure lakehouse ;
  - silver corrige le format, jamais la valeur ; gold porte les exclusions propres à chaque cas d'usage ;
  - aucune statistique apprise avant le découpage entraînement / test — seul le dédoublonnage est autorisé en amont ;
  - dossiers renommés en `bronze` / `silver` / `gold` ;
  - bronze et silver construits en section 5, EDA sur silver en section 6, gold en section 7 ;
  - enrichissement du jeu prévu sans être réalisé : silver portera une `date_extraction` ;
  - deux journaux : ce fichier (toutes les actions) et le journal de bord du notebook (décisions sur les données).
- **Alternatives écartées** :
  - infrastructure lakehouse (Spark, Delta) : disproportionnée pour 5 035 lignes et trois fichiers ;
  - conserver `raw` / `interim` / `processed` : deux vocabulaires à défendre entre notebook et dépôt ;
  - tout le nettoyage en section 7 : l'EDA aurait porté sur une vue typée provisoire, avec une conversion écrite deux fois ;
  - simuler dès maintenant des instantanés mensuels : coûteux tant que le besoin de démontrer la dérive n'est pas établi.
- **Vérification** : profilage en lecture seule — 3 formats numériques par colonne, sans séparateur de milliers ; 3 formats de date, JJ/MM confirmé, mois en anglais ; 35 doublons exacts ; tous les invariants respectés ; date implicite autour de début février 2025 ; échantillon composé de 50 lignes du jeu complet. Chiffres à recalculer dans le notebook, pas à recopier.
- **Commit** : non commité.
- **Questions ouvertes** :
  - échéance contractuelle : l'instantané de février 2025 éclaire la question différée, à confirmer en section 5 ;
  - `commentaire_csm` et `date_souscription` brute : exclusion à trancher avec preuves en section 7 ;
  - `churn` comme variable du modèle de CLV : fuite symétrique à examiner.

## 2026-09-15 — Étape 1 : renommage des dossiers de données

- **Action** : `git mv` de `data/raw` → `data/bronze`, `data/interim` → `data/silver`, `data/processed` → `data/gold` ; mise à jour de toutes les références.
- **Fichiers** : `src/saas_churn/config.py` (constantes `DATA_BRONZE` / `DATA_SILVER` / `DATA_GOLD` et `BRONZE_*`, ajout de `SILVER_CLIENTS`, `SILVER_PLANS`, `GOLD_CHURN`, `GOLD_CLV`), `tests/test_smoke.py`, `README.md`, `.gitignore`, `pyproject.toml` (commentaire), `reports/dictionnaire_donnees.md` (tableau réaligné). Hors étape : `tools/generer_sommaire.py` (ligne trop longue, voir vérification).
- **Choix** : renommer les constantes en même temps que les dossiers (`RAW_CLIENTS` → `BRONZE_CLIENTS`, etc.) — un seul vocabulaire, aucun nom mort.
- **Alternatives écartées** : alias de compatibilité (`DATA_RAW = DATA_BRONZE`) — inutile, seul le test de fumée utilisait ces constantes.
- **Vérification** :
  - recherche des anciennes références dans les sources : aucun résultat ;
  - `uv run pytest` : 2 tests passés ;
  - `uv run ruff check .` : **échec au premier passage** — `E501` dans `tools/generer_sommaire.py:67`, antérieur à cette étape (commit `7bfbbff`). Ligne découpée ; second passage sans erreur ;
  - `data/silver/.gitkeep` et `data/gold/.gitkeep` présents. Git affiche des renommages croisés (`interim → gold`, `processed → silver`) : les deux `.gitkeep` étant vides et identiques, la détection de renommage les apparie arbitrairement. Sans effet.
- **Commit** : non commité.
- **Questions ouvertes** : aucune.

## 2026-09-15 — Étape 2 : couche bronze (`loaders.py`)

- **Action** : implémentation du chargement bronze et de ses tests.
- **Fichiers** : `src/saas_churn/data/loaders.py` (`charger_clients`, `charger_plans`, constante `COLONNE_LIGNE_SOURCE`), `tests/test_loaders.py` (7 tests).
- **Choix** :
  - lecture tout en texte (`dtype=str`, `keep_default_na=False`) : aucune conversion implicite. Les cellules vides restent `""` et seront converties explicitement en silver ;
  - `_ligne_source` = numéro de ligne dans le fichier (en-tête en ligne 1), placé en première colonne pour la traçabilité ;
  - une fonction interne unique et deux points d'entrée nommés, avec chemin par défaut : `charger_clients()` se lit sans commentaire dans le notebook, et l'échantillon passe par le même chargeur.
- **Alternatives écartées** :
  - index pandas (à partir de 0) comme repère de ligne : ne correspond pas à ce qu'on lit en ouvrant le CSV ;
  - contrôle du schéma (29 colonnes attendues) dès le chargement : hors du rôle du bronze, qui montre les données telles qu'elles sont.
- **Vérification** :
  - hypothèse de numérotation vérifiée avant écriture : fins de ligne LF, 5 036 / 51 / 5 lignes physiques, aucune ligne vide ;
  - `uv run pytest` : 9 tests passés, dont 7 nouveaux ;
  - `uv run ruff check .` : sans erreur ;
  - chargement réel : clients 5 035 × 30, `_ligne_source` de 2 à 5 036, 0 NaN, 5 305 cellules vides — soit exactement la somme des vides par colonne du profilage de l'étape 0, qui comptait aussi les cellules composées d'espaces : il n'y en a donc aucune. Échantillon 50 × 30, catalogue 4 × 7 ;
  - l'éditeur (Pyright) signale `import pytest` non résolu : son interpréteur n'est pas le `.venv`. Sans effet sous `uv run`.
- **Commit** : non commité.
- **Questions ouvertes** : aucune.

## 2026-09-15 — Étape 3 : couche silver (`cleaning.py`)

- **Action** : implémentation des sept règles silver, des contrôles de cohérence et de leurs tests.
- **Fichiers** : `src/saas_churn/data/cleaning.py`, `tests/test_cleaning.py` (24 tests).
- **Choix** :
  - chaque règle lève une erreur sur une valeur inattendue au lieu de produire un NaN silencieux ;
  - décimaux : une unité propre à chaque colonne (`%`, `h`, `€`) ; au plus deux chiffres après le séparateur, sinon rejet (ambiguïté entre décimale et milliers) ;
  - dates : trois formats essayés explicitement, JJ/MM imposé, table explicite des mois anglais ;
  - catégories : table « forme en minuscules → forme de référence », rejet de toute modalité hors référentiel ;
  - entiers en `int64`, ou `Int64` nullable pour les colonnes avec manquants (`nb_integrations`, `csat`, `retards_paiement_12m`) ;
  - `valeur_vie_client_eur` en `float64` bien que toutes ses valeurs soient entières : le dictionnaire la type « numérique », et c'est un montant en euros, comme le MRR ;
  - catalogue : `support_dedie` (Oui/Non) en booléen nullable ;
  - dédoublonnage après conversion, première occurrence conservée ; un même `client_id` avec des valeurs différentes lève une erreur (conflit, pas doublon) ;
  - `date_extraction` ajoutée par une fonction séparée, appelée **après** les contrôles qui en fondent la valeur ;
  - `date_implicite` : date de souscription + n mois calendaires.
- **Alternatives écartées** :
  - `pd.to_datetime(format="mixed")` : trancherait l'ambiguïté JJ/MM en silence ;
  - rapprochement approximatif des modalités (distance d'édition) : masquerait une vraie faute de saisie ;
  - `pd.to_numeric(errors="coerce")` : un format inattendu deviendrait un NaN indiscernable d'un vrai manquant ;
  - faire taire les avertissements Pyright de l'éditeur : ils tiennent aux annotations de pandas (`df["col"]` typé « Series ou DataFrame ») ; mypy, configuré dans le projet, ne signale rien. Deux avertissements ont été levés sans alourdir le code (`.loc`, conversion via `float`).
- **Vérification** :
  - `uv run pytest` : 33 tests passés, dont 24 nouveaux ; `ruff` et `mypy` sans erreur ;
  - silver réel : 5 035 → 5 000 lignes, 35 doublons retirés, `client_id` unique, 0 date non convertie, modalités 7 / 6 / 4 / 4 ; silver reconstruit deux fois identique ; bronze non modifié ;
  - types : 11 `int64` (dont `_ligne_source`), 3 `Int64`, 5 `float64`, 1 `datetime64`, 10 texte ;
  - contrôles de cohérence : 0 violation sur les 6 contrôles ;
  - date implicite : du 2025-01-23 au 2025-02-25, médiane au 2025-02-06 ;
  - échantillon : 50 lignes, aucun doublon.
- **Constats à exploiter** :
  - après dédoublonnage, les manquants sont des nombres ronds — 150, 200, 250, 300, 400, 500 sur 5 000, soit 3 à 10 % selon la colonne — sauf `commentaire_csm` (2 773). Hypothèse : manquants injectés à taux fixe, puis doublons copiés avec leurs vides. À **vérifier** en EDA (lien avec `churn`), pas à supposer ;
  - l'étalement de la date implicite (33 jours) dépasse la longueur d'un mois calendaire. Avec une date d'extraction unique et une ancienneté en mois calendaires, arrondie ou tronquée, l'écart ne pourrait pas dépasser un mois : l'ancienneté a donc probablement été calculée selon une autre convention (en jours, par exemple).
- **Commit** : non commité.
- **Questions ouvertes** :
  - convention de calcul de `anciennete_mois` et valeur de `date_extraction` : à trancher en section 5, en comparant les conventions. L'estimation varie de quelques jours, pas de mois — février 2025 dans tous les cas examinés. `date_implicite` pourra devoir changer de convention.

## 2026-09-15 — Étape 4 : notebook, section 5 (bronze, silver, contrôles)

- **Action** : rédaction et exécution de la section 5 — chargement bronze, description des variables, inventaire des défauts, construction silver, contrôles de cohérence, estimation de la date d'extraction, enregistrement parquet, journal de bord. Lexique complété, sommaire régénéré.
- **Fichiers** :
  - `notebooks/churn_saas_certification.ipynb` : 35 cellules insérées (5.1 à 5.5 et journal de bord), 5 entrées au lexique technique (bronze / silver / gold, entier nullable, instantané, lignage, parquet) ;
  - `src/saas_churn/data/cleaning.py` : retrait de `date_implicite`, résolution de `date_extraction`, colonnes texte en `string` ;
  - `tests/test_cleaning.py` : retrait du test de `date_implicite`, deux assertions ajoutées, un test d'aller-retour parquet ;
  - `data/silver/clients.parquet` et `data/silver/plans.parquet` : générés, non versionnés ;
  - plan : ajout de l'étape 8.
- **Choix** :
  - **exigence de mise en production** (demande utilisateur) : l'application doit pouvoir tourner sans notebook. Le notebook ne contient donc aucune transformation : il appelle le package et montre les preuves. Un point d'entrée `churn-prepare` est ajouté au plan (étape 8) ;
  - convention d'ancienneté : seuls les mois de 30 jours, révolus ou arrondis, sont compatibles avec une date d'extraction unique. Retenu : mois révolus (convention habituelle), extraction au **2025-02-15**, milieu de l'intervalle du 9 au 20 février ;
  - `date_implicite` retirée du package : elle calculait en mois calendaires, convention réfutée par les données, et l'estimation ne concerne que le fichier livré — en exploitation, la date est fournie à l'ingestion. L'analyse des conventions reste dans le notebook, comme preuve ;
  - colonnes texte du silver en type `string` ;
  - affichage : largeur de colonne portée à 120 caractères pour que les preuves ne soient pas tronquées.
- **Alternatives écartées** :
  - conserver l'analyse des conventions dans le package : code d'enquête sans usage en exploitation ;
  - tolérer l'écart de valeurs manquantes lors de la relecture parquet : aurait masqué l'incohérence au lieu de la corriger.
- **Vérification** :
  - **première exécution en échec** : la relecture parquet échoue sur `date_extraction`, en `datetime64[s]` (un `Timestamp` lu depuis du texte est à la seconde) alors que parquet relit en `datetime64[ms]`. Corrigé dans `ajouter_date_extraction` (`as_unit("ns")`), assertion de type ajoutée au test ;
  - **deuxième exécution réussie, mais avec avertissement** `FutureWarning: Mismatched null-like values None and nan` : les colonnes texte portaient `nan`, que parquet relit en `None`. Corrigé par le type `string`. Test d'aller-retour parquet ajouté, avec les avertissements traités en erreurs : il aurait détecté les deux défauts ;
  - ruff, qui contrôle aussi le notebook : 2 lignes trop longues au premier passage, corrigées ;
  - exécution finale : 17 cellules de code exécutées dans l'ordre, 0 erreur, 0 sortie d'avertissement ;
  - sorties conformes au texte rédigé : 659 dates au premier champ > 12 contre 0 au second, mois de `Jan` à `Dec` en anglais, 35 doublons, 5 035 → 5 000 lignes, 0 violation sur 6 contrôles, 50 / 50 lignes d'échantillon présentes dans le jeu complet, seules les conventions en mois de 30 jours compatibles ;
  - `uv run pytest` : 33 tests passés ; `ruff` et `mypy` sans erreur ; sommaire : 41 ancres, aucun lien orphelin.
- **Corrections d'entrées précédentes** :
  - le plan annonçait 29 variantes pour `secteur` : ce décompte incluait la valeur vide, il y en a 28 ;
  - l'étape 3 annonçait une estimation de la date d'extraction variant « de quelques jours » selon la convention : entre mois révolus et mois arrondis, l'écart atteint deux à trois semaines.
- **Commit** : non commité.
- **Questions ouvertes** :
  - hypothèse `date_extraction` = 15 février 2025 : à valider ;
  - valeurs manquantes en nombres ronds (retrait à taux fixe ?) : à tester en EDA ;
  - les 5 marqueurs `[à quantifier]` de la section 4 sont débloqués, les données étant désormais chargées.

## 2026-09-15 — Correctif : diagnostic de typage signalé dans la section 5

- **Suivi** : les étapes 0 à 4 ont été commitées et poussées dans `33a1a4d`.
- **Action** : l'utilisateur signale une erreur ou un avertissement sur `re.sub(r"\d", "9", v)` ; diagnostic puis correction.
- **Fichiers** : `notebooks/churn_saas_certification.ipynb` (3 cellules des parties 5.1 et 5.3).
- **Diagnostic** :
  - non reproduit à l'exécution : sorties du notebook sans avertissement ; compilation de toutes les cellules et exécution de l'expression sur les données réelles, avertissements traités en erreurs, sans résultat ;
  - Pyright en mode du projet (basic) puis en mode standard : rien sur cette ligne ;
  - Pyright en mode **strict** : reproduit à la colonne de `v` — `Argument type is unknown` (paramètre `string` de `re.sub`) et `Type of parameter "v" is unknown`. Même diagnostic sur `re.sub(r"\d+", "9", valeur)` dans la cellule des nombres ;
  - cause : les annotations de pandas typent `df["colonne"]` comme « DataFrame, Series ou inconnu », si bien que la fonction anonyme reçoit un argument de type inconnu. Diagnostic de typage, pas bogue : les 5 035 valeurs sont bien du texte.
- **Choix** : remplacer `map` + `lambda` + `re.sub` par `.str.replace(..., regex=True)`, l'équivalent vectorisé de pandas. La fonction `motif` et l'import `re`, devenus inutiles, sont retirés.
- **Alternatives écartées** :
  - annoter les fonctions (`valeur: str`) : lève le diagnostic mais garde une boucle Python ligne à ligne là où pandas fournit l'opération ;
  - désactiver la règle dans l'éditeur : masquerait le signal sans améliorer le code.
- **Vérification** :
  - `ruff` sans erreur ; Pyright strict : plus aucun diagnostic sur `re.sub` ni sur une fonction anonyme (il n'en reste aucune dans le notebook) ;
  - réexécution complète : 0 erreur, 0 avertissement ; tableaux des formats numériques et des formats de date **identiques** à ceux de la version précédente ;
  - package non modifié : tests non relancés.
- **Constat** : avant correction, Pyright strict remontait 137 diagnostics sur le code du notebook ; ceux examinés sont de même nature (types partiellement inconnus issus des annotations de pandas). La configuration Pyright du projet (mode basic) ne couvre que `src` et `tests` : un éditeur réglé en strict affichera ces diagnostics dans le notebook.
- **Commit** : non commité.
- **Questions ouvertes** : ~~mode de contrôle de l'éditeur de l'utilisateur (strict ?) à confirmer~~ — close :
  - éditeur vérifié : VS Code avec Pylance pour seule extension de typage, aucun réglage de mode de contrôle (ni dans les paramètres utilisateur, ni dans un réglage d'espace de travail). L'éditeur n'est donc pas réglé en strict ;
  - le message d'origine n'a pas été conservé : son identité avec le diagnostic reproduit en mode strict reste plausible mais **non confirmée** ;
  - problème résolu selon l'utilisateur après la correction.

## 2026-09-15 — Journal de bord du notebook regroupé en annexe

- **Suivi** : le correctif précédent a été commité dans `cf5b516` (non poussé).
- **Action** : à la demande de l'utilisateur, le journal de bord du notebook est regroupé dans une partie dédiée de l'annexe (section 15, avant le lexique), organisée par section, avec références de paragraphe.
- **Fichiers** : `notebooks/churn_saas_certification.ipynb`.
- **Constat à l'origine de la demande** : le guide exige un journal aux sections 2, 3 et 4, qui n'en comportaient aucun d'identifié ; la section 5, qui n'en exige pas, en avait un.
- **Choix** :
  - journal dans le notebook et non dans un fichier séparé : l'énoncé et le guide exigent un notebook « intégrant le journal de bord » ;
  - placement en annexe, sans toucher à la numérotation imposée ;
  - une ligne de renvoi à la fin des sections 2 à 5, vers des ancres `jdb-2` à `jdb-5`, hors du format `sec-*` géré par le générateur de sommaire ;
  - entrées de la section 5 déplacées, titres complétés des paragraphes concernés ; premier jet pour les sections 2 (4 entrées et éléments exclus), 3 (4 entrées) et 4 (5 entrées), rédigé à partir des arbitrages déjà présents dans le texte, **à relire par l'utilisateur** ;
  - renvoi périmé corrigé en 3.2a : « (cf. 2.4 du journal de bord) » visait un paragraphe qui n'a jamais existé, remplacé par « (cf. 2.4) ».
- **Alternatives écartées** :
  - journal dans un fichier hors notebook : risque de non-conformité au livrable ;
  - journal au fil de chaque section : proposé, écarté par l'utilisateur au profit d'un journal séparé.
- **Vérification** :
  - export HTML : ancres `jdb-2` à `jdb-5` présentes, aucun lien interne sans cible ; sommaire : « Journal de bord » sous la section 15, 41 ancres, aucun orphelin ;
  - un seul titre « Journal de bord » dans le notebook ; `ruff` sans erreur ;
  - notebook non réexécuté : modifications limitées au texte, sorties inchangées.
- **Constat hors périmètre, non corrigé** : la section 2 renvoie à des sections non écrites (« cf. section 11 » en 2.1, « section 11 » en 2.4, « en section 12 » en 2.3), contrairement à la règle sur les renvois.
- **Commit** : non commité.
- **Questions ouvertes** : relecture des entrées des sections 2 à 4.

## 2026-09-15 — Plan EDA, étape 0 : ouverture

- **Suivi** : `b061299` poussé ; `e099d1c` (document de l'épreuve orale) commité, non poussé.
- **Action** : plan de l'analyse exploratoire (section 6) approuvé. Ce journal de suivi le couvre aussi ; son nom est historique.
- **Fichiers** : aucun à ce stade.
- **Choix** :
  - découpage entraînement / test **avant** l'EDA, stratifié sur `churn`, 80 / 20, graine fixe, enregistré et versionné ; toute analyse liée à la cible porte sur le jeu d'entraînement ;
  - mesures `[à quantifier]` de 4.6.1, 4.6.3 et 4.6.6 produites en section 6 sur les 5 000 comptes, résultats reportés en section 4 sans renvoi numéroté ;
  - fonctions d'analyse répétées dans `saas_churn/analysis`, testées ;
  - figures clés enregistrées dans `reports/figures/` pour le support de soutenance ;
  - EDA avant gold : gold et le pipeline respecteront le découpage.
- **Alternatives écartées** :
  - EDA sur les 5 000 comptes : les choix guidés par la cible auraient vu les comptes qui servent à l'évaluation ;
  - fonctions d'analyse écrites dans le notebook : code répété, non testé, non réutilisable pour la surveillance en exploitation ;
  - figures uniquement dans le notebook : export manuel pour la soutenance.
- **Vérification** : sans objet.
- **Commit** : non commité.
- **Questions ouvertes** : aucune.

## 2026-09-15 — Plan EDA, étape E1 : découpage entraînement / test

- **Action** : implémentation du découpage et de ses tests, enregistrement du fichier de référence ; rédaction et exécution de l'introduction de la section 6 et de la partie 6.1.
- **Fichiers** :
  - `src/saas_churn/config.py` : `DECOUPAGE`, `PART_TEST`, `GRAINE` ;
  - `src/saas_churn/data/decoupage.py` : `decouper`, `charger_decoupage`, `fixer_decoupage`, `extraire` ;
  - `tests/test_decoupage.py` : 8 tests ;
  - `data/decoupage.csv` : créé, à versionner ;
  - notebook : 4 cellules (introduction de la section 6, partie 6.1), sommaire régénéré.
- **Choix** :
  - le fichier enregistré fait foi : `fixer_decoupage` relit `data/decoupage.csv` s'il existe et ne procède à un tirage qu'en son absence. Un changement de version de scikit-learn ne peut donc pas modifier le jeu de test ;
  - garde-fous : identifiant répété refusé avant le tirage ; fichier ne couvrant pas exactement les comptes refusé ; compte absent du découpage refusé à l'extraction ;
  - tirage sur les comptes triés par identifiant, pour ne pas dépendre de l'ordre des lignes ;
  - dans le notebook, variable `jeu_test` plutôt que `test`, nom trop ambigu.
- **Alternatives écartées** :
  - refaire le tirage à chaque exécution : le jeu de test pourrait changer avec l'environnement ;
  - comparer le fichier à un nouveau tirage à chaque exécution du notebook : bloquerait l'exécution sur une autre version de scikit-learn. Cette comparaison est confiée aux tests.
- **Vérification** :
  - `tests/test_decoupage.py` avant création du fichier : 7 passés, 1 ignoré (le test du fichier réel, attendu) ;
  - exécution du notebook : 0 erreur, 0 avertissement. Entraînement : 4 000 comptes dont 1 120 résiliations ; test : 1 000 comptes dont 280 ; taux de churn de 28,0 % dans les deux jeux ; aucun compte commun ;
  - `data/decoupage.csv` : 5 000 comptes ;
  - `uv run pytest` avec le fichier présent : 41 tests passés, dont le test du fichier réel (fichier identique au tirage du code, 1 000 comptes en test) ; `ruff` et `mypy` sans erreur ; sommaire : 42 ancres, aucun orphelin.
- **Commit** : non commité.
- **Questions ouvertes** : aucune.

## 2026-09-15 — Plan EDA, étape E2 : fonctions d'analyse et conventions graphiques

- **Suivi** : étape E1 commitée dans `dc66be2` (non poussée).
- **Action** : module `saas_churn/analysis` et ses tests ; vérification de la palette de couleurs.
- **Fichiers** :
  - `src/saas_churn/analysis/eda.py` : `intervalle_wilson`, `taux_par_groupe`, `ajuster_holm`, `lien_manquants_cible`, `v_de_cramer`, `classer_cramer`, `auc_univariee`, `classer_auc`, `k_anonymat` ;
  - `src/saas_churn/analysis/figures.py` : palette, `appliquer_style`, `tracer_taux_par_groupe`, `enregistrer_figure` ;
  - `tests/test_eda.py` : 13 tests.
- **Choix** :
  - intervalles de confiance de Wilson, fiables aux petits effectifs ;
  - correction de Holm écrite dans le module (scipy ne la fournit pas), testée sur un exemple calculé à la main ;
  - `classer_cramer` renvoie aussi la p-valeur du χ² et sa correction de Holm : un V de Cramér seul ne dit pas si un écart dépasse le hasard ;
  - deux fonctions de classement et une fonction de tracé ajoutées au plan initial, pour ne pas répéter le même code sur une dizaine de colonnes ;
  - `figures.py` n'importe pas `pyplot`, pour rester utilisable hors notebook ; la métadonnée « Software » est retirée des PNG.
- **Alternatives écartées** :
  - statsmodels pour la correction des tests multiples : une dépendance de plus pour quelques lignes ;
  - intervalle par approximation normale : moins fiable pour les petits effectifs.
- **Vérification** :
  - palette (`validate_palette.js`, fond clair) : tous les contrôles passent — écart pour les daltoniens 24,7 (minimum 8), en vision normale 33,6 (minimum 15), contraste d'au moins 3:1 ;
  - `ruff` : 4 docstrings trop longues au premier passage, puis 1 restante, corrigées ; une condition « Yoda » (SIM300) dans un test, corrigée ;
  - `uv run pytest` : 54 tests passés ; `mypy` sans erreur.
- **Commit** : non commité.
- **Questions ouvertes** : aucune.

## 2026-09-15 — Plan EDA, étape E3 (1/2) : notebook, parties 6.2 à 6.5

- **Action** : calcul des statistiques sur le jeu d'entraînement, rédaction des parties 6.2 à 6.5, exécution, enregistrement et relecture des figures.
- **Fichiers** : notebook (19 cellules) ; `reports/figures/` : `6_3_manquants_et_churn.png`, `6_4_auc_univariees.png`, `6_4_distributions_principales.png`, `6_5_taux_par_modalite.png`.
- **Constats** (jeu d'entraînement, 4 000 comptes) :
  - cible : 28,0 % de churn, intervalle de confiance de 26,6 à 29,4 % ;
  - valeurs manquantes : aucun écart de churn significatif sur les 9 colonnes (p-valeur brute minimale 0,13 ; toutes à 1 après Holm). Sur 34 couples colonne à manquants × segment : 3 p-valeurs brutes inférieures à 5 %, aucune après Holm. Vide de `commentaire_csm` : 27,3 % de churn contre 28,8 % ;
  - variables numériques : AUC univariées de 0,65 à 0,76 pour les variables d'usage, de paiement et de support ; `fonctionnalites_total` 0,58, `revenu_mensuel_recurrent_eur` 0,56, `sieges_souscrits` 0,53. Forte asymétrie des utilisateurs actifs, des jours depuis la dernière connexion, du MRR et des sièges ;
  - variables catégorielles : `plan` (V = 0,13 ; Starter 37,1 %, Enterprise 20,5 %) et `taille_entreprise` (V = 0,07 ; TPE 32,0 %) significatives après Holm. `secteur` non significatif (p ajustée 0,77). Cinq variables avec V < 0,05 et p ajustée égale à 1 : `jour_souscription`, `pays`, `code_datacenter`, `couleur_theme_interface`, `groupe_experimentation`.
- **Choix** :
  - toutes les analyses liées à la cible portent sur les 4 000 comptes d'entraînement ;
  - variables faiblement liées présentées comme des **indices** de leurres, sans exclusion (critères de 4.8) ;
  - valeurs manquantes : résultat présenté comme compatible avec le hasard, sans le démontrer, en rappelant la limite de puissance des tests ;
  - figure 6.3 : une teinte pour « valeur manquante », du gris pour « valeur renseignée », afin de ne pas réutiliser les couleurs réservées à churn / non-churn ;
  - figure 6.5 : points et intervalles plutôt que barres.
- **Vérification** :
  - première exécution : 0 erreur, 0 avertissement ; `ruff` : 2 lignes trop longues dans le notebook, corrigées ;
  - relecture des 4 figures après rendu : figure 6.5 en barres pleines jugée non conforme aux conventions (grands aplats saturés), refaite en points ; libellé d'axe de la figure 6.4 raccourci ;
  - exécution finale : 0 erreur, 0 avertissement, 4 figures ; les figures non modifiées gardent exactement la même taille de fichier d'une exécution à l'autre ; `pytest` (54), `ruff` et `mypy` sans erreur ; sommaire : 46 ancres, aucun orphelin.
- **Commit** : non commité.
- **Questions ouvertes** :
  - traitement des valeurs manquantes (comblement simple, sans indicateur) : à trancher lors de la préparation ;
  - lien probable entre `plan` et `taille_entreprise` : à examiner en 6.6 ;
  - figures de `reports/figures/` à versionner au prochain commit, comme prévu par le plan.

## 2026-09-21 — Périmètre de l'EDA : jeu d'entraînement ou jeu complet

- **Action** : réexamen de la décision « découper avant d'explorer » validée dans le plan EDA, à la suite d'une objection de méthode ; décision maintenue et explicitée dans le notebook.
- **Fichiers** : notebook, partie 6.1 (cellules `eda-6-1-texte` et `eda-6-1-lecture`).
- **Choix** : l'analyse liée à la cible reste sur les 4 000 comptes d'entraînement. Le texte de 6.1 est réécrit sous la forme question / pratiques existantes / choix / coût du choix / exception, au lieu d'une seule justification affirmative.
- **Alternatives écartées** : explorer les 5 000 comptes et ne réserver le jeu d'entraînement qu'aux statistiques apprises (imputation, encodage, standardisation). Pratique répandue et défendable — l'exploration ne produit aucune valeur qui entre dans le modèle. Écartée parce que plusieurs constats de la section 6 débouchent sur des décisions de préparation guidées par la cible : prises au vu des comptes d'évaluation, elles rendraient la mesure finale de performance flatteuse. Le basculement avait été chiffré (réécriture de 6.1, recalcul de 6.2 à 6.5 et des 4 figures) avant d'être écarté.
- **Coût assumé** : intervalles de confiance calculés sur 4 000 comptes au lieu de 5 000.
- **Exception maintenue** : les mesures de conformité de 6.9, qui ne font pas intervenir la cible, portent sur les 5 000 comptes.
- **Vérification** : notebook rechargé sans erreur de format ; partie 6.1 relue.
- **Commit** : non commité.
- **Questions ouvertes** : reprendre le même raisonnement, en prose resserrée, dans le journal de bord de la section 6 (étape E4).

## 2026-09-21 — Plan EDA, étape E3 (2/2) : notebook, parties 6.6 à 6.8

- **Action** : ajout de deux fonctions de tracé au package, rédaction et exécution des parties 6.6 (redondances et variables construites), 6.7 (recherche de fuite) et 6.8 (ancienneté et échéance), enregistrement et relecture des six figures.
- **Fichiers** : `src/saas_churn/analysis/figures.py` (`tracer_taux_ordonne`, `tracer_correlations`), `tests/test_eda.py` (2 tests, 56 au total), notebook (16 cellules), `reports/figures/` : `6_6_correlations.png`, `6_6_variables_candidates.png`, `6_7_sante_compte.png`, `6_7_commentaire_csm.png`, `6_8_anciennete.png`, `6_8_cycle_annuel.png`.
- **Constats** (jeu d'entraînement, 4 000 comptes) :
  - redondances : six paires au-delà de 0,80 en valeur absolue. Usage (`connexions_30j`, `heures_usage_30j`, `taux_adoption_pct`) ; taille du déploiement (`sieges_souscrits`, `utilisateurs_actifs`, `revenu_mensuel_recurrent_eur`) ; formule souscrite (`delai_reponse_support_h` et `fonctionnalites_total`, −0,83) ;
  - variables candidates : gradients réguliers du taux de churn (écart au SLA 17,8 % → 46,9 % ; rapport au tarif catalogue 40,9 % → 18,3 % ; part de fonctionnalités utilisées 50,7 % → 14,7 %). Seul `ratio_mrr` améliore l'AUC univariée de son ingrédient (0,606 contre 0,559) ; `ecart_sla_h` 0,633 contre 0,648 et `part_fonctionnalites` 0,651 contre 0,687 ;
  - fuite : `sante_compte_fin_periode` AUC 0,998, 90,7 % de churn sous un score de 40 contre 0,3 % au-dessus, 238 comptes au score nul tous résiliés. `commentaire_csm` V de Cramér 0,295, avec **quatre** modalités quasi déterministes (100 %, 95,7 %, 1,2 %, 0,6 %) ; les 2 203 comptes sans commentaire sont au taux global. `valeur_vie_client_eur` AUC 0,583 et corrélation de rang 0,935 avec le revenu mensuel ;
  - ancienneté : 54,7 % de churn à un mois, 37,7 % à six mois, 7 à 12 % entre dix-huit et vingt-quatre mois. Pic de 556 comptes à un mois, contre 121 à 218 pour les dix mois suivants ;
  - échéance : **aucun cycle annuel**. Les ancienneté multiples de douze résilient à 18,9 %, sous le taux global ; le relief du profil modulo 12 disparaît en retirant les comptes d'un mois ;
  - structure : chaque valeur d'ancienneté couvre une fenêtre de dix-neuf jours de dates de souscription, au pas de trente jours exactement. `date_souscription` se déduit de `anciennete_mois`, et non l'inverse.
- **Choix** :
  - `sante_compte_fin_periode` écartée par raisonnement (calculée en fin de période), la mesure ne faisant que confirmer ;
  - `commentaire_csm` laissée ouverte : écarter la colonne entière ou n'en garder que les modalités observables en cours de période, à trancher lors de la préparation ;
  - `valeur_vie_client_eur` écartée par construction, avec application symétrique de la règle au second cas d'usage ;
  - variables construites ni retenues ni rejetées : l'AUC univariée ne suffit pas à trancher, la comparaison se fera en présence des autres variables ;
  - figure des corrélations en carte divergente à échelle fixe [−1 ; 1], matrice complète plutôt que triangulaire — la redondance visuelle a été jugée moins gênante que la lecture tronquée.
- **Correction d'un constat antérieur** : les relevés ad hoc mentionnaient deux modalités de `commentaire_csm` paraphrasant la cible. La mesure en donne quatre, deux à chaque extrémité.
- **Vérification** :
  - `pytest` (56), `ruff` et `mypy` sans erreur ; quatre lignes trop longues dans le notebook corrigées après la première insertion ;
  - exécution : 0 erreur, 0 avertissement ;
  - relecture des six figures après rendu : légende de la figure 6.7 déplacée (collision avec le sommet de la distribution), borne basse du premier cinquième ramenée au minimum observé (l'étiquette affichait « -0.00 ») ;
  - deux tableaux ajoutés après relecture, les chiffres cités dans le texte n'étant visibles que sur les figures : valeurs par cinquième en 6.6, effectif des comptes au score nul en 6.7 ;
  - sommaire régénéré : 15 sections, 34 sous-sections, 49 ancres, aucun lien orphelin.
- **Commit** : non commité.
- **Questions ouvertes** :
  - pic à un mois d'ancienneté : campagne d'acquisition ou instantané pris après une vague d'inscriptions — indécidable avec ce seul fichier ;
  - arbitrage de `commentaire_csm` et construction éventuelle des trois variables candidates : à la préparation.

## 2026-09-21 — Commit des étapes E2 et E3

- **Action** : commit et publication du travail des quatre entrées précédentes, qui portent toutes la mention « non commité ».
- **Commit** : `7527777` — module `saas_churn/analysis`, `tests/test_eda.py`, notebook 6.2 à 6.8, dix figures de `reports/figures/`. Poussé sur `origin/main` avec `dc66be2` et `e099d1c`, jusque-là locaux.

## 2026-09-21 — Plan EDA, étape E3 (3/3) : notebook, partie 6.9

- **Action** : calcul des trois mesures annoncées par les marqueurs `[à quantifier]` de la section 4, sur les 5 000 comptes.
- **Fichiers** : notebook (5 cellules, sans figure — des tableaux suffisent).
- **Constats** :
  - 1 679 comptes `TPE` (33,6 %) et 162 comptes à un seul siège, ces derniers tous classés TPE (4.6.1) ;
  - k-anonymat (4.6.3) : avec secteur, pays, taille et formule, 657 combinaisons et 136 comptes uniques (2,7 %) ; en ajoutant l'ancienneté, 3 385 combinaisons et 2 508 comptes uniques (50,2 %). Le k vaut 1 dans les deux cas ;
  - 4 015 clients établis en France, Allemagne, Belgique ou Espagne, dont 1 982 hébergés hors UE (49,4 %) : 995 sur `us-e1`, 987 sur `ap-s1` (4.6.6) ;
  - répartition des datacenters quasi uniforme dans chaque pays, autour de 25 % : l'hypothèse ouverte en 4.6.6 — affectation indépendante du pays — est confirmée, et rejoint l'absence de lien avec la cible constatée en 6.5.
- **Choix** :
  - mesures faites sur les 5 000 comptes, exception annoncée en 6.1 : elles ne font pas intervenir la cible et décrivent le fichier tel qu'il sera traité en exploitation ;
  - `code_datacenter` : deux lectures laissées ouvertes (infrastructure réellement indifférente à la localisation, ou variable sans signification), sans exclusion, conformément à 4.8 ;
  - le k-anonymat est lu **avec** la part de comptes uniques : un seul compte isolé suffit à ramener le k à 1, la part mesure l'ampleur réelle.
- **Vérification** : `pytest` (56), `ruff`, `mypy` sans erreur ; exécution 0 erreur, 0 avertissement ; sommaire régénéré (15 sections, 35 sous-sections, 50 ancres, aucun orphelin). Tableau du k-anonymat repris après relecture : les entiers s'affichaient en décimaux.
- **Commit** : non commité.
- **Questions ouvertes** : les marqueurs `[à quantifier]` de 4.6.1, 4.6.3 et 4.6.6 ne sont pas encore remplacés — c'est l'objet de l'étape E4, avec le journal de bord de la section 6, le lexique et le renvoi de fin de section. Le marqueur de 4.1 attend un modèle entraîné.

## 2026-09-21 — Plan EDA, étape E4 : section 4, journal de bord, lexique, sommaire

- **Action** : report des mesures dans la section 4, rédaction du journal de bord de la section 6, complément du lexique, renvoi de fin de section, régénération du sommaire.
- **Fichiers** : notebook — cellule de la section 4, journal de bord en annexe (ancre `jdb-6`), lexique, cellule de renvoi `eda-6-renvoi`, sommaire.
- **Détail** :
  - trois marqueurs `[à quantifier]` remplacés par la mesure obtenue, formulés sans renvoi numéroté (« mesure faite lors de l'analyse exploratoire ») ; il reste deux occurrences dans la section 4, la phrase d'introduction et le marqueur de 4.1, qui attend un modèle entraîné ;
  - le point laissé ouvert du journal de bord de la section 4 est mis à jour en conséquence ;
  - journal de bord de la section 6 : sept entrées au format établi — découpage avant exploration, comblement simple des manquants, conservation des variables faiblement liées, report de l'arbitrage sur les variables construites, fuite écartée par raisonnement, commentaire de suivi laissé en suspens, risque générique assumé — plus deux points laissés ouverts ;
  - lexique : 15 termes ajoutés aux termes techniques ; le tableau a été retrié en entier, l'insertion initiale ayant placé six entrées avant `Bronze / silver / gold` et trois avant `Test A/B`.
- **Vérification** : `pytest` (56), `ruff`, `mypy` sans erreur ; sommaire 15 sections, 35 sous-sections, 50 ancres, aucun lien orphelin ; export HTML de contrôle : ancres `jdb-2` à `jdb-6` et `sec-6-9` présentes, renvoi vers `jdb-6` résolu. Aucune cellule de code modifiée, l'exécution précédente reste valide.
- **Commit** : non commité.
- **Questions ouvertes** :
  - **la section 6 doit être reprise plus tard** (demande de l'utilisateur, 2026-09-21) : clarifications et révision de certaines formulations ;
  - l'export HTML signale l'absence de texte alternatif sur les dix figures — question d'accessibilité, à traiter si le livrable est diffusé en HTML ;
  - le marqueur `[à quantifier]` de 4.1 attend l'évaluation du modèle.

## 2026-09-21 — Commit de l'étape E4

- **Action** : commit et publication des deux entrées précédentes, qui portent la mention « non commité ».
- **Commit** : `b76f35f` — notebook 6.9, marqueurs de la section 4, journal de bord `jdb-6`, lexique, sommaire. Poussé sur `origin/main`. Le plan EDA est achevé : étapes E1 à E4 réalisées.

## 2026-09-21 — Passe de cohérence, étapes P1 et P2

- **Action** : inventaire des points non résolus (consigné dans le plan), puis traitement de ceux qui ne demandent pas d'arbitrage éditorial.
- **Fichiers** : notebook — cellules `eda-6-6-texte`, `eda-6-6-categorielles` (nouvelle), `eda-6-6-lecture`, `eda-6-8-lecture`, `13ae0d54` (section 2), `927f314d` (section 3), journal de bord en annexe ; `note_valeurs_manquantes.md` déplacée dans `reports/` et complétée.
- **Promesse tenue** : 6.5 annonçait que le lien entre `plan` et `taille_entreprise` serait examiné avec les redondances, et 6.6 ne le faisait pas. Mesure ajoutée : **V de Cramér de 0,36** entre les deux, bien au-dessus du lien de chacune avec la résiliation (0,13 et 0,07) ; 55 % des TPE souscrivent Starter, 48 % des grandes entreprises souscrivent Enterprise. Aucun code nouveau, `eda.v_de_cramer` acceptait déjà un second argument.
- **Correction factuelle** : 6.8 présentait l'ancienneté comme « le lien le plus net de toute la section une fois la fuite mise de côté (AUC 0,714) ». C'est faux — `nb_integrations` atteint 0,762 en 6.4. Reformulé en « deuxième rang des variables prises isolément ».
- **Audit des promesses de la section 6** : toutes les autres annonces d'examen ultérieur renvoient à la préparation ou à l'importance des variables, sections encore à écrire. Aucune autre promesse non tenue.
- **Sections 2 et 3** : trois hypothèses tranchées depuis sont marquées comme telles, en italique et sans réécrire le texte d'origine — usage de l'échantillon (confirmé en 5.5), un enregistrement par client (confirmé en 5.4), risque à l'échéance contractuelle (vérifié et non retenu, 6.8). Même traitement pour la ligne de preuve de l'entrée 1 du journal de bord de la section 3.
- **Alternatives écartées** : réécrire les sections 2 et 3 à la lumière des résultats. Rejeté : elles ont été rédigées avant tout contact avec les données, et cette chronologie a de la valeur. On marque la résolution, on n'efface pas le raisonnement daté.
- **Vérification** : `pytest` (56), `ruff`, `mypy` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; sommaire 50 ancres, aucun orphelin.
- **Commit** : non commité.
- **Questions ouvertes** : huit propositions de clarification et de reformulation de la section 6 soumises à l'utilisateur (étape P1, second volet) ; relecture des entrées de journal de bord des sections 2 à 4 toujours en attente.

## 2026-09-21 — Passe de cohérence, étape P1 : reformulations de la section 6

- **Action** : application des huit propositions de clarification soumises à l'utilisateur, toutes validées.
- **Fichiers** : notebook — `eda-intro`, `eda-6-1-texte`, `eda-6-2-lecture`, `eda-6-4-lecture`, `eda-6-5-lecture`, `eda-6-6-texte`, `eda-6-6-candidates`, `eda-6-9-lecture`, journal de bord en annexe, sommaire.
- **Détail** :
  - l'introduction de la section omettait le découpage et l'ancienneté dans son énumération ;
  - 6.1 annonçait une exception portant sur les « effectifs par segment », alors que 6.9 compte des TPE et des comptes à un seul siège ;
  - 6.4 : « aucune n'approche 1 » vaut pour les quinze variables examinées là, pas pour toutes — 6.7 en montre une à 0,998 ;
  - 6.5 : le dégradé par taille omettait les PME (27,3 %), qui s'intercalent entre les TPE et les ETI ;
  - 6.6 : un seul terme, « variables candidates », dans le titre, le texte, le tableau et le journal de bord — « variables construites » reste réservé à la couche gold, où elles sont effectivement construites ;
  - 6.2 : déséquilibre qualifié de « modéré », formulation plus courte ;
  - 6.9 : la seconde lecture de `code_datacenter` reprend les termes de 4.6.6 — « sans lien avec la réalité métier » — plutôt que de prêter une intention à la construction du fichier.
- **Choix non appliqué, et assumé** : 6.7 garde ses deux options ouvertes sur `commentaire_csm`. L'exploration constate, la préparation décide ; annoncer la décision en 6.7 brouillerait ce partage.
- **Vérification** : exécution 0 erreur, 0 avertissement ; `pytest` (56), `ruff`, `mypy` sans erreur ; sommaire régénéré, 50 ancres, aucun orphelin.
- **Commit** : non commité.
- **Questions ouvertes** : relecture des entrées de journal de bord des sections 2 à 4, toujours en attente. L'étape P est terminée pour le reste.

## 2026-09-21 — Commit de la passe de cohérence

- **Action** : commit des trois entrées précédentes, sans publication.
- **Commit** : `9ebac71` — mesure du lien `plan` × `taille_entreprise`, correction de 6.8, hypothèses des sections 2 et 3 marquées comme résolues, huit reformulations de la section 6, note sur les valeurs manquantes déplacée dans `reports/`. Non poussé.

## 2026-09-22 — Étape G1 : `features.py`, recalculs et variables candidates

- **Action** : implémentation des transformations gold ligne à ligne et de leurs tests.
- **Fichiers** : `src/saas_churn/data/features.py` (`joindre_catalogue`, `recalculer_taux_adoption`, `ajouter_variables_construites`, constantes `COLONNES_CATALOGUE`, `VARIABLES_CONSTRUITES`, `DECIMALES_TAUX`), `tests/test_features.py` (10 tests, 66 au total).
- **Choix** :
  - **arrondi au dixième** des taux d'adoption recalculés. Les valeurs fournies le sont ; sans arrondi, les 250 lignes complétées se distingueraient des 4 750 autres à leur seule précision décimale, ce qui fabriquerait un indice artificiel ;
  - **colonnes du catalogue retirées après calcul** : déterministes à partir de `plan`, elles n'ajouteraient rien, seul l'écart entre contracté et réalisé porte une information ;
  - **valeur manquante propagée** : un ingrédient absent donne une variable candidate absente, jamais un zéro. Le comblement appartient au pipeline, ajusté sur l'entraînement seul ;
  - **calcul en flottants ordinaires** : le catalogue porte des entiers nullables, dont l'arithmétique produirait un type `Float64` inutilement particulier en sortie ;
  - **garde-fou sur la jointure** : une formule absente du catalogue, ou manquante, arrête le traitement plutôt que de produire des variables vides.
- **Alternatives écartées** : recalculer `taux_adoption_pct` dans le pipeline plutôt qu'en gold. Rejeté — la formule est exacte et ne dépend que de la ligne, rien n'est appris ; la placer dans le pipeline laisserait croire à une imputation.
- **Reporté à G2** : `construire_gold_churn` et `construire_gold_clv`, qui appellent les exclusions de `leakage.py`, pas encore écrit.
- **Vérification** :
  - `pytest` (66), `ruff`, `mypy` sans erreur ;
  - test d'**absence d'état** : chaque ligne traitée seule donne exactement le résultat obtenu dans le lot ;
  - exécution sur les 5 000 comptes : 250 taux d'adoption complétés, aucun manquant restant, écart maximal au calcul de 0,05 — la tolérance d'arrondi de la source ;
  - les AUC univariées des trois variables candidates reproduisent à l'identique celles calculées dans le notebook (0,651, 0,633, 0,606) : le module et le calcul exploratoire concordent ;
  - construction relancée deux fois : résultat identique.
- **Commit** : non commité.
- **Questions ouvertes** : aucune pour cette étape.

## 2026-09-22 — Étape G2 : `leakage.py`, exclusions par cas d'usage

- **Action** : implémentation des exclusions, des deux constructions gold et de leurs tests.
- **Fichiers** : `src/saas_churn/data/leakage.py` (`EXCLUSIONS_CHURN`, `EXCLUSIONS_CLV`, `appliquer`, `justifier`), `src/saas_churn/data/features.py` (`preparer`, `construire_gold_churn`, `construire_gold_clv`), `src/saas_churn/data/decoupage.py` (`extraire` accepte l'identifiant en index), `tests/test_leakage.py` (10 tests, 76 au total).
- **Choix** :
  - **identifiant en index, pas en colonne**. Une table gold n'expose alors que la cible et les variables explicatives : `client_id` ne peut pas être sélectionné par mégarde, et reste disponible pour rattacher un score à un compte. C'est la démonstration la plus directe de l'exclusion demandée par le cahier des charges ;
  - **un motif nommé par colonne exclue**, porté par le module et non par le texte : `justifier` produit le tableau que le notebook affichera, aucune justification n'est recopiée ;
  - **six exclusions pour chaque table**, dont trois pour fuite. `date_souscription` est écartée pour deux raisons cumulées — déductible de l'ancienneté, et une date brute ne se généralise pas au-delà de la période d'entraînement ;
  - **règle symétrique** : `valeur_vie_client_eur` hors du modèle de résiliation, `churn` hors du modèle de valeur vie client. Les deux tables partagent exactement les mêmes variables explicatives, ce qu'un test vérifie ;
  - **leurres présumés conservés**, conformément à 4.8 : un test l'exige explicitement, pour que personne ne « nettoie » ces colonnes par la suite sans la démonstration attendue.
- **Alternatives écartées** : garder `client_id` en colonne et filtrer au moment de construire les entrées du modèle. Rejeté — la table écrite sur disque porterait alors une colonne interdite, et la protection reposerait sur un appel correct plutôt que sur la structure.
- **Défaut trouvé par une vérification, puis corrigé** : le type `string` de pandas n'est pas restitué pour un **index** relu depuis parquet — la table relue différait de la table écrite. L'index est désormais posé en chaînes Python, et un test de relecture, avertissements traités en erreurs, couvre le cas. Même famille de défaut que celui rencontré sur silver, et trouvé par le même type de test.
- **Vérification** :
  - `pytest` (76), `ruff`, `mypy` sans erreur ;
  - sur les 5 000 comptes : deux tables de 27 colonnes, aucune ligne perdue, aucune colonne exclue présente, `client_id` absent des colonnes ;
  - découpage appliqué à la table gold : 4 000 / 1 000 comptes, 28,0 % de résiliations de part et d'autre, index conservé ;
  - parquet relu à l'identique ; construction relancée deux fois : résultat identique ;
  - 2 900 valeurs manquantes subsistent sur 10 colonnes — attendu, leur comblement appartient au pipeline.
- **Commit** : non commité.
- **Questions ouvertes** : aucune pour cette étape.

## 2026-09-22 — Ce qu'un nouveau jeu de données révèle (examen, sans modification)

- **Action** : vérification, à la demande, du comportement de la chaîne face à une nouvelle extraction. Trois cas éprouvés en lecture seule, hors dépôt.
- **Contexte** : la question portait d'abord sur le versionnement de la couche gold. Elle n'est pas versionnée, et ne doit pas l'être : c'est une fonction déterministe de bronze, du code et de `date_extraction`, tous versionnés — `uv.lock` compris. La règle retenue est **versionner ce qu'on ne sait pas recréer à l'identique, régénérer le reste** ; `data/decoupage.csv` en est le seul contre-exemple, parce qu'il dépend de l'algorithme de mélange de scikit-learn.
- **Constat 1 — trou identifié.** Un lot de scoring n'a ni `churn`, ni `sante_compte_fin_periode`, ni `valeur_vie_client_eur` : ces valeurs n'existent pas au moment où l'on prédit. Sur l'échantillon amputé de ces trois colonnes, `construire_silver_clients` lève `KeyError: 'valeur_vie_client_eur'`. `cleaning` parcourt des listes de colonnes fixes et `leakage.appliquer` exige la présence de toutes les colonnes à exclure : les deux supposent un extrait complet. Le défaut est invisible aujourd'hui parce que `churn_saas_echantillon.csv` porte la cible — c'est une copie de lignes du jeu complet.
- **Constat 2 — comportement voulu.** Une modalité absente du référentiel arrête la construction silver (`modalité hors référentiel`). C'est le bon comportement : une catégorie inédite est une décision humaine, pas quelque chose qu'un pipeline absorbe. À énoncer comme règle d'exploitation et comme point de surveillance.
- **Constat 3 — comportement voulu, règle à écrire.** `fixer_decoupage` refuse un jeu qui ne coïncide pas exactement avec `data/decoupage.csv` (`ne couvre pas exactement les comptes fournis`). Correct pour l'épreuve, le jeu de test ne devant pas bouger. En exploitation, il faudrait une règle explicite : un compte déjà réparti garde son côté, un compte nouveau est tiré.
- **Analyse** : aucun de ces trois points n'est un défaut de la couche gold, qui reste une fonction déterministe de ses entrées. Le mode d'échec est le bon — la chaîne s'arrête bruyamment plutôt que de produire une table silencieusement fausse.
- **Vérification** : trois essais en lecture seule, aucun fichier du dépôt modifié.
- **Commit** : sans objet, aucune modification.
- **Questions ouvertes** :
  - **élargir G4 au lot de scoring** : `churn-prepare` doit servir les deux cas et ne convertir que les colonnes présentes. À valider avant l'étape, faute de quoi le manque se découvrirait en rédigeant la section 10 ;
  - manifeste de construction à écrire par `churn-prepare` — `date_extraction`, empreintes des CSV sources, commit du code, dimensions et **empreinte de contenu** de chaque table gold (`pd.util.hash_pandas_object`, et non un hachage du fichier, dont les octets varient d'une version de pyarrow à l'autre) ;
  - règle d'affectation des nouveaux comptes au découpage : à énoncer en section 10, mise en œuvre hors périmètre ;
  - modalité inconnue : à traiter comme signal de surveillance en section 13.

## 2026-09-22 — Critère de versionnement d'un jeu dérivé, et condition de bascule

- **Action** : formalisation du critère retenu, après confrontation à la recommandation courante selon laquelle un « gold dataset » doit toujours être versionné.
- **Question** : faut-il stocker la couche gold sous git, ou suffit-il de figer ce qui la produit ?
- **Critère retenu** : **si un jeu dérivé contient une information non dérivable de ses entrées versionnées, il faut le stocker ; si c'est une fonction pure de ces entrées, il faut figer la fonction et prouver le résultat.** Versionner, c'est pouvoir retrouver *ou prouver* un état, pas nécessairement en conserver une copie.
- **Application** : notre couche gold est une fonction pure de `data/bronze/` (immuable et versionné), de `features.py`, de `leakage.py`, du paramètre `date_extraction` et de `uv.lock`. Aucune décision manuelle n'y est incorporée. Elle n'est donc pas versionnée, et n'a pas à l'être.
- **Alternatives écartées** :
  - commiter les parquet (222 Ko pour `gold/churn`) : un binaire régénéré change en entier à chaque exécution, et le fichier commité peut diverger en silence du code censé le produire — on échange une vérification contre une illusion ;
  - DVC, git-lfs, Delta Lake, Iceberg : réponses à l'échelle, disproportionnées sur 5 000 lignes. Elles ont leur place en section 11 comme éléments d'une architecture cible, pas ici. À noter que DVC lui-même ne stocke sous git qu'une empreinte : c'est le principe du manifeste, avec un stockage distant en plus.
- **Ce que la recommandation courante vise à juste titre** : les jeux **curés à la main** — annotations, corrections, sélections. Là, le fichier *est* l'information, aucun code ne le recalcule, et le versionner est obligatoire. La confusion entre jeu curé et couche calculée est ce qui fait passer une règle conditionnelle pour un absolu.
- **Limite reconnue** : tant que le manifeste de construction n'existe pas, la reproductibilité est vraie mais **non prouvée pour une exécution donnée**. C'est le seul reproche fondé, et il se lève en G4.
- **Condition de bascule, à surveiller** : le jour où la couche gold cesserait d'être une fonction pure — une valeur corrigée à la main, une table de correspondance saisie, un enrichissement externe non reproductible — elle devrait être versionnée comme donnée. Ce glissement se produit sans qu'on le remarque ; le critère ci-dessus est ce qui permet de le voir.
- **Précision technique** : « identique » s'entend au sens du **contenu**. Les octets d'un parquet peuvent varier d'une version de pyarrow à l'autre à contenu égal, d'où l'empreinte de contenu (`pd.util.hash_pandas_object`) plutôt qu'un hachage de fichier dans le manifeste.
- **Commit** : non commité.
- **Questions ouvertes** : inchangées — manifeste et lot de scoring en G4, règles d'exploitation en sections 10 et 13.

## 2026-09-22 — Élargissement de l'étape G4 au lot de scoring

- **Action** : mise à jour du fichier de plan, étape G4 et section de vérification.
- **Décision** : `churn-prepare` servira **les deux chemins** — tables d'entraînement et lot de comptes à scorer.
- **Justification** : l'enjeu n'est pas de faire passer un fichier amputé, mais que la table d'entraînement et la table de scoring portent exactement les mêmes colonnes, produites par le même code. Une divergence de variable, d'ordre ou de convention d'arrondi ferait recevoir au modèle, en exploitation, autre chose que ce sur quoi il a appris — panne classique et silencieuse.
- **Contenu ajouté à G4** : constante nommant les trois colonnes de fin de période, dont l'absence seule est tolérée ; assouplissement correspondant dans `leakage`, plus une fonction produisant la table de scoring ; argument explicite `--sortie churn|clv|scoring` ; test anti-dérive comparant les colonnes des deux sorties.
- **Alternatives écartées** :
  - détecter automatiquement le mode par l'absence de la cible — un fichier d'entraînement dont la colonne cible aurait sauté serait traité en silence comme un lot de scoring ;
  - reporter le sujet à une étape G5 au moment de la section 10 — la ligne de commande serait écrite deux fois, et le manque se découvrirait en pleine rédaction, avec la tentation de rustiner dans le notebook, contre la règle « aucune logique de transformation dans le notebook » ;
  - tolérer toute colonne absente — cela affaiblirait le garde-fou pour tous les extraits afin de servir un cas particulier.
- **Plan** : inventaire des points non résolus complété de deux lignes (lot de scoring, manifeste), état d'avancement daté, et rappel des deux règles d'exploitation à énoncer en sections 10 et 13.
- **Vérification** : sans objet, aucune modification du code ni du notebook.
- **Commit** : non commité.
- **Questions ouvertes** : le **manifeste de construction** reste non tranché ; il figure dans G4 signalé comme tel.

## 2026-09-22 — Commit des étapes G1 et G2

- **Action** : commit des étapes G1 et G2 et des entrées de journal associées, sans publication.
- **Commit** : `24feefa` — `features.py`, `leakage.py`, `decoupage.py` (identifiant accepté en index), `tests/test_features.py` et `tests/test_leakage.py` (20 tests, 76 au total). Non poussé.
- **Vérification avant commit** : `pytest` (76), `ruff`, `mypy` sans erreur.

## 2026-09-22 — Étape G3 : notebook, section 7

- **Action** : rédaction et exécution de la section 7, journal de bord `jdb-7`, lexique, sommaire.
- **Fichiers** : notebook (18 cellules ajoutées, cellule vide du gabarit retirée), journal de bord en annexe, lexique, sommaire. `data/gold/churn.parquet` et `clv.parquet` produits (non versionnés).
- **Contenu** : 7.1 justification du nettoyage déjà effectué et des trois couches, avec quatre alternatives écartées · 7.2 valeurs manquantes, décisions colonne par colonne · 7.3 variables construites et transformations d'échelle · 7.4 exclusions selon les trois motifs de 4.8 · 7.5 tables gold et contrôles.
- **Décisions notables** :
  - modalité explicite « non renseigné » pour `secteur` et `pays`, plutôt que la modalité la plus fréquente, qui gonflerait un secteur de 5 % du fichier et fausserait les segments dont 4.9 promet de suivre les écarts. Cette entorse apparente au « comblement sans indicateur » de 6.3 est argumentée dans le texte ;
  - `taille_entreprise` conservée : la retirer ne supprimerait pas l'écart, `plan` lui étant lié à 0,36, cela le rendrait seulement invisible ;
  - `commentaire_csm` écartée en entier, l'option du sous-ensemble de modalités étant consignée avec son coût assumé.
- **Promesse tenue** : 6.4 annonçait qu'une transformation logarithmique serait à envisager lors de la préparation. Traitée en 7.3 — le calcul est ligne à ligne, donc sans risque de fuite, mais il dépend de la famille de modèles et non de la donnée : il appartient au pipeline.
- **Vérification** :
  - `pytest` (76), `ruff`, `mypy` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ;
  - contrôles affichés en 7.5 : 5 000 lignes conservées, aucune colonne exclue présente dans l'une ou l'autre table, identifiant absent des variables, variables explicatives identiques entre les deux cas d'usage, 5 leurres présumés sur 5 conservés, 2 900 valeurs manquantes laissées au pipeline ;
  - les deux parquet sont relus à l'identique ;
  - sommaire régénéré : 15 sections, 40 sous-sections, 55 ancres, aucun lien orphelin ; export HTML de contrôle : ancre `jdb-7` posée et renvoi résolu ;
  - aucun renvoi numéroté vers une section non écrite dans la section 7 ni dans son journal de bord.
- **Lexique** : quatre termes ajoutés — SLA (métier), imputation, pipeline de modélisation, transformation logarithmique. Les deux tableaux ont été retriés.
- **Commit** : non commité.
- **Questions ouvertes** : utilité des trois variables construites, à trancher avec un modèle ; comblement et transformation d'échelle décidés mais non appliqués, leur mise en œuvre relevant du pipeline.

## 2026-09-22 — 7.3 : développement des transformations d'échelle

- **Action** : le traitement de la transformation logarithmique, réduit à un paragraphe, est développé en trois cellules — explication, mesure, lecture.
- **Fichiers** : notebook — `prep-7-3-lecture` (paragraphe retiré), `prep-7-3-echelle`, `prep-7-3-echelle-code`, `prep-7-3-echelle-lecture` (nouvelles).
- **Contenu ajouté** : pourquoi l'échelle pose problème à un modèle à coefficients, et pourquoi standardiser n'y change rien — un compte à cent trente fois la médiane le reste ; ce que la compression change — des écarts multiplicatifs devenus additifs ; pourquoi `log(1 + x)` et non `log(x)`, plusieurs colonnes valant zéro.
- **Mesure ajoutée** : asymétrie avant et après compression, sur les quinze variables numériques et les trois variables candidates. Calcul présenté comme exploratoire.
- **Ce que la mesure a révélé, et qui n'était pas dans le texte initial** :
  - la transformation ramène près de zéro les asymétries les plus fortes (4,73 → 0,38 ; 4,60 → 0,15 ; 3,57 → 0,31 ; 2,29 → 0,11), mais `derniere_connexion_jours` résiste (4,54 → 1,01) : une masse de comptes à zéro ne se comprime pas ;
  - **deux contre-exemples** : `taux_adoption_pct`, borné et presque symétrique, devient fortement asymétrique dans l'autre sens (−0,06 → −2,40) ; `ecart_sla_h` prend des valeurs négatives jusqu'à −23,5 h, le logarithme n'y est pas défini. Appliquée en bloc, la transformation abîmerait autant qu'elle corrige ;
  - conséquence : la restriction aux variables à minimum positif est nécessaire au calcul lui-même, sans quoi l'exécution émet des avertissements de division par zéro.
- **Trois raisons de ne pas la placer en gold**, là où le texte initial n'en donnait qu'une : elle dépend de la famille de modèles et non de la donnée — un arbre ne découpe que sur des seuils, toute transformation croissante y est sans effet ; la table gold est partagée par les deux cas d'usage et toutes les familles de modèles ; un revenu en logarithme n'est plus lisible, alors que l'explicabilité individuelle est un garde-fou retenu en 4.9.
- **Vérification** : exécution 0 erreur, 0 avertissement ; `pytest` (76) et `ruff` sans erreur ; sommaire inchangé, 55 ancres, aucun orphelin.
- **Commit** : non commité.

## 2026-09-22 — Commit de l'étape G3

- **Action** : commit et publication de la section 7 et des entrées de journal associées.
- **Commit** : `083294b` — notebook section 7 (21 cellules), journal de bord `jdb-7`, lexique, sommaire. Poussé sur `origin/main` avec `24feefa` et `23160e4`, jusque-là locaux.

## 2026-09-22 — Étape G4 : `churn-prepare`, entraînement et lot de scoring

- **Action** : chaîne complète rendue exécutable sans notebook, pour les deux usages.
- **Fichiers** : `src/saas_churn/data/preparation.py` (nouveau — `construire`, `main`), `cleaning.py` (constante `COLONNES_FIN_DE_PERIODE`, garde-fou `_a_convertir`), `leakage.py` (même assouplissement), `features.py` (`construire_lot_scoring`), `config.py` (`GOLD_LOT_SCORING`), `pyproject.toml` (`[project.scripts]` activé), `README.md`, `tests/test_preparation.py` (7 tests) et `tests/test_leakage.py` (1 test ajouté, 84 au total).
- **Choix** :
  - **un module dédié** plutôt qu'un `main()` dans `features.py`, comme le prévoyait le commentaire du `pyproject`. L'orchestration traverse chargement, nettoyage, variables et exclusions : elle ne relève d'aucun de ces modules en particulier ;
  - **l'absence tolérée est nommée**, pas générale. Seules les trois colonnes de fin de période peuvent manquer ; toute autre absence reste une anomalie du fichier et arrête le traitement. Un test vérifie chacun des deux comportements ;
  - **la cible est retirée du lot de scoring même si le fichier en porte une** — cas d'un extrait passé rejoué. Les deux situations doivent donner la même table ;
  - **argument `--sortie` explicite**, sans détection automatique : un fichier d'entraînement dont la cible aurait sauté serait sinon traité en silence comme un lot à scorer ;
  - `date_extraction` reste un paramètre obligatoire, jamais une constante.
- **Vérification** :
  - `pytest` (84), `ruff`, `mypy` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ;
  - **test anti-dérive** : les colonnes du lot à scorer sont exactement celles de la table d'entraînement moins la cible, dans le même ordre. Vérifié aussi sur les fichiers produits ;
  - la table produite par la ligne de commande est identique à celle construite par le notebook (`assert_frame_equal`) ;
  - les trois commandes exécutées sur les fichiers réels : 5 000 lignes et 27 colonnes pour les deux tables gold, 50 lignes et 26 colonnes pour le lot de scoring issu de l'échantillon privé de ses colonnes de fin de période ;
  - un fichier amputé d'une colonne ordinaire (`csat`) est bien rejeté.
- **Commit** : non commité.
- **Questions ouvertes** : le **manifeste de construction** reste à trancher — il figure dans le plan, signalé comme tel. Sans lui, la reproductibilité de la couche gold est vraie mais non prouvée pour une exécution donnée.

## 2026-09-22 — Étape G4, complément : manifeste de construction

- **Action** : `churn-prepare` inscrit désormais chaque construction dans un manifeste versionné.
- **Fichiers** : `src/saas_churn/data/manifeste.py` (nouveau), `preparation.py` (appel et option `--sans-manifeste`), `config.py` (`MANIFESTE`), `README.md`, `tests/test_manifeste.py` (7 tests) et `tests/test_preparation.py` (1 test ajouté, 92 au total). Le manifeste lui-même : `reports/manifeste_gold.json`, 3,7 Ko pour trois tables.
- **Contenu enregistré par sortie** : date d'extraction, empreinte SHA-256 de chaque fichier source, révision git du code et présence de modifications locales, nombre de lignes, liste des colonnes, empreinte du contenu de la table.
- **Choix** :
  - **aucun horodatage.** Le contenu ne change donc que si les données changent : « manifeste inchangé » signifie « tables inchangées », ce qu'une date de construction rendrait illisible en produisant un écart à chaque exécution. La date reste dans l'historique git. Un test vérifie cette propriété ;
  - **empreinte du contenu, pas du fichier** : les octets d'un parquet varient d'une version de pyarrow à l'autre à contenu égal. Un test le vérifie par aller-retour parquet. En contrepartie, l'empreinte dépend de la fonction de hachage de pandas, dont la version est figée par `uv.lock` — limite énoncée dans la docstring du module ;
  - **liste complète des colonnes** plutôt que leur seul nombre : un renommage ou une réorganisation apparaît alors dans le diff ;
  - **un fichier, une entrée par sortie**, chaque exécution remplaçant la sienne : le manifeste décrit l'état courant de `data/gold/` ;
  - option `--sans-manifeste` pour les essais, afin de ne pas salir le fichier versionné.
- **Limite assumée** : la révision enregistrée est celle qui a produit les tables, donc antérieure au commit qui contiendra le manifeste. La séquence correcte est de commiter le code, relancer la commande, puis commiter le manifeste — auquel cas `modifications_locales` vaut `false`.
- **Vérification** : `pytest` (92), `ruff`, `mypy` sans erreur ; les trois commandes exécutées sur les fichiers réels produisent trois entrées ; **manifeste identique après une seconde construction**, vérifié par comparaison de fichiers.
- **Commit** : non commité.
- **Questions ouvertes** : aucune. Le plan de normalisation est achevé.

## 2026-09-22 — Commit de l'étape G4

- **Action** : commit du code, puis régénération du manifeste sur un arbre propre, puis commit du manifeste — la séquence que le dispositif impose.
- **Commits** : `5ad6da2` (chaîne autonome, lot de scoring, manifeste) et le présent commit du manifeste. Le manifeste publié porte `modifications_locales: false` et la révision `5ad6da2`, celle qui a effectivement produit les tables.
- **Vérification avant commit** : `pytest` (92), `ruff`, `mypy` sans erreur ; trois commandes exécutées sur les fichiers réels.

## 2026-09-22 — Relecture des entrées de journal de bord des sections 2 à 4

- **Action** : relecture par l'utilisateur des entrées `jdb-2` à `jdb-4`, en attente depuis le 2026-09-15.
- **Résultat** : validées sans modification. La question ouverte est close.
- **Constat relevé au passage** : 4.3 annonce que `retards_paiement_12m` « permettra d'examiner plus tard si une partie du churn observé » est involontaire. Rien ne l'examine à ce jour — seconde promesse du notebook restée sans suite, après celle de 6.5 traitée le 2026-09-21. À trancher : l'examiner lors de la mesure des impacts, ou retirer l'annonce de 4.3.
- **Commit** : non commité.

## 2026-09-22 — Encodage des variables catégorielles, et dictionnaire des données

- **Action** : comblement des deux manques relevés en faisant le point sur la préparation.
- **Manque 1 — l'encodage n'était évoqué nulle part.** La section 7 traitait une transformation dépendante du modèle, la compression logarithmique, et passait l'autre sous silence. Une partie **7.4 « Transformations laissées au pipeline »** regroupe désormais les deux ; les anciennes 7.4 et 7.5 deviennent 7.5 et 7.6, et le journal de bord est renuméroté en conséquence.
- **Contenu ajouté** : les trois familles d'encodage et ce que chacune coûte ; le comptage des modalités — **42 colonnes pour 8 variables**, donc un encodage disjonctif abordable ; et la mise en garde sur l'**encodage par la cible**, qui remplace une modalité par une statistique calculée sur `churn` et ferait entrer la cible dans les variables explicatives. Choix retenu, à confirmer par la comparaison des modèles : disjonctif par défaut, ordinal envisageable pour `plan` seul, pas d'encodage par la cible.
- **Redondance supprimée** : les raisons de ne pas inscrire ces transformations en gold étaient énoncées deux fois. Les deux raisons communes ouvrent maintenant 7.4 ; la lecture de l'échelle ne garde que celle qui lui est propre, la lisibilité d'un revenu en logarithme.
- **Manque 2 — le dictionnaire des données ne décrivait que bronze.** `reports/dictionnaire_donnees.md` gagne une partie « Couche gold » : dimensions, répartition des colonnes (24 des 29 variables d'origine, cible comprise, plus 3 construites, moins 5 exclues ou passées en index), définition et manquants des trois variables construites, et renvoi à `leakage.py` pour les motifs d'exclusion, qui ne sont pas recopiés.
- **Vérification** : `pytest` (92), `ruff`, `mypy` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; sommaire 41 sous-sections, 56 ancres, aucun orphelin ; comptes de colonnes vérifiés sur la table produite plutôt qu'estimés — une première rédaction annonçait 23 reprises au lieu de 24.
- **Commit** : non commité.
- **Questions ouvertes** : les trois arbitrages restants — axes éthiques 4.3 à 4.5, churn involontaire annoncé en 4.3, texte alternatif des figures.

## 2026-09-22 — Dictionnaire gold par variable, et illustration de l'encodage

- **Action** : reprise de la partie « couche gold » du dictionnaire et ajout d'une illustration chiffrée de l'encodage, à la suite de trois remarques de l'utilisateur.
- **Remarque 1 — tableaux mal construits.** Les tableaux ajoutés la veille n'étaient pas alignés, contrairement au reste du document. Ils sont régénérés avec des colonnes de largeur constante.
- **Remarque 2 — pas de dictionnaire pour gold.** Le texte décrivait la couche en agrégat sans lister les variables : ce n'était pas un dictionnaire. Une table **par variable** le remplace — 27 lignes, plus celle qui distingue `clv` —, avec type, origine (silver, complétée, construite, cible) et nombre de manquants. Elle est **générée depuis la table produite**, donc sans risque d'écart avec la réalité. S'y ajoutent une table des variables construites et une table des colonnes retirées avec leur motif résumé, les motifs complets restant dans `leakage.py`.
- **Remarque 3 — l'encodage n'était pas compréhensible.** Le texte donnait des principes sans jamais montrer un résultat. Une illustration est ajoutée : un compte de chaque formule, avec la même variable `plan` encodée des trois façons côte à côte. Le paragraphe suivant dit ce que chacune **affirme** au modèle, et la mise en garde renvoie désormais à la colonne visible — « par la cible » ne contient rien d'autre que du `churn` recopié modalité par modalité.
- **Vérification** : `pytest` (92), `ruff` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; sommaire 56 ancres, aucun orphelin ; table du dictionnaire produite à partir de `data/gold/churn.parquet`, non saisie à la main.
- **Commit** : non commité.

## 2026-09-22 — Précautions liées à l'encodage disjonctif

- **Action** : complément de 7.4, à la suite d'une objection de l'utilisateur — l'encodage disjonctif ne fait-il pas disparaître de l'information, la plupart des cases valant zéro ?
- **Réponse, et ce qu'elle change dans le texte** : non, l'information est dans la colonne qui porte le 1, et les zéros éteignent les autres modalités pour ne laisser passer que le coefficient de la bonne. Une phrase le dit désormais explicitement, là où le texte laissait la question ouverte.
- **Deux précautions ajoutées** :
  - **colinéarité parfaite** — les colonnes d'une même variable somment à 1, donc avec une constante les coefficients ne sont plus identifiables. On retire une modalité de référence, ou l'on régularise ;
  - **dilution de l'importance** — et celle-ci engage une promesse du notebook. 4.8 prévoit de démontrer les leurres par l'importance des variables ; `secteur` éclatée en huit colonnes verrait son importance répartie entre elles et paraîtrait négligeable pour une raison purement technique. Les colonnes devront être **regroupées par variable d'origine** au moment d'interpréter, sans quoi l'encodage fausserait la démonstration qu'il sert. Point à ne pas oublier au moment de l'explicabilité.
- **Deux risques écartés, mesure à l'appui** : la plus petite modalité compte 200 comptes, donc pas de colonne presque constante — le tableau des modalités affiche désormais cette valeur plutôt que de laisser l'affirmation sans preuve. Et une modalité inconnue ne peut pas atteindre l'encodeur, la construction silver s'arrêtant avant.
- **Vérification** : `pytest` (92), `ruff` sans erreur ; exécution 0 erreur, 0 avertissement ; sommaire 56 ancres, aucun orphelin.
- **Commit** : non commité.

## 2026-09-22 — Comment regrouper les variables au moment de l'explicabilité

Note préparatoire, à reprendre lors de l'analyse d'importance des variables. Deux questions de regroupement se posent, et elles n'ont pas la même réponse.

### 1. Regroupement technique : colonnes disjonctives vers leur variable d'origine

- **Méthode retenue : l'éviter.** L'importance par permutation s'applique à un estimateur, et un pipeline en est un. Lancée sur le **pipeline complet** avec la table gold telle quelle, elle permute la colonne brute — `secteur` — que le pipeline ré-encode ensuite. On obtient une importance **par variable d'origine, par construction**, sans regroupement.
- Le regroupement redevient nécessaire pour les importances internes du modèle : coefficients d'une régression, `feature_importances_` d'un arbre, valeurs SHAP, toutes postérieures à l'encodage. Les valeurs SHAP étant additives, la somme sur un groupe est légitime.
- **Ne pas découper les noms de colonnes**, vérifié sur nos données le 2026-09-22 : `plan_Starter` se découpe bien, mais `jour_souscription_lundi` donne `jour` / `souscription_lundi` et `code_datacenter_eu-w1` donne `code` / `datacenter_eu-w1`. Deux de nos huit variables catégorielles portent un `_` dans leur nom.
- **Source fiable : l'encodeur.** `OneHotEncoder.categories_` donne, dans l'ordre des colonnes d'entrée, les modalités de chacune — mesuré `[4, 7, 4]` sur `plan`, `jour_souscription`, `code_datacenter`. Les groupes se construisent **par position**, en découpant la sortie selon ces longueurs.

### 2. Regroupement de fond : variables qui se partagent le mérite

- L'importance par permutation **sous-estime les variables corrélées** : permuter `connexions_30j` ne fait presque rien baisser, le modèle retrouvant l'information dans `heures_usage_30j`. Les deux paraissent négligeables alors qu'elles portent un signal essentiel.
- Les blocs sont déjà mesurés en 6.6 : usage (`connexions_30j`, `heures_usage_30j`, `taux_adoption_pct` — 0,95, 0,88, 0,84) ; taille du déploiement (`sieges_souscrits`, `utilisateurs_actifs`, `revenu_mensuel_recurrent_eur` — 0,95, 0,81) ; formule souscrite (`plan` et `taille_entreprise`, V de Cramér 0,36).
- **Faire les deux mesures** : permutation colonne par colonne pour le détail, permutation du bloc entier pour trancher — la seconde mesure ce que coûte la perte de l'information, non celle d'une colonne remplaçable.

### Conséquence pour la démonstration promise en 4.8

Conclure qu'une variable est un leurre à partir d'une importance individuelle suppose de pouvoir affirmer que sa faiblesse ne vient **ni de la fragmentation par l'encodage, ni du partage avec une variable corrélée**. Les cinq leurres présumés sont confortables de ce point de vue — `couleur_theme_interface`, `groupe_experimentation`, `code_datacenter` et `pays` n'appartiennent à aucun bloc corrélé, et 6.9 a montré que le datacenter est réparti indépendamment du pays. La démonstration devrait donc être propre, mais c'est une vérification à faire, pas une évidence.

- **Commit** : non commité.

## 2026-09-22 — Encodage : la voie native pour les modèles à base d'arbres

- **Action** : la conclusion de 7.4 annonçait un encodage disjonctif par défaut. Elle est reprise et structurée **par famille de modèles**.
- **Déclencheur** : comparaison avec un projet antérieur dont la fiche de modèle justifiait de ne pas mettre à l'échelle — « inutile pour un modèle à base d'arbres » — puis appliquait un encodage disjonctif, qui est le réglage par défaut des modèles *linéaires*. Le raisonnement y était asymétrique : si les arbres se moquent de l'échelle, la question de l'encodage mérite le même examen.
- **Ce qui a été vérifié plutôt que supposé** : XGBoost 3.3.0, déjà présent dans les dépendances du projet, accepte une colonne catégorielle sans encodage, `enable_categorical` valant `True` par défaut ; un entraînement direct sur une telle colonne a été exécuté avec succès. `HistGradientBoostingClassifier` de scikit-learn offre le même mécanisme.
- **Conclusion réécrite** : disjonctif pour un modèle linéaire ; **aucun encodage** pour un modèle à base d'arbres, les bibliothèques récentes cherchant à chaque coupure la meilleure partition des modalités — le disjonctif leur ferait consommer de la profondeur et fragmenterait l'importance des variables ; pas d'encodage par la cible dans les deux cas. `plan` reste le seul candidat à un encodage ordinal, au prix d'une hypothèse de monotonie en son prix.
- **Conséquence pour la note du jour sur le regroupement des variables** : sans colonnes indicatrices, il n'y a rien à regrouper pour lire l'importance d'un modèle à base d'arbres. Le regroupement technique ne concerne que la ligne de base linéaire ; le regroupement par bloc corrélé, lui, reste nécessaire dans les deux cas.
- **Note d'implémentation** : les colonnes gold sont en type chaîne ; une conversion en type catégoriel sera nécessaire, ligne à ligne et sans enjeu de fuite.
- **Divergences relevées avec le projet antérieur, sans jugement** : `handle_unknown='ignore'` rabat silencieusement une modalité inconnue sur la référence, là où notre chaîne s'arrête en amont ; et l'imputation par la modalité la plus fréquente, là où nous avons retenu une modalité explicite — notre raison étant l'engagement de 4.9 sur le suivi des écarts entre segments, que 250 secteurs réattribués fausseraient.
- **Vérification** : `ruff` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; sommaire 56 ancres, aucun orphelin.
- **Commit** : non commité.

## 2026-09-22 — Levée d'une ambiguïté sur le mot « catégoriel »

- **Signalé par l'utilisateur** : le dictionnaire affiche « catégoriel » pour huit colonnes de gold, alors que 7.4 venait d'annoncer qu'une « conversion en type catégoriel » serait nécessaire. Contradiction apparente.
- **Constat** : aucune modification des données. Le mot était employé dans deux sens — la **nature métier** de la variable dans le dictionnaire, le **type de stockage `category` de pandas** dans ma phrase de 7.4. Vérifié : les huit colonnes sont en `string[python]`, aucune n'est au dtype `category`.
- **Correction** : 7.4 nomme désormais explicitement le type de stockage `category` attendu par les bibliothèques de gradient boosting, et distingue le stockage actuel (`string`). Les notes de lecture du dictionnaire précisent que « catégoriel » y qualifie une variable dont les valeurs sont des modalités, quel que soit son stockage, et rappellent le dtype réel.
- **Leçon** : le même mot désignait deux niveaux différents, dans deux documents lus ensemble. L'ambiguïté était invisible à l'écriture et immédiate à la lecture.
- **Vérification** : `ruff` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; dtypes relevés sur la table produite.
- **Commit** : non commité.

## 2026-09-22 — Commit de la partie 7.4 et du dictionnaire gold

- **Action** : commit des sept entrées précédentes, sans publication.
- **Commit** : `9eaffba` — partie 7.4 « Transformations laissées au pipeline » (échelle et encodage), renumérotation de 7.5 et 7.6, journal de bord renuméroté, dictionnaire des données complété de la couche gold, levée de l'ambiguïté sur « catégoriel ». Non poussé.
- **Vérification avant commit** : `pytest` (92), `ruff`, `mypy` sans erreur.

## 2026-09-22 — 7.4 : où atterrissent les transformations

- **Signalé par l'utilisateur** : la couche gold sera-t-elle modifiée selon le modèle cible, puisque l'encodage en dépend ?
- **Constat** : non, et le notebook ne le disait pas. Il indiquait où ces transformations **ne vont pas** — pas en gold — sans jamais dire ce qu'elles produisent ni où cela atterrit. Deuxième formulation de cette partie à laisser un doute, après celle sur le mot « catégoriel ».
- **Ajout en ouverture de 7.4** : un schéma de la chaîne — un seul fichier gold de 27 colonnes, deux pipelines qui en dérivent, l'un produisant une matrice de 60 colonnes (18 numériques et 42 indicatrices), l'autre de 26. Les deux matrices sont des **intermédiaires de calcul** : elles naissent à l'ajustement, vivent en mémoire et disparaissent. Ce qui est conservé, c'est le modèle et son pipeline ajusté, sérialisés ensemble — ce qui garantit qu'un lot à scorer subira les mêmes transformations.
- **Seconde raison explicitée** : l'encodage disjonctif ne dépend pas seulement du modèle, il **s'apprend** — l'encodeur retient la liste des modalités rencontrées à l'ajustement, laquelle fixe le nombre et l'ordre des colonnes. Ajusté sur les 5 000 comptes, il verrait des modalités propres au jeu d'évaluation. Effet marginal ici, référentiel fixe, mais la règle de 7.1 ne souffre pas d'exception.
- **Chiffres vérifiés** avant rédaction sur la table produite : 26 variables explicatives dont 8 catégorielles, 42 indicatrices, donc 60 colonnes après encodage disjonctif.
- **Vérification** : `pytest` (92), `ruff` sans erreur ; exécution du notebook 0 erreur, 0 avertissement ; sommaire 56 ancres, aucun orphelin.
- **Commit** : non commité.

## 2026-09-23 — Commit et publication du schéma de chaîne

- **Action** : commit de l'entrée précédente et publication.
- **Commit** : `ff05989` — schéma de chaîne en 7.4 et seconde raison d'écarter l'encodage de la couche gold. Poussé sur `origin/main` avec `9eaffba` et `54aac67`, jusque-là locaux.
- **Vérification avant commit** : `pytest` (92), `ruff`, `mypy` sans erreur.

---

*Fin de la phase de normalisation (bronze / silver / gold, sections 5 à 7). La suite du projet —*
*section 8 et au-delà, choix et entraînement des modèles — est consignée dans*
*[`02_journal_modelisation.md`](02_journal_modelisation.md).*
