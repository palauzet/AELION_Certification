# Résumé — El Guermai & Jamal (2025), « Intelligence Artificielle et Prédiction du Churn : Enjeux de la Fidélisation B2C dans les Télécommunications au Maroc »

**Référence complète :** EL GUERMAI Rita, JAMAL Abdelfattah, *Intelligence Artificielle et Prédiction du Churn : Enjeux de la Fidélisation B2C dans les Télécommunications au Maroc*, Revue de Management des Organisations et des Territoires (RMOT), Vol. 2, Spécial 1, juillet 2025, pp. 2-19. Laboratoire Nouvelles Pratiques de Gestion, FSJES, Université Cadi Ayyad, Marrakech.
**Fichier local :** `Chapitre+2.pdf`

> Résumé de travail à usage interne (paraphrase, pas de reproduction du texte source) — se reporter au PDF original pour toute citation.

## Pourquoi cette source est la plus utile du corpus

C'est la seule des cinq sources qui traite **frontalement les enjeux éthiques, réglementaires et organisationnels** de la prédiction du churn, plutôt que ses seuls aspects techniques ou commerciaux. Elle apporte en outre une donnée rare : le **point de vue des praticiens** sur ce qui bloque réellement l'adoption de ces modèles, recueilli par entretiens.

Attention à la transposition : l'étude porte sur le **B2C télécom marocain**, pas sur le B2B SaaS européen. Les mécanismes éthiques décrits sont transposables ; les constats de contexte (maturité du marché, cadre réglementaire national) ne le sont pas.

## Structure de l'article

1. Introduction
2. Revue de littérature narrative — 1.1 fidélisation client en télécoms, 1.2 churn et stratégies de rétention, 1.3 IA et modèles prédictifs en marketing, 1.4 défis de l'adoption, 1.5 particularités du marché marocain
3. Méthodologie de recherche
4. Résultats et discussion
5. Conclusion

## Méthodologie

Posture épistémologique **post-positiviste** — les auteurs reconnaissent explicitement l'existence de biais plutôt que de prétendre à l'objectivité totale, et cherchent à les atténuer par une approche multi-méthodes. Deux volets combinés :

- Une **revue de littérature narrative** (et non systématique), choisie pour sa flexibilité analytique.
- Une **enquête qualitative** : 17 responsables marketing d'opérateurs télécoms marocains, échantillonnage raisonné (minimum 5 ans d'expérience en fidélisation B2C et usage d'outils d'IA), entretiens semi-structurés jusqu'à saturation théorique.

Traitement : analyse thématique sous NVivo, **double codage mixte** (déductif à partir de la littérature + inductif à partir des verbatims), codage indépendant en double aveugle pour réduire les biais inter-évaluateurs, triangulation entre chercheurs, puis validation des résultats par les participants eux-mêmes.

Guide d'entretien structuré en trois axes : perception des modèles prédictifs d'IA ; défis rencontrés lors de l'adoption ; résultats attendus et orientations stratégiques.

## Éléments chiffrés cités

- Taux de churn habituel des opérateurs télécoms : **2 à 4 %** (attribué à Dullaghan & Rozaki, 2017).
- Taux de résiliation annuels pouvant dépasser **30 %** dans le secteur (attribué à Chang et al., 2024).
- Précision de prédiction rapportée jusqu'à **91,66 %** avec forêts aléatoires et XGBoost (attribué à Chang et al., 2024 ; Ahmad et al., 2019 ; Ullah et al., 2019).
- Échantillon de l'enquête : **17 responsables marketing**.

## Contenu de la revue de littérature

**Fidélisation (1.1).** La fidélité est présentée comme le produit conjoint de la qualité de service perçue, de la satisfaction, de la confiance, de l'engagement et de la réputation de marque. Point notable pour notre cas : les **coûts de changement perçus** — financiers, procéduraux ou psychologiques — renforcent la fidélité quand ils sont élevés. C'est exactement le mécanisme de *switching cost* que l'article IARJSET retrouve empiriquement en B2B.

**Churn et rétention (1.2).** Distinction explicite entre :
- **churn volontaire** — le client décide activement de partir (insatisfaction, offre concurrente plus attractive) ;
- **churn involontaire** — le client est retiré par l'entreprise (non-paiement, violation des conditions).

Techniques citées : Random Forest, XGBoost, segmentation client pour personnaliser la rétention, et analyse comportementale dynamique (suivi quotidien des interactions) pour améliorer la précision et intervenir au bon moment.

**IA et modèles prédictifs (1.3).** Panorama des méthodes : arbres de décision, forêts aléatoires, algorithmes de boosting (XGBoost, Gradient Boosting), puis deep learning (réseaux convolutifs et récurrents). **Point directement pertinent pour nous** : les auteurs recommandent explicitement les techniques d'explicabilité **LIME et SHAP** pour rendre les modèles compréhensibles et exploitables par les équipes de relation client, et pour assurer la transparence des décisions algorithmiques.

