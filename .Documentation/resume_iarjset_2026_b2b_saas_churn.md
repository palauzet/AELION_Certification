# Résumé — Mehta & Niveditha (2026), "B2B SaaS Customer Churn Prediction"

**Référence complète :** Pratham Mehta, S. Niveditha, *B2B SaaS Customer Churn Prediction: A Machine Learning Approach to Identifying At-Risk Enterprise Clients*, IARJSET, vol. 13, issue 4, avril 2026. DOI: 10.17148/IARJSET.2026.13468. Licence CC BY 4.0.

> Résumé de travail à usage interne (paraphrase, pas de reproduction du texte source) — établi pour nourrir la méthodologie du cas d'usage churn SaaS de la certification, sans copier ses conclusions chiffrées telles quelles.

## Ce que fait l'étude

Les auteurs comparent cinq familles de modèles de classification (régression logistique, arbre de décision, forêt aléatoire, gradient boosting/XGBoost, perceptron multicouche) sur un jeu de données B2B SaaS synthétique/anonymisé d'environ 5 000 comptes clients, avec un taux de churn assez équilibré (~43 %). L'angle principal de l'article n'est pas la performance brute des modèles mais la démonstration que le churn B2B SaaS a des propriétés structurelles différentes du churn B2C : churn concentré aux échéances contractuelles plutôt que continu, forte hétérogénéité d'adoption organisationnelle entre comptes, et bases de données par nature plus petites que dans le B2C (peu de gros comptes vs. des millions de particuliers).

## Pipeline méthodologique décrit

- **Valeurs manquantes** : imputation par la médiane si le taux de valeurs manquantes est faible (< 5 %) par colonne ; exclusion des lignes trop incomplètes (> 20 % de colonnes manquantes), jugées non représentatives (comptes de test/inactifs).
- **Outliers** : détection par IQR (méthode des quartiles), mais traitement par *winsorisation* (écrêtement) plutôt que suppression — argument : dans un contexte B2B, une valeur extrême traduit souvent un vrai gros client, pas une erreur de saisie.
- **Normalisation** : Min-Max, **calée uniquement sur le train** puis appliquée au test (point explicitement souligné par les auteurs comme anti-fuite).
- **Déséquilibre de classes** : SMOTE appliqué uniquement sur le train (jamais sur le test), pour ne pas biaiser l'évaluation.
- **Sélection de variables** : deux approches croisées — test du chi² (association statistique marginale) et importance Gini d'une forêt aléatoire (importance liée à l'utilité prédictive réelle, robuste à la colinéarité). Les auteurs notent que les sous-ensembles réduits (5 variables) égalent ou dépassent le modèle complet — argument pour une instrumentation de production plus légère.
- **Évaluation** : validation croisée stratifiée à 10 plis, AUC-ROC + accuracy + precision + recall + F1, avec test de Friedman + post-hoc de Nemenyi pour vérifier que les écarts entre algorithmes sont statistiquement significatifs (et pas du bruit de rééchantillonnage).

## Résultats rapportés (pour information méthodologique, pas comme référence à reproduire)

Le gradient boosting arrive en tête sur toutes les métriques, suivi de la forêt aléatoire ; les deux variables les plus importantes (nombre de clients finaux du compte, nombre de modules produit souscrits) concentrent à elles seules plus de 75 % de l'importance Gini cumulée. L'interprétation métier avancée est celle des *switching costs* : plus un client a intégré la plateforme en profondeur (beaucoup de sous-clients, plusieurs modules), plus le coût de changement est élevé et plus la rétention est forte — donc gradient boosting anticipe surtout le *degré de dépendance opérationnelle*, plus que des signaux de mécontentement.

## Limites que les auteurs reconnaissent eux-mêmes

- Jeu de données mono-fournisseur, généralisation à d'autres secteurs SaaS non garantie.
- Design en coupe transversale (un vecteur de features par client sur une fenêtre de 12 mois) : ne capture pas la trajectoire temporelle (un client en déclin progressif d'usage vs. un client stable à bas niveau ont le même profil agrégé).
- Pistes futures citées : modèles de survie (Cox, AFT) pour estimer un *temps avant churn* plutôt qu'une probabilité ponctuelle, et XAI/SHAP pour l'explicabilité individuelle.

## Pertinence pour notre cas d'usage

- Le point anti-fuite sur la normalisation (scaler fit sur train uniquement) est un rappel utile et transposable tel quel à la section 7 (préparation des données) du notebook — indépendamment du résultat spécifique de l'article.
- La distinction filtre (chi²) vs. méthode embarquée (importance Gini) est une bonne structure méthodologique à citer en section 8 pour justifier le choix des variables, sans avoir besoin de reprendre leurs chiffres.
- Le point sur les designs en coupe transversale vs. trajectoire temporelle est directement transposable à notre propre discussion des limites en section 14 (conclusion) : notre jeu de données a aussi une structure "un enregistrement par client" a priori sans historique mensuel — à vérifier.
- Le test de Friedman/Nemenyi est une référence utile *si* on veut justifier statistiquement (et pas juste visuellement) qu'un modèle est "significativement" meilleur qu'un autre en section 9.
