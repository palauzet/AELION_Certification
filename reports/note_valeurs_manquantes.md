# Note — Valeurs manquantes : un retrait à taux fixe ?

> Note de travail du 2026-09-15. Elle développe le « point laissé ouvert » de la section 5 du notebook (§ 5.4 et journal de bord, section 5). Les chiffres cités ont été mesurés sur le jeu `churn_saas_complet.csv` ; ils sont à **recalculer dans le notebook**, pas à recopier.

## 1. Ce que l'on observe

Une fois les doublons retirés, le nombre de valeurs manquantes par colonne, sur 5 000 comptes, est le suivant :

| Colonne | Manquants | Part |
| --- | ---: | ---: |
| `revenu_mensuel_recurrent_eur` | 150 | 3 % |
| `pays` | 200 | 4 % |
| `nb_integrations` | 200 | 4 % |
| `secteur` | 250 | 5 % |
| `taux_adoption_pct` | 250 | 5 % |
| `retards_paiement_12m` | 250 | 5 % |
| `heures_usage_30j` | 300 | 6 % |
| `csat` | 400 | 8 % |
| `delai_reponse_support_h` | 500 | 10 % |
| `commentaire_csm` | 2 773 | 55,5 % |

Neuf colonnes sur dix tombent **exactement** sur un pourcentage rond.

Dans des données réelles, les absences s'accumulent au gré d'incidents indépendants : une saisie oubliée, un questionnaire non rempli, une synchronisation interrompue. On obtiendrait des effectifs quelconques, comme 187 ou 412. Obtenir un pourcentage rond pour neuf colonnes à la fois est très improbable par hasard.

## 2. Un second indice : les doublons

Avant le dédoublonnage, les effectifs n'étaient pas ronds :

| Colonne | Avant dédoublonnage (5 035 lignes) | Après (5 000 lignes) | Écart |
| --- | ---: | ---: | ---: |
| `secteur` | 253 | 250 | 3 |
| `pays` | 201 | 200 | 1 |
| `taux_adoption_pct` | 250 | 250 | 0 |
| `heures_usage_30j` | 305 | 300 | 5 |
| `nb_integrations` | 200 | 200 | 0 |
| `delai_reponse_support_h` | 502 | 500 | 2 |
| `csat` | 402 | 400 | 2 |
| `retards_paiement_12m` | 251 | 250 | 1 |
| `revenu_mensuel_recurrent_eur` | 151 | 150 | 1 |

L'écart correspond aux cases vides recopiées par les 35 lignes dupliquées. Le scénario le plus simple compatible avec les deux observations se déroule en trois temps :

1. création de 5 000 comptes ;
2. effacement d'un pourcentage fixe de valeurs dans chaque colonne ;
3. duplication de 35 lignes, avec leurs cases vides.

`commentaire_csm` échappe à la règle, et c'est cohérent. Son vide signifie « pas de commentaire » : une absence normale du métier, que le dictionnaire annonce (« souvent vide »), et non un défaut ajouté.

## 3. L'hypothèse

Le concepteur du jeu de données aurait effacé des valeurs **au hasard**, à un taux fixé par colonne. Si c'est le cas, l'absence d'une valeur ne dit rien du compte : ni de sa satisfaction, ni de son usage, ni de son risque de départ.

## 4. Pourquoi c'est important

Le traitement des valeurs manquantes dépend directement de la réponse.

**Si l'absence est due au hasard**, on peut la combler simplement — par la valeur la plus fréquente, par la médiane, ou par un recalcul exact quand il existe, comme pour `taux_adoption_pct` (voir § 6). On ne perd aucune information et on n'introduit pas de biais.

**Si l'absence est liée au comportement du client**, elle devient une information à part entière. Exemple parlant : `csat`, la note de satisfaction. Dans la réalité, les clients qui cessent de répondre aux enquêtes sont souvent ceux qui se désengagent — donc ceux qui risquent de partir. Remplacer leur note absente par la médiane effacerait ce signal. Il faudrait au contraire le conserver, sous la forme d'une colonne indiquant que la note manque.

## 5. Pourquoi ce n'est qu'une hypothèse

Les nombres ronds prouvent que le **nombre** de valeurs effacées a été fixé. Ils ne disent rien de la façon dont les **lignes** ont été choisies.

On peut parfaitement décider d'effacer exactement 8 % des notes de satisfaction en choisissant de préférence des comptes qui ont résilié : les compteurs seraient ronds, et l'absence serait pourtant liée au churn. Pour un cas d'examen qui annonce lui-même des défauts volontaires, ce piège est plausible.

## 6. Ce que l'on sait déjà

**Absence de lignes vidées en bloc.** Sur les 250 lignes où `taux_adoption_pct` manque, les autres colonnes manquent à peu près dans les mêmes proportions que sur l'ensemble du fichier :

| Colonne | Part manquante sur ces 250 lignes | Sur l'ensemble |
| --- | ---: | ---: |
| `secteur` | 6,0 % | 5 % |
| `pays` | 4,0 % | 4 % |
| `heures_usage_30j` | 6,0 % | 6 % |
| `nb_integrations` | 2,0 % | 4 % |
| `delai_reponse_support_h` | 12,4 % | 10 % |
| `csat` | 5,6 % | 8 % |
| `retards_paiement_12m` | 4,8 % | 5 % |
| `revenu_mensuel_recurrent_eur` | 2,0 % | 3 % |

