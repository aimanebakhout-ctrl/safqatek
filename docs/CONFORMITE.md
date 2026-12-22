# Conformité au cahier des charges v1.1

**Le MVP n'est pas complet au sens de la recette (section 13).** Le code couvre les fonctions ;
les validations sur de vrais dossiers restent à faire.

## Fait dans le code

| Exigence | État |
|---|---|
| Upload, texte natif / OCR, redressement et seuillage adaptatif | Fait (testé sur scan propre incliné) |
| Fenêtres avec chevauchement, schéma strict, dédoublonnage | Fait |
| Nouvelle tentative si un extrait échoue (7.1) | Fait |
| Vérification des extraits, nombres et date limite exacts | Fait |
| Sources de l'en-tête et des critères | Fait |
| Forme de la caution (R4) | Fait pour bancaire, chèque, espèces |
| Taux d'extraits non confirmés | Fait (application et `scripts/evaluate.py`) |
| Règles R1 à R7, avec tests | Fait |
| 2 profils de test, formulaire, suppression | Fait |
| Matrice, écarts, validation humaine, journal | Fait |
| Trame du mémoire | Fait, remplie par le code (voir écarts) |
| Export PDF et DOCX | Fait |
| Secours si l'API LLM tombe | Cache par fenêtre : rejoue un dossier **déjà analysé** |
| Mesure | Chronomètre et `scripts/evaluate.py` (précision, rappel) |
| Purge des données | `scripts/purge.py` |
| Docker Compose | Écrit, **jamais construit** |

## Choix à confirmer

- Gravité « mineur » : exigence non éliminatoire sans règle automatique.
- `fichier` enregistre le nom ou le chemin de la pièce, sans téléversement.
- L'étape « règles » n'est pas dans la barre : les règles s'exécutent au choix du profil.

## Écarts volontaires

- Le LLM ne rédige pas la trame : la section 7 contredit la confidentialité des sections 3 et 11.
- Attestations et registre de commerce traités comme demandés à l'attributaire (à confirmer).

## À faire par l'équipe

| Recette | Comment |
|---|---|
| Essai avec un vrai LLM | Renseigner `.env` |
| 2 à 3 appels d'offres réels, dont un scan | Les charger et relire chaque ligne |
| Vérité terrain, précision et rappel | Copier `samples/verite_demo.json`, puis `python -m scripts.evaluate ao.pdf verite.json` |
| Toutes les exigences éliminatoires détectées | Champ `eliminatoires_oubliees` du rapport |
| 3 à 5 utilisateurs réels | Profils proches de leurs entreprises |
| Démo complète 10 fois, avec Docker, sur la machine de démo | Répétition manuelle |
| Mesure avant/après | Chronométrer aussi le travail manuel |
