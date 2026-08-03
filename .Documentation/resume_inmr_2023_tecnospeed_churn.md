# Résumé — Sanches, Possebom & Ruiz Aylon (2025), "Churn prediction for SaaS company with machine learning"

**Référence complète :** Hugo Eduardo Sanches, Ayslan Trevizan Possebom, Linnyer Beatrys Ruiz Aylon, *Churn prediction for SaaS company with machine learning*, Innovation & Management Review, vol. 22, no. 2, 2025, pp. 130-142. DOI: 10.1108/INMR-06-2023-0101. Licence CC BY 4.0.

> Résumé de travail à usage interne (paraphrase, pas de reproduction du texte source) — établi pour nourrir la méthodologie du cas d'usage churn SaaS de la certification, sans copier ses conclusions chiffrées telles quelles.

## Ce que fait l'étude

Étude de cas réelle (pas un dataset public) menée avec l'entreprise brésilienne TecnoSpeed, éditeur SaaS. ~4 900 comptes clients, 31 colonnes, churn 2021, classes relativement équilibrées (45 % / 55 %). Sept algorithmes testés en parallèle : Naive Bayes, arbre de décision, forêt aléatoire, SVM, réseau de neurones (ANN), k-NN, régression logistique. Originalité principale de l'article : au lieu de choisir *un* modèle gagnant, les auteurs construisent un **Churn Probability Index (CPI)** — un score composite qui moyenne les votes binaires (churn/non-churn) de plusieurs algorithmes performants, dans le but explicite de repérer en priorité les clients où *tous* les modèles sont d'accord (vote unanime), plutôt que d'optimiser encore la métrique du meilleur modèle isolé.

## Points méthodologiques notables

- **Choix explicite du recall comme métrique prioritaire**, justifié par une asymétrie de coût métier : ici, un faux négatif (client qui va churner et n'est pas détecté) coûte cher (perte de revenu), alors qu'un faux positif (relance inutile d'un client fidèle) coûte peu (un email de plus, ignoré). C'est l'argument business qui *précède* le choix technique — pas l'inverse.
- Les auteurs relativisent l'accuracy comme métrique en contexte déséquilibré : ils citent l'exemple d'un jeu à 1 % de churn où un modèle "tout le monde reste" atteint 99 % d'accuracy en étant inutile.
- Feature importance croisée entre 3 modèles (arbre, forêt, régression logistique) sur le même jeu de données, avec un constat de convergence partielle : les modèles arborescents et la régression logistique ne mettent pas exactement en avant les mêmes variables, ce qui est présenté comme une information en soi (pas un problème à résoudre).
- Une variable de type "ancienneté du contrat" ressort comme protectrice (plus un client est ancien, moins il churn) sur tous les modèles arborescents, cohérent avec l'intuition métier standard de la littérature churn.
- Sur le prix, un résultat plus contre-intuitif est rapporté : le prix moyen facturé sur l'année est associé à plus de churn, mais un coût initial d'implémentation plus élevé est associé à *moins* de churn — lu comme un signal que des clients ayant investi plus au démarrage sont plus engagés dans la relation (sunk cost / engagement initial).
- Le modèle est décrit comme réellement déployé en production chez TecnoSpeed depuis 2023 (et le CPI depuis 2024) — donc l'article inclut un retour d'usage post-déploiement, pas seulement une expérimentation académique.

## Limites et angle critique

- Échantillon mono-entreprise, marché brésilien, un seul secteur SaaS — les auteurs le reconnaissent et appellent à la prudence sur la généralisation.
- Le CPI, tel que décrit, pondère les modèles à parts égales sans étape de calibration formelle des probabilités ; c'est une méthode simple (moyenne de votes binaires) plutôt qu'un ensemble stacké avec apprentissage des poids.
- Piste future explicitement citée par les auteurs eux-mêmes : les systèmes d'argumentation / XAI pour expliquer *pourquoi* un client est à risque, pas seulement produire un score — cohérent avec la demande d'explicabilité (SHAP, permutation importance) de notre propre cahier des charges.

## Pertinence pour notre cas d'usage

- L'argument "recall prioritaire parce que le coût métier du faux négatif dépasse celui du faux positif" est directement transposable à notre section 12 (mesure de performance et impacts) — mais à justifier avec *nos propres* hypothèses de coût (valeur d'un compte perdu vs. coût d'une action de rétention), pas à copier telles quelles.
- La démarche "comparer plusieurs familles de modèles et documenter pourquoi leurs importances de variables divergent" est une bonne pratique méthodologique pour la section 8, indépendamment du résultat spécifique de TecnoSpeed.
- Le rappel que l'accuracy est trompeuse en cas de déséquilibre est un point à documenter explicitement dans le journal de bord de la section 8/9 dès qu'on regarde le taux de churn réel de notre propre jeu de données.
- Le récit de déploiement réel (section business implications) donne un bon modèle de structure pour notre section 10/11 (mise en exploitation, architecture cible) : lien explicite entre score produit et action opérationnelle (ici : priorisation des relances Customer Success), pas juste un chiffre de performance isolé.
