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