**Défis de l'adoption (1.4).** C'est la partie la plus riche pour notre section 4. Trois familles d'obstacles :
- *Disponibilité et qualité des données* — l'efficacité des systèmes d'IA repose autant sur l'accessibilité que sur la fiabilité des données ; des données de qualité médiocre limitent fortement les capacités du modèle.
- *Éthique et réglementation* — le respect du RGPD est présenté comme une condition d'usage légal et éthique, imposant un cadre strict de confidentialité et de consentement. Les auteurs insistent sur la nécessité d'établir des principes éthiques couvrant la protection de la vie privée, la **partialité éventuelle des algorithmes**, le respect des droits individuels et l'autonomie des utilisateurs. Sont également nommés les **biais décisionnels** et le **manque de clarté des processus algorithmiques**, appelant des dispositifs de sécurisation, d'équité des décisions et de responsabilité des systèmes.
- *Facteurs organisationnels* — préparation de l'infrastructure, acceptation culturelle, alignement stratégique ; la résistance au changement et le manque d'expertise interne sont des freins majeurs.

## Résultats de l'enquête terrain

Les praticiens confirment l'intérêt stratégique des modèles pour repérer les clients à risque et stratifier les campagnes de rétention. Mais quatre freins ressortent du codage, présentés par les auteurs sous forme de tableau freins / opportunités :

| Thématique | Frein identifié | Opportunité perçue |
| --- | --- | --- |
| Qualité des données | Données incomplètes, absence de normalisation | Plateformes unifiées de collecte |
| Compétences internes | Manque de culture numérique dans les équipes | Coopération entre services |
| Acceptabilité organisationnelle | **Défiance des équipes commerciales, confusion face aux prévisions** | Simplification via LIME / SHAP pour accroître la clarté |
| Gouvernance éthique & RGPD | Incertitude juridique, complexité de la conformité | Conventions internes, guidance des instances sectorielles |

**Deux constats qualitatifs peu documentés ailleurs, et particulièrement utiles :**

1. **Les offres de fidélisation dérivées des prédictions sont mal accueillies par les clients.** Autrement dit : même quand le modèle identifie correctement un client à risque, l'action de rétention qui en découle peut être perçue négativement. Cela invalide l'hypothèse implicite que « bien prédire suffit ».
2. **Les équipes commerciales se méfient des scores** et peinent à les interpréter. La coordination inter-services est décrite comme difficile : le marketing ne saisit pas toujours les implications techniques des modèles, et l'informatique ne maîtrise pas le contexte commercial.

Les auteurs relèvent aussi que les modèles commettent des erreurs de prédiction attribuées au manque de données historiques fiables, et que l'adoption se fait lentement, par tests pilotes avant généralisation.

Un processus d'intégration en quatre phases est proposé : collecte et structuration des données → modélisation prédictive → actions de fidélisation ciblées → évaluation et réajustement.

## Limites reconnues par les auteurs

- Panel exclusivement composé de professionnels du secteur, ce qui peut orienter les perceptions vers les aspects opérationnels positifs.
- Absence de données quantitatives mesurant l'impact réel des modèles sur le taux de rétention.
- Étude mono-pays ; une comparaison entre marchés émergents serait nécessaire.

Les auteurs signalent enfin une question de recherche ouverte : dans quelle mesure les politiques de confidentialité des données freinent-elles l'acceptation de ces modèles, et comment minimiser ce risque ?

## Pertinence pour notre cas d'usage

- **Section 4 (éthique et conformité)** : source d'appui la plus directe. Elle documente que le RGPD, les biais algorithmiques et l'opacité ne sont pas des préoccupations théoriques mais des freins d'adoption constatés sur le terrain. La ligne « Gouvernance éthique & RGPD » du tableau freins/opportunités est directement citable comme référence.
- **Argument sur l'acceptabilité** : le constat que les offres de rétention issues de prédictions sont mal reçues par les clients alimente directement notre réflexion sur ce que le score a le droit de déclencher — un modèle techniquement juste peut produire une action commercialement contre-productive.
- **Argument sur l'explicabilité** : la défiance des équipes commerciales face aux scores justifie l'exigence d'explicabilité individuelle (un CSM doit pouvoir dire *pourquoi* un compte est signalé), et pas seulement d'explicabilité globale du modèle.
- **Vocabulaire** : la distinction churn volontaire / involontaire est reprise dans notre lexique.
- **À ne pas transposer** : les constats de contexte marocain (maturité du marché, compétences, infrastructure) sont propres à l'étude et sans pertinence pour notre éditeur SaaS européen.
