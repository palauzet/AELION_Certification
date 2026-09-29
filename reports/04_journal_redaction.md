# Journal de rédaction

> Suivi chronologique des actions et des choix qui ne relèvent pas de l'exploitation 

## 2026-09-27 — Arbitrages de l'utilisateur avant la fin du notebook (hors exploitation)

- **Axes éthiques 4.3, 4.4 et 4.5 : conservés tous les trois.** 4.3 et 4.5 sont repris par les sections 8 à 13 ; 4.4 n'est cité nulle part ailleurs, mais le retirer imposerait une renumérotation jusqu'en 4.10 pour un gain faible.
- **Capacité de 20 % et ratio de coût : laissés comme hypothèses**, faute de métier réel pour les valider ; leur validation devient la première recommandation de la conclusion.
- **Conclusion (section 14)** : courte, synthèse et recommandations classées, sans chiffre nouveau, avec un tableau « compétence C1 à C9 → où la trouver ».
- **Annexes (section 15)** : versions et paramètres générés par du code ; un index des modules du package (rôle, fonctions principales, où elles servent), sans reproduire le code source.
- **Page de garde (section 0)** : version « 1.0 » au rendu, tag git `v1.0` sur le commit final ; nom, dates de rendu et de soutenance à fournir par l'utilisateur.
- **Support de présentation** : un deck en artefact téléchargeable en PPTX ou PDF si ce type est disponible, sinon un `.pptx` ; environ 15 diapositives, construit après le gel du notebook en version 1.0.
- **Commit** : `c0bd3df`.

## 2026-09-27 — Arbitrages, second tour (hors exploitation)

- **Churn involontaire (4.3)** : l'annonce de 4.3 se referme sur la mesure de 12.6, au format des autres marqueurs (« Mesure faite lors de la mesure des impacts (12.6) : … ») : les résiliations manquées portent moins souvent un retard de paiement (49,7 %) que les captées (70,2 %) ; la question reste ouverte, les données ne distinguant pas les deux formes de résiliation. Texte seul, aucune réexécution.
- **Décidé pour la suite** : résumé exécutif (section 1) = la sous-partie « Contexte » existante et les quatre rubriques du guide (objectif, approche, résultats clés, limites), en un écran, rédigé après la section 14 ; gel final = une exécution complète, puis une exécution depuis un clone neuf du dépôt, commit et tag `v1.0`.
- **En attente de l'utilisateur** : nom et prénom, date de rendu, date de soutenance (page de garde).
- **Vérification** : `nbformat.validate` ; sommaire inchangé, aucun orphelin ; `ruff` sans erreur ; seule la cellule `f18646f6` du notebook change.
- **Commit** : `c0bd3df`.

## 2026-09-27 — Section 14 : conclusion

- **Plan** : du 2026-09-27, décisions revues et validées par le rédacteur, appliqué dans la même session. Cellules markdown uniquement, aucun code, aucune exécution, aucun chiffre nouveau.
- **Notebook** : 14.1 (le besoin de 2 et ce qui y répond, tableau ligne à ligne), 14.2 (ce qui est établi, cinq points avec leurs chiffres repris ; ce qui ne l'est pas), 14.3 (sept recommandations classées, métier, données, exploitation, avec qui et quand ; la validation de la capacité et du ratio de coût en premier), 14.4 (tableau C1 à C9 : attendu de la grille recopié de `PROJECT.md`, sous-parties, preuve principale), puis le mot de la fin. Cellules `mod-14-*`, insérées après le titre de la section.
- **Un écart au plan** : le plan situait l'exclusion de la fuite en 7.4 ; elle est en 7.5 (« Exclusions par cas d'usage »), et c'est 7.5 qui est citée.
- **Vérification** : `nbformat.validate` (325 cellules) ; sommaire (96 sous-sections, 111 ancres, aucun orphelin) ; `ruff` sans erreur ; comparaison contre `HEAD` : seule `toc-sommaire` change parmi les 320 cellules existantes, aucune sortie de code ; chaque chiffre de 14 retrouvé dans une sortie ou un texte antérieur ; les neuf attendus identiques à la grille ; chaque sous-partie citée présente au sommaire ; aucun `☐`. Aucun terme nouveau au lexique. Aucun fichier de code touché, donc tests non relancés.
- **Commit** : `b831273`.

## 2026-09-27 — Section 1 : résumé exécutif

