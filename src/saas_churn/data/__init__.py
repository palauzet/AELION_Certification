"""Sous-package data : chargement, nettoyage, anti-fuite et préparation.

- ``loaders``     : lecture des CSV bruts, tout en texte (C3)
- ``cleaning``    : typage, manquants, doublons, incohérences (C3)
- ``decoupage``   : découpage entraînement / test, figé avant l'analyse (C3)
- ``features``    : recalculs déterministes et variables construites (C3)
- ``leakage``     : exclusions par cas d'usage, dont la fuite (C3)
- ``preparation`` : chaîne bronze → silver → gold, exécutable sans notebook (C3, C6)
- ``manifeste``   : preuve de construction des tables gold (C9)
"""
