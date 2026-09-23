# Journal de modélisation

> Suivi chronologique des actions et des choix à partir de la section 8 (choix du modèle et
> démarche scientifique, C4) — comparaison des familles, réglage, entraînement, mise en
> exploitation. Même discipline que le journal précédent : une entrée par étape, écrite à la fin
> de l'étape et avant tout commit ; les échecs de vérification sont consignés tels quels.
>
> Ce fichier prend la suite de
> [`01_journal_normalisation.md`](01_journal_normalisation.md), qui couvre la construction des
> couches bronze / silver / gold (sections 5 à 7) et s'arrête au commit `ff05989`. Le journal de
> bord du notebook (annexe 15) reprend uniquement les décisions sur les données, sous forme
> argumentée.

## 2026-09-23 — Plan de la section 8, relu et corrigé

- **Action** : plan initial de la section 8 [C4] soumis à relecture. Manquait : l'outillage déjà promis par le dépôt (MLflow, Optuna, SHAP, déclarés en configuration ou en dépendances mais jamais utilisés) et toute dimension environnementale, absente des neuf axes de la section 4.
- **Choix** : plan révisé — MLflow et la mesure d'empreinte (CodeCarbon) entrent dès la section 8 (le suivi et l'énergie ne se rattrapent pas après coup) ; Optuna entre à budget égal et faible par famille, pour comparer des familles réglées plutôt que des réglages par défaut ; SHAP et l'importance par permutation restent après la section 8, qui compare trois candidats à égalité, pas un modèle retenu.
- **Alternatives écartées** : différer MLflow au réglage (rejeté — dizaine de configurations dès la comparaison, pas « une poignée ») ; comparer aux réglages par défaut (rejeté — les défauts ne sont pas neutres entre familles) ; laisser l'empreinte hors périmètre (rejeté — dimension sociétale entière non couverte par C2).
- **Étape ajoutée en tête du plan** : C1, un axe 4.6 « Empreinte environnementale » dans la section 4, avant l'infrastructure de modélisation.
- **Commit** : non commité (le fichier de plan n'est pas versionné dans ce dépôt).

## 2026-09-23 — Étape C1 : axe « Empreinte environnementale »

- **Action** : insertion d'un nouvel axe 4.6 dans la section 4 du notebook, entre 4.5 (expérimentation) et l'ancien 4.6 (RGPD) — renumérotation en cascade de 4.6-4.9 vers 4.7-4.10, dans tout le notebook.
- **Fichiers** : `notebooks/churn_saas_certification.ipynb` (cellule `f18646f6` et cellules `eda-6-9-*`, `prep-7-*`, `journal-de-bord` pour les renvois croisés), `tools/generer_sommaire.py` exécuté pour régénérer ancres et sommaire.
- **Choix** : script de renumérotation par cascade décroissante (`4.9→4.10`, `4.8→4.9`, `4.7→4.8`, `4.6→4.7`), assertion préalable sur le nombre total de renvois attendu (52, compté par grep avant modification), assertion finale sur l'absence de « 4.6 » résiduel avant d'occuper ce numéro. Contenu du nouvel axe : ce que le système consomme réellement (entraînement, pas le scoring périodique posé en 2.1), pourquoi le mesurer malgré un ordre de grandeur modeste, la frugalité comme critère de départage entre modèles à résultats équivalents, la limite de la mesure sur poste de travail (estimation matérielle, pas un relevé), le hors-périmètre explicite (hébergement, stockage).
- **Décision déléguée** : cinquième garde-fou « frugalité » proposé en 4.10 — tranché par un agent Opus (non, pas de même nature que les quatre engagements de gouvernance existants, et 4.6 renvoie déjà correctement à 4.7.7 sans avoir besoin d'un garde-fou dédié). Non ajouté.
- **Vérification** : `nbformat.validate` OK (141 cellules) ; `uv run python tools/generer_sommaire.py` → 15 sections, 42 sous-sections, 57 ancres, 57 liens, aucun orphelin ; renvois croisés vérifiés cellule par cellule après renumérotation ; `pytest` (92), `ruff` sans erreur.
- **Commit** : `e4330db`.

## 2026-09-23 — Étape M1 : `ml/pipelines.py`

- **Action** : trois fabriques de pipelines scikit-learn non ajustés (`pipeline_lineaire`, `pipeline_foret`, `pipeline_boosting`), traduisant en code les décisions de 7.2 (comblement) et 7.4 (échelle, encodage). `colonnes_par_type` sépare numériques et catégorielles d'après le dtype de la table reçue, pas d'après une liste recopiée.
- **Fichiers** : `src/saas_churn/ml/pipelines.py`, `tests/test_pipelines.py` (14 tests, sur un extrait réel de `gold/churn.parquet` — dtypes fidèles, `string` et `Int64` compris).
- **Décision déléguée** : seuil de sélection des variables à compresser en logarithme (`COLONNES_ECHELLE_LOG`) — tranché par un agent Opus à partir du tableau d'asymétrie recalculé (avant/après log1p, 18 colonnes). Seuil retenu : asymétrie avant transformation supérieure à 2, qui isole exactement les cinq variables déjà nommées en 7.4 sans déborder sur les variables modérément asymétriques, dont la correction bascule parfois de signe sans converger (texte de 7.4, cellule `prep-7-4-echelle-lecture`). Une candidate à seuil plus permissif (>1, onze colonnes) a été écartée : elle aurait contredit le texte déjà publié. Notebook 7.4 complété d'une phrase donnant le seuil explicitement.
- **Choix technique** : le pipeline de boosting ne comble pas les numériques avant XGBoost — contrairement à ma propre esquisse dans le plan. XGBoost apprend une direction de coupure dédiée aux valeurs manquantes ; les combler effacerait cette information sans raison, et contredirait l'argument déjà tenu en 7.4 sur la native categorical support. Seul le passage en `category` reste appliqué.
- **Bug trouvé et corrigé** : `SimpleImputer` lève `TypeError: boolean value of NA is ambiguous` sur une colonne `string` (marqueur `pd.NA`) — incompatibilité connue entre les dtypes nullables de pandas et scikit-learn. Corrigé par une conversion explicite `string` → `object` avec remplacement du marqueur (`pd.NA` → `NaN`), insuffisante avec un simple `.astype(object)` qui conserve `pd.NA` tel quel.
- **Vérification** : `pytest` (106, +14), `ruff`, `mypy` sans erreur. Tests couvrant : probabilités dans [0, 1] pour les trois familles ; absence d'état (une ligne isolée donne le même résultat que dans le lot) ; un lot de scoring traverse un pipeline ajusté ; une modalité inconnue ne fait pas échouer le linéaire et produit des indicatrices nulles (vérifié explicitement sur les colonnes de sortie de l'encodeur) ; les colonnes à manquants réels de gold (`ecart_sla_h`, `nb_integrations`) ne produisent aucun NaN en sortie.
- **Commit** : `a581b0f`.

## 2026-09-23 — Étape M2 : `ml/evaluation.py`

- **Action** : protocole de comparaison — deux références (`DummyClassifier(strategy="prior")` pour le plancher arithmétique, `RegleUneVariable` pour la règle à une seule colonne), `comparer` (validation croisée stratifiée à 5 plis, précision moyenne et AUC ROC, suivi tracé), `predictions_hors_pli` (support des courbes hors pli), `ablation` (comparaison « avec / sans » colonnes, pour la question ouverte en 7.3).
- **Fichiers** : `src/saas_churn/ml/evaluation.py`, `tests/test_evaluation.py` (8 tests, sur un extrait réel de `gold/churn.parquet` et un découpage synthétique injecté pour isoler les tests du fichier `data/decoupage.csv` réel).
- **Ajout de dépendance** : `codecarbon>=3.0` dans `pyproject.toml` (`uv sync`, 14 paquets). Vérifié hors ligne (`OfflineEmissionsTracker`, `country_iso_code="FRA"`, aucune requête réseau).
- **Garde-fou** : `comparer` et `predictions_hors_pli` refusent toute table contenant un compte hors du jeu d'entraînement (`_verifier_entrainement_seul`), en comparant l'index de la table au découpage — réel par défaut (`decoupage.charger_decoupage()`), injectable pour les tests.
- **Suivi et empreinte** : `suivre()` enveloppe un run MLflow (paramètres, dont l'empreinte de la table gold utilisée — `manifeste.empreinte_table`) et une mesure CodeCarbon (durée, énergie, émissions), l'un comme l'autre robustes à une indisponibilité — avertissement, jamais d'interruption du calcul.
- **Bug trouvé et corrigé (sévère)** : `RegleUneVariable(BaseEstimator, ClassifierMixin)` — mauvais ordre d'héritage. scikit-learn 1.9 route `__sklearn_tags__()` par le MRO ; avec `BaseEstimator` en premier, la méthode de `ClassifierMixin` qui déclare `estimator_type = "classifier"` n'était jamais atteinte. Conséquence silencieuse : `is_classifier()` renvoyait `False`, le sélecteur de colonne des scorers (`average_precision`, `roc_auc`) ne réduisait plus `predict_proba` à la colonne positive, et chaque pli échouait en silence (`cross_validate` avale l'erreur et met le score à `NaN` par défaut) — un test mal conçu (`assert_frame_equal` sur deux résultats entièrement `NaN`) l'a d'abord masqué, `NaN == NaN` étant considéré égal par la comparaison. Corrigé par l'ordre `(ClassifierMixin, BaseEstimator)`, conforme à la documentation scikit-learn. Le test correspondant a été refait pour vérifier des chiffres réels, pas seulement leur égalité.
- **Correctif mineur** : paramètre `save_to_file` de `OfflineEmissionsTracker`, déprécié dans codecarbon 3.3, remplacé par `output_methods=[]`.
- **Vérification** : `pytest` (114, +8), `ruff`, `mypy` sans erreur. Suivi vérifié activé de bout en bout (run MLflow créé, mesure d'empreinte non nulle, aucun avertissement de dépréciation).
- **Commit** : `a581b0f`.

## 2026-09-23 — Étape M3 : `ml/tuning.py`

- **Action** : réglage à budget égal par famille (`regler`, 20 essais par défaut), espaces de recherche resserrés et justifiés un par un (`C` pour le linéaire ; nombre d'arbres et profondeur pour la forêt ; nombre d'arbres, profondeur et pas d'apprentissage pour le boosting), échantillonneur Optuna TPE à graine fixée. Chaque essai est un run MLflow imbriqué sous un run d'étude, pour que le budget réellement dépensé reste vérifiable après coup.
- **Fichiers** : `src/saas_churn/ml/tuning.py`, `tests/test_tuning.py` (6 tests, budget réduit à 3 essais pour la vitesse).
- **Refactorisation de `evaluation.py`** : `_verifier_entrainement_seul` et `_plis` rendus publics (`verifier_entrainement_seul`, `plis`) — réglage et comparaison doivent juger sur exactement le même découpage et les mêmes plis, ce que deux fonctions dupliquées auraient pu laisser diverger en silence. `suivre()` gagne un paramètre `imbrique`, avec repli automatique sur un run de premier niveau si aucun run parent n'est actif (MLflow refuse un run imbriqué hors contexte).
- **Vérification** : `pytest` (120, +6), `ruff`, `mypy` (22 fichiers) sans erreur. Budget vérifié respecté au nombre d'essais près pour les trois familles ; reproductibilité à graine fixée (mêmes meilleurs paramètres, deux exécutions) ; garde-fou anti-fuite du jeu de test actif ici aussi.
- **Ce que cette étape ne fait pas** : aucun réglage n'a tourné sur la table gold réelle ni au budget annoncé (20 essais) — seulement sur des extraits réduits, à budget de test (3 essais), pour vérifier la mécanique. Le réglage réel attend l'accord explicite de l'utilisateur, comme convenu.
- **Commit** : `a581b0f`.

## 2026-09-23 — Étape M4 : `ml/training.py`, commande `churn-train`

- **Action** : chaîne autonome de comparaison (`comparer`, deux références + trois familles à réglages par défaut) et de réglage (`regler`, budget égal par famille), même discipline que `data/preparation.py` pour la couche gold — le notebook et la commande appellent le même code, aucune logique dupliquée. Commande `churn-train --etape comparaison|reglage` activée dans `[project.scripts]`.
- **Fichiers** : `src/saas_churn/ml/training.py`, `tests/test_training.py` (4 tests), `pyproject.toml` (`churn-train` activé, `churn-tune`/`churn-explain`/`churn-serve` restent commentés).
- **Réduction de portée assumée** : le module ne couvre que la cible `churn` (classification). La cible secondaire `valeur_vie_client_eur` (régression) suit un protocole différent — métriques (RMSE/MAE/R²), référence (la moyenne), familles candidates — non construit à ce stade. Le plan initial de cette étape promettait `--sortie churn|clv` ; la promesse n'est pas tenue ici, par choix : construire l'infrastructure de régression maintenant, avant que la sous-partie 8.6 ne soit écrite, aurait doublé le travail de cette étape sans utilisateur pour la réviser dans l'intervalle. Le docstring du module l'indique explicitement, pour qu'aucune lecture ultérieure ne suppose la régression déjà couverte.
- **Vérification** : `pytest` (124, +4, sur un extrait de gold plutôt que la table complète, plis et budget réduits pour la vitesse), `ruff`, `mypy` sans erreur. `churn-train --help` vérifié via la commande installée (`uv sync`).
- **Ce que cette étape ne fait pas** : aucune comparaison ni aucun réglage n'a tourné sur les 4 000 comptes d'entraînement réels — seulement sur des extraits réduits, en test. La comparaison réelle, prochaine étape, attend l'accord explicite de l'utilisateur.
- **Commit** : `a581b0f`.

## 2026-09-23 — Notebook, 8.1 à 8.4

- **Action** : rédaction de 8.1 (le problème posé — classification binaire, coupe transversale, déséquilibre modéré, deux cibles, contrainte de capacité), 8.2 (le protocole — jeu de test fermé, validation croisée à 5 plis, précision moyenne comme métrique de départage et pourquoi, budget de réglage égal et non nul, coût mesuré et essais tracés, reproductibilité), 8.3 (les deux références, sans leurs chiffres), 8.4 (les trois familles envisagées et trois familles écartées, avec motif).
- **Demande explicite** : « rédige 8.1 à 8.4, sans lancer la comparaison ». Toutes les cellules de code posées (`mod-8-3-code`, deux références) sont **non exécutées** — aucun calcul n'a tourné, y compris sur les deux références, pourtant peu coûteuses : la demande portait sur la rédaction, pas sur l'exécution.
- **Conséquence assumée** : 8.3 n'a pas de cellule d'interprétation (« -lecture ») avec des chiffres, puisqu'aucun résultat n'existe encore — conforme à la règle du projet (chiffres calculés par le notebook, jamais recopiés). Elle sera ajoutée à l'exécution.
- **Fichiers** : `notebooks/churn_saas_certification.ipynb` (5 cellules insérées à la place du squelette vide de la section 8), `tools/generer_sommaire.py` exécuté.
- **Vérification** : `nbformat.validate` OK (145 cellules) ; sommaire régénéré (15 sections, 46 sous-sections, 61 ancres, aucun orphelin) ; balayage des cellules ajoutées pour tout renvoi numéroté vers 8.5+, la section 9 ou au-delà — aucun trouvé ; `pytest` (124), `ruff`, `mypy` sans erreur (aucun de ces trois n'est affecté par un changement de prose seule, revérifiés par prudence).
- **Commit** : `e4330db`.

## 2026-09-23 — Scission du journal, à la frontière de phase

- **Signalé par l'utilisateur** : le journal de suivi porte le nom « normalisation » alors que son contenu a dépassé cette phase — sections 5 à 7 terminées, C1 et M1 à M4 relèvent de la section 8 (C4).
- **Choix** : scission en deux fichiers numérotés plutôt qu'un renommage simple, pour marquer l'ordre de lecture — `01_journal_normalisation.md` (bronze/silver/gold, sections 5 à 7, clos au commit `ff05989`) et `02_journal_modelisation.md` (section 8 et suite), ce dernier reprenant tel quel ce qui avait déjà été écrit cette session sous l'ancien nom, sans rien réécrire.
- **Alternatives écartées** : renommer sans scinder (le nom seul restait imprécis sur la frontière) ; ne rien changer (le nom aurait continué à induire en erreur un lecteur — ou un jury — qui s'y référerait).
- **Fichiers** : `reports/journal_normalisation.md` supprimé ; `reports/01_journal_normalisation.md` et `reports/02_journal_modelisation.md` créés, chacun avec une note d'introduction ou de clôture renvoyant à l'autre.
- **Vérification** : `pytest` (124), `ruff` sans erreur — aucun autre fichier ne référençait l'ancien nom (vérifié par recherche globale avant la scission).
- **Commit** : `6aab83e`.

## 2026-09-23 — Comparaison réelle sur les 4 000 comptes d'entraînement

- **Demande explicite** : « lance la comparaison sur les 4 000 comptes d'entraînement ». Premier entraînement réel du projet, exécuté après accord explicite, conformément à la règle établie.
- **Action** : ajout de la section 8.5 (texte + code, sans résultat), puis exécution complète du notebook (`jupyter nbconvert --execute --inplace`, 38 s, 0 erreur) pour produire les résultats de 8.3 (deux références) et 8.5 (trois familles) à partir du code déjà posé — aucun chiffre écrit avant de l'avoir vu sortir du notebook. Cellules `mod-8-3-lecture` et `mod-8-5-lecture` rédigées à partir des résultats réels, puis insérées sans nouvelle exécution (markdown seul).
- **Résultats** (5 plis stratifiés, jeu d'entraînement) :

  | Famille | Précision moyenne | AUC ROC | Durée (s) |
  | --- | --- | --- | --- |
  | Référence triviale | 0,280 (= prévalence) | 0,500 | 0,03 |
  | Règle à une variable (`nb_integrations`) | 0,479 ± 0,009 | 0,758 ± 0,009 | 0,03 |
  | Régression logistique | 0,772 ± 0,025 | 0,884 ± 0,018 | 0,28 |
  | Forêt aléatoire | 0,757 ± 0,023 | 0,874 ± 0,018 | 2,21 |
  | Gradient boosting | 0,742 ± 0,019 | 0,862 ± 0,016 | 0,87 |

  Les trois familles se tiennent à moins d'un écart-type (intervalles de la régression logistique et du boosting qui se recouvrent) — lu comme tel plutôt que forcé en classement, conformément à la grille de lecture posée d'avance dans le plan. La régression logistique se détache sur la lisibilité et le coût (la moins chère des trois, la forêt environ huit fois plus lente sans gain de précision moyenne), pas sur une supériorité statistique établie à ce stade — aucune famille n'a encore reçu de réglage.
- **Traçabilité vérifiée** : 5 runs MLflow créés (un par famille et référence), tous portant la même empreinte de table gold (`27711016…`) — confirme que les cinq comparaisons ont bien porté sur exactement la même donnée. Base locale (`artifacts/mlflow.db`), non versionnée.
- **Vérification** : `nbformat.validate` OK (149 cellules) ; sommaire régénéré (47 sous-sections, 62 ancres, aucun orphelin) ; `pytest` (124), `ruff`, `mypy` sans erreur. Bruit résiduel accepté et documenté : deux lignes de journalisation `codecarbon` (INFO/WARNING d'initialisation) s'affichent avant que `log_level="error"` ne prenne effet — ordre interne à la bibliothèque, sans remède simple, sans incidence sur les résultats.
- **Ce qui reste ouvert** : réglage à budget égal (M3, construit mais pas encore lancé sur les données réelles), seuil de décision, importance des variables, courbes ROC/PR hors pli, ablation des trois variables construites, variante ordinale de `plan`, cible secondaire CLV (8.6), synthèse de section (8.7).
- **Commit** : `0b7a22b`.

## 2026-09-23 — Correctif : les runs ne portaient que le coût, jamais le résultat

- **Signalé par l'utilisateur** : « je ne vois pas l'utilisation de MLflow » — après vérification, le mot n'apparaît nulle part dans le notebook, et le suivi n'est visible dans aucune cellule.
- **Constat, plus grave que le signalement initial** : `comparer()` et `tuning.regler()` ouvraient bien un run par famille ou par essai, mais `mesure` — le dictionnaire que `suivre()` enregistre comme métriques — ne recevait que la durée et l'énergie, jamais la précision moyenne ni l'AUC calculées juste après. Chaque run existait, mais ne prouvait que son coût, pas ce qui avait été comparé. La promesse de 8.2 (« chaque essai est enregistré avec ses hyperparamètres, ses résultats ») était donc fausse pour la partie « résultats ».
- **Correctif** : `mesure["precision_moyenne"]`, `mesure["precision_moyenne_ecart_type"]`, `mesure["auc_roc"]`, `mesure["auc_roc_ecart_type"]` renseignés *à l'intérieur* du bloc `with suivre(...)`, avant sa sortie — `suivre()` elle-même n'a pas changé, elle enregistre déjà tout ce que `mesure` contient à ce moment. Même correctif dans `tuning.regler` pour la précision moyenne de chaque essai.
- **Notebook** : 8.2 nomme désormais MLflow et CodeCarbon explicitement (aucun des deux mots n'apparaissait auparavant). Ajout de la preuve visible en fin de 8.5 : une cellule interroge `mlflow.search_runs()` et affiche les cinq derniers runs — nom, empreinte de la table gold, précision moyenne, AUC, durée — suivie d'une lecture qui confirme que les chiffres du suivi concordent avec ceux de la comparaison, et que les cinq runs portent la même empreinte de table.
- **Test de non-régression ajouté** : `test_le_run_trace_porte_le_resultat_pas_seulement_le_cout` — ouvre un vrai run sur une base temporaire, vérifie que sa métrique `precision_moyenne` correspond au résultat rendu par `comparer()` et que son paramètre `empreinte_gold` correspond à l'empreinte réelle de la table.
- **Notebook réexécuté en entier** (38 s puis 34 s après l'insertion de la preuve, 0 erreur) pour que les nouveaux chiffres proviennent réellement du correctif, pas d'une supposition.
- **Vérification** : `pytest` (125, +1), `ruff`, `mypy` sans erreur ; `nbformat.validate` OK (152 cellules) ; sommaire régénéré (47 sous-sections, 62 ancres, aucun orphelin) ; requête manuelle confirmant que les runs de cette session portent bien la précision moyenne et l'AUC, pas seulement le coût.
- **Commit** : `0c02d1e` (correctif et test), `89bad0f` (notebook).

## 2026-09-23 — 8.5 repris : run_id explicite, preuve complète, texte consolidé

- **Demandé par l'utilisateur** : reprendre 8.5 pour clarifier l'utilisation de MLflow, et compléter le dernier tableau (variables manquantes).
- **Constat sur le tableau incomplet** : la cellule de preuve n'affichait que trois métriques (précision moyenne, AUC, durée) sur les six réellement enregistrées — l'écart-type de chacune et l'énergie manquaient. Elle retrouvait aussi les runs par « les cinq plus récents » (tri par date), une correspondance qui tient mais ne se démontre pas.
- **Correctif de fond** : `evaluation.comparer` porte désormais une colonne `run_id` dans son résultat — `Suivi`, la classe que `suivre()` cède au bloc `with`, expose maintenant `.mesure` (à compléter) et `.run_id` (l'identifiant du run ouvert, `None` si le suivi est inactif). La preuve retrouve les runs par cet identifiant exact (`isin`), plus par coïncidence de date, et affiche les six métriques.
- **8.5 réécrit** : l'ouverture nomme MLflow et CodeCarbon dès le premier paragraphe et explique en une phrase ce que chacun fait, avant même le code — plutôt qu'une mention tardive et une preuve séparée en fin de section. Les six cellules (`texte`, `code`, `lecture`, `suivi-texte`, `suivi-code`, `suivi-lecture`) sont devenues cinq (`texte`, `code`, `lecture`, `preuve-code`, `preuve-lecture`), la préparation de la preuve n'étant plus une sous-partie à part mais l'annonce faite dès l'ouverture.
- **Fichiers** : `src/saas_churn/ml/evaluation.py` (classe `Suivi`, `run_id` dans `comparer`), `src/saas_churn/ml/tuning.py` (essais imbriqués mis à jour, `run_id` en attribut Optuna), `tests/test_evaluation.py` (`run_id` vérifié explicitement, plus un test que `run_id` reste `None` suivi désactivé), `notebooks/churn_saas_certification.ipynb`.
- **Vérification** : `pytest` (126, +1), `ruff`, `mypy` sans erreur ; notebook réexécuté en entier (34 s, 0 erreur) ; `nbformat.validate` OK (151 cellules) ; sommaire régénéré (47 sous-sections, 62 ancres, aucun orphelin) ; concordance vérifiée à l'œil entre le tableau de 8.5 et celui de la preuve, chiffre par chiffre, sur les six colonnes.
- **Commit** : `4ea3eae`.

## 2026-09-23 — Refonte de 8.5 : du constat à la comparaison approfondie

- **Signalé par l'utilisateur** : 8.5 ne permettait pas de départager les familles, sans dire pourquoi ni quoi en faire ; rappel et F1 étaient absents sans justification ; aucune figure.
- **Action** : plan dédié écrit et approuvé (voir tête de fichier de plans), puis appliqué intégralement.
  - `ml/evaluation.py` : `rappel_a_capacite(part)` (rappel à capacité fixée, ex æquo traités au prorata — la référence triviale rend exactement la part contactée, vérifié à la main) ; `METRIQUES_METIER` (précision moyenne, AUC, rappel à 10/20/30 %) ; `courbe_gain()` ; `plis(n_plis, n_repetitions)` (`RepeatedStratifiedKFold`, identique à l'ancien `StratifiedKFold` pour `n_repetitions=1`, vérifié) ; `evaluer()` / `resumer()` (résultat pli par pli puis agrégé — `comparer()` devient `resumer(evaluer(..., n_repetitions=1))`, sans changement de comportement pour l'existant) ; `ecart_apparie()` (écart moyen apparié, intervalle à 95 % avec la correction de Nadeau et Bengio, `1/n + 1/(n_plis-1)`, vérifiée à la main).
  - `ml/pipelines.py` : `pipeline_lineaire(plan_ordinal=False)` — `plan` seul en ordinal (`cleaning.REFERENTIELS`) si `True`, les sept autres catégorielles restant en disjonctif ; vérifié : 60 colonnes en disjonctif, 57 en ordinal (3 de moins, exactement l'écart attendu).
  - `ml/tuning.py` : `fabrique_reglee(nom_famille, meilleurs_parametres)` — rajoute le préfixe `modele__` que `regler()` ne porte pas dans `best_params`.
  - `analysis/figures.py` : `FAMILLES_COULEURS` (palette à 3 slots, validée par le script du skill dataviz — avertissement de contraste sur l'aqua, couvert par le tableau accompagnant chaque figure) ; `tracer_plis_apparies`, `tracer_roc_pr`, `tracer_gain`. Rendues et regardées une à une avant intégration au notebook.
  - `ml/training.py` : `comparer(n_repetitions=1)`, option `--n-repetitions` de `churn-train`.
  - 30 tests ajoutés (rappel à capacité fixée sur trois cas calculés à la main, `evaluer`/`resumer`, `ecart_apparie` sur un exemple à la main, `plan_ordinal`, `fabrique_reglee`, `n_repetitions` côté `training`).
- **Réglage réel lancé** (accord donné) : 20 essais par famille, 5 plis, sur les 4 000 comptes d'entraînement — `C≈0,04` (linéaire), `n_estimators=280, max_depth=12` (forêt), `n_estimators=204, max_depth=2, learning_rate≈0,05` (boosting). Comparaison approfondie 5×5 sur les familles réglées.
- **Résultat, avec sa nuance** : la forêt aléatoire est **écartée** — dominée par le boosting de façon statistiquement établie sur les 25 plis appariés (intervalle à 95 % entièrement négatif). Entre régression logistique et boosting, l'approfondissement **ne tranche pas** ; la grille posée en 8.2 (lisibilité, puis coût) retient la régression logistique, provisoirement. Ablation : aucun gain mesurable des trois variables construites (question de 7.3, refermée). Encodage de `plan` : aucun gain mesurable de l'ordinal sur le disjonctif (question de 7.4, refermée).
- **Restructuration du notebook** : 5 cellules → 27 (8.5.1 à 8.5.9 en `####`, sans ancre, plus une synthèse), le premier passage conservé avec sa conclusion d'origine, trois erreurs corrigées (l'unité d'énergie, des durées recopiées d'une exécution précédente, la forêt classée à tort dernière en précision alors qu'elle est deuxième — elle n'est dernière qu'en coût). Deux figures produites (`8_5_5_plis_apparies.png`, `8_5_6_courbes.png`, trois sous-graphiques ROC/PR/gain).
- **Méthode de rédaction** : chaque cellule de code posée sans résultat (marqueurs `☐LECTURE-...☐`), notebook exécuté en entier une seule fois (6 min 22, 0 erreur), puis les lectures rédigées à partir des sorties réelles et les marqueurs remplacés — aucune réexécution du calcul pour la rédaction. Une relecture chiffre par chiffre a trouvé et corrigé une erreur (un écart-type arrondi à 0,019 au lieu de 0,021) et deux fautes de frappe.
- **Vérification** : `pytest` (142, +30), `ruff` (notebook compris) et `mypy` sans erreur ; `nbformat.validate` OK (173 cellules) ; sommaire régénéré (47 sous-sections, 62 ancres, aucun orphelin) ; balayage des cellules pour tout renvoi vers 8.6+ ou la section 9 — aucun trouvé ; figures regardées après rendu.
- **Commit** : `c167d97` (code et tests), `287a80b` (notebook et figures).

## 2026-09-23 — Correctif : rappel à capacité fixée exposé avant sa définition

- **Signalé par l'utilisateur** : en 8.3, le tableau affiche des colonnes `rappel_10/20/30` — un concept que le notebook n'introduit qu'en 8.5.2. Même défaut en 8.5.1.
- **Cause** : `evaluation.comparer()` utilise désormais `METRIQUES_METIER` (précision moyenne, AUC, rappel à 10/20/30 %) au lieu de l'ancien `METRIQUES` — un effet de bord de la refonte précédente, non anticipé pour les deux affichages antérieurs à 8.5.2.
- **Correctif** : `mod-8-3-code` et `mod-8-5-1-code` sélectionnent désormais explicitement les colonnes pertinentes à ce point du récit (précision moyenne et son écart-type, AUC et le sien, durée, énergie, identifiant de run) — sans les colonnes de rappel, qui apparaissent pour la première fois en 8.5.4, juste après leur définition en 8.5.2.
- **Vérification** : notebook réexécuté en entier (6 min 46, 0 erreur) ; tous les chiffres déjà cités dans les lectures de 8.3 à 8.5.9 sont restés identiques bit à bit (déterminisme confirmé) — aucune lecture à corriger. `pytest` (142), `ruff` (notebook compris), `mypy` sans erreur ; sommaire régénéré, aucun orphelin.
- **Commit** : `83912b8` (notebook réexécuté, colonnes de rappel corrigées).

## 2026-09-23 — Correctif : bruit résiduel réellement supprimé, pas seulement documenté

- **Signalé par l'utilisateur** : les lignes `TqdmWarning` et `[codecarbon INFO/WARNING]` visibles au-dessus du tableau de 8.3, considérées comme une erreur de code non corrigée — pas comme un bruit à documenter et accepter, ce que l'entrée précédente avait fait à tort.
- **Cause du bruit codecarbon, trouvée cette fois** : `codecarbon/external/logger.py` fixe le niveau de log **à l'import du module**, lu depuis la variable d'environnement `CODECARBON_LOG_LEVEL` (« INFO » par défaut) — avant que le paramètre `log_level` passé au constructeur `OfflineEmissionsTracker(...)` ne puisse s'appliquer. Le paramètre du constructeur arrive donc toujours trop tard pour les deux messages émis tôt dans son propre `__init__`.
- **Correctif** : `os.environ.setdefault("CODECARBON_LOG_LEVEL", "ERROR")` juste avant le premier `from codecarbon import OfflineEmissionsTracker`, dans `evaluation.suivre()` — agit avant que le module ne lise la variable d'environnement, donc avant que son niveau de log ne se fixe. Vérifié directement : plus aucune ligne `codecarbon` sur stdout/stderr, via la chaîne d'import réelle (`training` → `tuning` → `optuna`).
- **Cause du bruit tqdm** : `tqdm.auto`, importé indirectement (par `optuna`) à l'intérieur d'un noyau Jupyter, détecte l'absence d'`ipywidgets` et bascule sur un repli avec avertissement — reproductible seulement dans un vrai noyau, pas en `python -c`, ce qui avait retardé le diagnostic.
- **Correctif** : `ipywidgets>=8.1` ajouté aux dépendances de développement (`uv sync`, 4 paquets) — la correction que l'avertissement suggère lui-même, pas une suppression.
- **Vérification** : notebook réexécuté en entier (6 min 40, 0 erreur) ; balayage de toutes les cellules de code pour toute trace de `codecarbon` ou `tqdm` dans leurs sorties — aucune trouvée, y compris en 8.3. Tous les chiffres déjà cités restent identiques (déterminisme confirmé, aucune lecture à corriger). `pytest` (142), `ruff` (notebook compris), `mypy` sans erreur ; sommaire régénéré, aucun orphelin.
- **Leçon retenue** : accepter et documenter un bruit d'exécution sans avoir épuisé les pistes de correction n'est pas la même chose que l'avoir réellement corrigé — la première entrée sur ce sujet avait conclu trop vite.
- **Commit** : `2c0f5ed` (correctif du bruit), `83912b8` (notebook réexécuté).

## 2026-09-23 — Reformulation de 8.5.6 (courbes)

- **Signalé par l'utilisateur** : le texte de 8.5.6 restait peu explicatif (les trois courbes n'étaient pas présentées une à une) et une phrase ambiguë pouvait laisser croire que 55–56 % des résiliations étaient correctement prédites, plutôt que couvertes en ciblant les 20 % de comptes les plus à risque.
- **Choix** : cellule d'introduction restructurée en trois puces (une par courbe, ROC / précision-rappel / gain cumulé), avec l'explication du calcul hors pli déplacée en tête. Lecture réécrite : constat explicite qu'aucune famille ne se détache, phrase corrigée (« permettent de couvrir environ 55 à 56 % des résiliations observées »), et la mention du choix du seuil retirée au profit du renvoi à la grille lisibilité/coût déjà posée en 8.2 — cette section ne tranche pas de seuil.
- **Question complémentaire de l'utilisateur** : pourquoi peut-on affirmer que ce sont les comptes « les plus à risque » ? Réponse : ce n'est pas une lecture ajoutée après coup, c'est la définition même de `rappel_a_capacite` (`evaluation.py`) — les comptes sont triés par probabilité de résiliation prédite décroissante (le score sorti par `predict_proba`, obtenu hors pli via `predictions_hors_pli`), et la capacité contactée est prise dans cet ordre. Précision ajoutée dans la puce « courbe de gain cumulé » pour rendre ce point explicite sans avoir à le justifier à l'oral.
- **Aucune réexécution** : changement de texte seul, aucune cellule de code ni sortie modifiée — tous les chiffres cités restent ceux déjà produits par l'exécution précédente.
- **Vérification** : `nbformat.validate` OK (173 cellules) ; sommaire régénéré (15 sections, 47 sous-sections, 62 ancres, aucun orphelin — inchangé) ; `ruff` sans erreur.
- **Commit** : non commité au moment de la rédaction de cette entrée.