- **Plan** : du 2026-09-27, décisions revues et validées par le rédacteur. Cellules markdown uniquement, aucun chiffre nouveau, aucune exécution.
- **Notebook** : Contexte et Objectifs inchangés (arbitrage de l'utilisateur) ; seule la ligne provisoire « À rédiger… » est retirée de `ac18b70b`. La cellule de code vide qui suivait est remplacée par trois rubriques : **Approche** (cinq points, dans l'ordre du notebook), **Résultats clés** (tableau technique / métier, chiffres repris de 9.9 et 12), **Limites** (cinq points, avec la nuance « risque générique, non une probabilité à l'échéance » de 6.8, plutôt qu'une correction de Contexte), puis un renvoi aux recommandations de 14.3.
- **Longueur** : la première version faisait 45 lignes de source, au-delà de la cible ; « Approche » a été resserrée à 41 lignes, soit environ 29 lignes de contenu hors ancres et titres.
- **Vérification** : `nbformat.validate` (327 cellules) ; sommaire (99 sous-sections, 114 ancres, aucun orphelin ; Approche, Résultats clés et Limites sous la section 1) ; `ruff` sans erreur ; comparaison contre `HEAD` : seules `toc-sommaire` et `ac18b70b` changent (une ligne retirée), aucune sortie de code ; chaque chiffre retrouvé dans une sortie ou un texte antérieur ; chaque sous-partie citée existe.
- **Commit** : `1a1bff9`.

## 2026-09-27 — Section 0 : page de garde

