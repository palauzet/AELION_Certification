"""Sous-package ml : pipelines, comparaison, réglage, seuil, explicabilité et impacts — C4 à C8.

- ``pipelines``  : pipelines scikit-learn non ajustés, un par famille (C4)
- ``evaluation`` : références, validation croisée, comparaison appariée (C4, C5)
- ``tuning``     : réglage des hyperparamètres via Optuna (C5)
- ``seuil``      : du score à la décision, matrice de confusion (C4, C5)
- ``training``   : comparaison, réglage et modèle final, exécutables sans notebook (C4, C5)
- ``explain``    : coefficients, importance par permutation, SHAP (C5)
- ``impacts``    : incertitude du test, indicateurs métier, segments, erreurs (C8)
"""