Rien n'indique que certaines lignes aient été vidées de plusieurs valeurs à la fois. C'est compatible avec des effacements indépendants d'une colonne à l'autre. Cela ne dit toutefois rien du lien avec la résiliation.

**Un cas à part : `taux_adoption_pct`.** Ses 250 valeurs manquantes se recalculent exactement : sur les 4 750 valeurs présentes, le taux vaut toujours 100 × `utilisateurs_actifs` / `sieges_souscrits`, arrondi au dixième, et ces deux colonnes ne sont jamais vides. La question du hasard reste posée pour lui aussi : si son absence était liée au churn, le recalcul effacerait le signal, et un indicateur de valeur manquante resterait utile.

## 7. Comment tester l'hypothèse

À faire lors de l'analyse exploratoire (section 6 du notebook).

**Test principal — lien avec la résiliation.** Pour chaque colonne concernée, comparer le **taux de churn des comptes où la valeur manque** au taux de churn des comptes où elle est renseignée, avec un test d'égalité de proportions (test du χ² ou test exact de Fisher) et un intervalle de confiance sur l'écart.

**Test complémentaire — lien avec le profil du compte.** Vérifier que l'absence ne dépend pas du segment (`secteur`, `pays`, `taille_entreprise`, `plan`). Une absence liée au plan, par exemple, pourrait indirectement se retrouver liée au churn.

**Trois précautions de lecture :**

- **Effectifs modestes.** Avec 150 à 500 valeurs manquantes par colonne, seul un écart assez marqué sera détectable. Un test non significatif ne **prouve** pas le hasard : il signifie seulement qu'aucun écart n'est mis en évidence. L'intervalle de confiance dit quelle taille d'écart reste compatible avec les données.
- **Tests multiples.** Neuf colonnes, c'est neuf tests : au seuil de 5 %, il n'est pas rare qu'un résultat soit significatif par pur hasard. Il faut en tenir compte, par exemple en corrigeant le seuil ou en exigeant un écart cohérent avec une explication métier.
- **Pas de test pour `commentaire_csm`.** Son vide n'est pas un défaut : il se traite comme une modalité à part entière (« pas de commentaire »), dont le lien avec la cible relève de l'analyse de fuite et du risque éthique (§ 4.1 et 4.8).

## 8. Décision attendue

| Résultat du test | Traitement en préparation |
| --- | --- |
| Pas d'écart mis en évidence | Comblement simple ; recalcul exact pour `taux_adoption_pct` |
| Écart net et interprétable | Comblement **et** indicateur de valeur manquante pour la colonne concernée |
| Résultat ambigu (écart faible, effectif réduit) | Ajouter l'indicateur par prudence ; son utilité sera jugée à l'importance des variables |

Rappel de méthode : tout comblement **fondé sur une statistique** — médiane, valeur la plus fréquente — se calcule sur le seul jeu d'entraînement, dans le pipeline de modélisation. Calculé sur l'ensemble des données avant le découpage, il ferait fuiter de l'information du jeu de test. Seul le recalcul exact de `taux_adoption_pct`, qui ne dépend que de la ligne elle-même, peut se faire avant.

## 9. Vocabulaire

| Terme | Sens |
| --- | --- |
| Manquant **complètement aléatoire** (MCAR, *missing completely at random*) | L'absence ne dépend de rien : ni des autres colonnes, ni de la valeur manquante elle-même. C'est l'hypothèse de cette note. |
| Manquant **aléatoire conditionnellement** (MAR, *missing at random*) | L'absence dépend d'autres colonnes observées — par exemple, `csat` plus souvent absent pour un plan donné. |
| Manquant **non aléatoire** (MNAR, *missing not at random*) | L'absence dépend de la valeur qui manque elle-même — par exemple, les clients les plus insatisfaits ne donnent pas leur note. |

Ces termes servent ici à cadrer le raisonnement. Ils ne sont finalement pas employés dans le notebook, et n'ont donc pas été ajoutés à son lexique.

## 10. Ce que l'analyse exploratoire a donné

Le test annoncé au point 7 a été mené en 6.3, sur le jeu d'entraînement.

- Pour aucune des neuf colonnes les comptes où la valeur manque ne résilient différemment des autres : la plus petite p-valeur brute est de 0,13, et toutes les p-valeurs ajustées par la correction de Holm valent 1.
- L'absence n'est pas davantage liée aux segments : sur trente-quatre couples colonne × segment, trois p-valeurs brutes passent sous 5 %, aucune ne résiste à la correction.
- Le vide de `commentaire_csm`, traité à part, ne se distingue pas non plus : 27,3 % de résiliations contre 28,8 %.

C'est la première ligne du tableau de décision du point 8 : **comblement simple, sans indicateur de valeur manquante**, et recalcul exact pour `taux_adoption_pct`.

Une réserve, écrite telle quelle dans le notebook : ce résultat est *compatible* avec un retrait au hasard sans le démontrer. Avec 124 à 409 valeurs manquantes par colonne, les intervalles de confiance restent larges et un écart de quelques points passerait inaperçu. L'hypothèse MCAR n'est donc pas prouvée ; c'est simplement qu'aucun indice ne permet de traiter l'absence d'une valeur comme une information sur le compte.