- **Plan** : court, rédigé et appliqué dans la même demande (« prépare et exécute »).
- **Notebook** : cellule `7f78953a` seule. Titre, certification et « ALAUZET, Patrick » inchangés (écrits par l'utilisateur). « Date » devient « Date de rendu », **laissée vide** à la demande de l'utilisateur ; ajout de la date de soutenance (12/10/2026) ; version « 1.0 » ; environnement d'exécution en une phrase de faits (Python 3.13 d'après les métadonnées, noyau « Python (saas-churn) », `uv.lock` et `uv sync`, processeur seul, une dizaine de minutes pour une exécution complète, Windows 11 sur le poste et Linux dans l'image Docker, versions exactes renvoyées aux annexes, étape suivante).
- **Vérification** : `nbformat.validate` (327 cellules) ; sommaire inchangé, aucun orphelin ; `ruff` sans erreur ; comparaison contre `HEAD` : seule `7f78953a` change, aucune sortie de code.
- **Commit** : `324d78d`.

## 2026-09-27 — Relecture de vulgarisation (sections 1 à 14 et lexique)

- **Principe** : des textes compréhensibles par un lecteur venu du métier, sans perdre leur intérêt technique. Méthode : termes techniques gardés et expliqués ; un « En bref » sous le titre des sections 2 à 13 ; dans chaque lecture, quand possible, la conclusion en langage courant, puis les chiffres et le détail technique dans un paragraphe « Sous le capot » 
- **Lexique** : définitions reprises pour se lire sans prérequis, 15 termes ajoutés.
- **Contrôle** : un script compare chaque cellule réécrite à sa version précédente (code identique, aucun chiffre ni renvoi perdu ou ajouté sans raison, titres et ancres inchangés), plus `nbformat.validate`, le sommaire et `ruff`. Phrases du texte courant nettement raccourcies (phrases de plus de 30 mots presque toutes supprimées).
- **Commits** : `1c8d5b0` (lot 1), `4f55590` (lots 2 à 7).

## 2026-09-27 — Section 15 : annexes générées par le code

- **Arbitrage** (2026-09-27) : versions et paramètres générés par du code ; index des modules du package, sans leur code source. Le journal de bord et le lexique restent en fin de section, inchangés hors une entrée du lexique.
- **Code** : nouveau module `src/saas_churn/annexes.py` — `environnement`, `dependances` (lues dans `pyproject.toml`, versions installées par `importlib.metadata`), `paquets_verrouilles` (`uv.lock`), `comparer_a_la_fiche` (versions de la fiche des modèles face à celles en cours), `parametres` (liste choisie de 25 paramètres, `annexes.PARAMETRES`, valeurs lues dans le code, sous-partie de chacun vérifiée dans le notebook), `index_des_modules`, `index_des_fonctions` (fonctions et classes publiques définies dans chaque module, rôle = première ligne de la docstring), `commandes`. Tests : `tests/test_annexes.py` (10 tests), dont un qui interdit toute fonction publique sans docstring.
- **Documentation du package mise à jour pour l'index** : neuf fonctions publiques sans docstring en ont reçu une (`cycle.chemin_rapport`, `chemin_liste`, `chemin_lot`, `lire_rapport` ; `metriques.enregistrer_requete` ; `model.lire_fiche`, `charger_tous` ; `planificateur.boucle` ; `presentation.charger_liste`). Docstrings périmées corrigées : sous-packages `data`, `ml` et `serving` (modules manquants dans leurs listes), première ligne de `ml/tuning.py` (« pas encore l'optimisation », alors que le réglage approfondi de 9.2 y passe). Aucune ligne de code exécutable modifiée.
- **Notebook** : titre de la section 15 complété d'une présentation ; sous-parties 15.1 Environnement et versions, 15.2 Dépendances, 15.3 Paramètres, 15.4 Commandes et index des modules (ancres `sec-15-1` à `sec-15-4`), chacune avec texte, code et lecture ; page de garde : « données en annexe (15.1, 15.2) » ; lexique : entrée « Docstring ».
- **Exécution** : seules les cinq cellules de code de la section 15 ont été exécutées (nbclient, noyau `saas-churn`, dans un notebook temporaire précédé des réglages d'affichage de la première cellule), leurs sorties reportées dans le notebook avec les numéros d'exécution 123 à 127. Aucune autre sortie ne change ; l'exécution complète est celle du gel. Sorties : versions identiques à la fiche (Python 3.13.14, scikit-learn 1.9.0, numpy 2.4.6, pandas 2.3.3, joblib 1.5.3) ; 19 dépendances d'exécution et 7 de développement, aucune absente ; 212 paquets verrouillés ; 196 fonctions et classes publiques dans 24 modules, aucune sans docstring ; 30 modules indexés.
- **Constat à arbitrer au gel** : la fiche des modèles porte la révision `e3c8602` avec `modifications_locales: true` (modèles ajustés pendant l'écriture de la section 10, avant le commit de son code, `b04a4fe`). La lecture de 15.1 le dit, et rappelle que l'identité du modèle servi est prouvée par 10.2 (écarts nuls), non par la révision. Relancer `churn-train --etape final` sur un dépôt propre donnerait une fiche sans modification locale, mais c'est un entraînement (accord requis) et l'empreinte du fichier pourrait changer, alors que 10.2, 10.5 et 11.4 citent `09f193df703d`.
- **Vérification** : `uv run pytest` 303 tests passés ; `ruff` (notebook compris) et `mypy` sans erreur ; `nbformat.validate` ; sommaire régénéré, 118 ancres, aucun orphelin ; comparaison cellule à cellule : seules la page de garde, le sommaire, le titre de la section 15, les 13 cellules nouvelles et le lexique changent.
- **Commit** : `4f55590`.

## 2026-09-29 — Journal de rédaction séparé du journal d'exploitation

- **Principe** : retirer du journal d'exploitation les entrées qui ne concernent pas l'exploitation, puis les reporter dans un journal à part.
- **Action** : `03_journal_exploitation.md` ne garde que les sections 10, 11 et 13, et, des deux entrées d'arbitrage, leur partie exploitation (conflit du cycle en 11.4, README de la section 11). Les autres entrées sont reprises ici, texte inchangé, y compris les deux dernières, jamais commitées (retrait des cellules vides, reformulation du principe des règles). L'introduction de `03` renvoie à ce journal.
- **Commit** : `b78a824`.

## 2026-09-29 — Lexique : tableau technique scindé

- **Constat** : le tableau des termes techniques (125 entrées) est illisible ; le scinder. Plan du 2026-09-29, décisions revues et validées par le rédacteur : quatre tableaux techniques plus un « Divers », et des titres `####` qui entrent au sommaire.
- **Notebook** (cellule `5884700a` seule) : six tableaux, chacun sous un titre `####` suivi d'une phrase de présentation : Termes métier (13), Analyse statistique (22), Construction du modèle (51), Exploitation et suivi du modèle (32), Divers (20 : outils, formats, organisation du projet), Termes réglementaires (17). Les étiquettes en gras « **Termes …** — … » des anciens tableaux deviennent ces titres. Introduction du lexique mise à jour. Aucune définition modifiée, aucun terme ajouté ni retiré.
- **Outil** : `tools/generer_sommaire.py` liste désormais les titres `####` des sous-sections nommées dans `DETAILLEES` (le seul lexique), au troisième niveau du sommaire, avec des ancres `sec-15-lexique-…`. Les autres `####` du notebook restent hors sommaire, comme avant.
- **Vérification** : les 155 entrées du lexique identiques, ligne à ligne, avant et après ; chaque tableau trié ; seules `5884700a` et `toc-sommaire` changent ; sommaire régénéré deux fois à l'identique (124 ancres, aucun orphelin, 6 entrées de détail) ; `nbformat.validate`, `ruff` (notebook compris), `mypy` sans erreur.
- **Commit** : `b78a824`.

## 2026-09-29 — Notebook : passe de correction orthographique

- **Action** : relecture sans modification du code, correction orthographique, corrections mineure de style et de présentation
- **Vérification** (`verif_vulga.py`, `HEAD` contre le notebook retouché) : aucun chiffre perdu ni ajouté, aucun renvoi numéroté perdu, titres et ancres inchangés.
- **Commit** : `b78a824`.
