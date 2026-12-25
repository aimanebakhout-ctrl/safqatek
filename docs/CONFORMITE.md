# Conformité au cahier des charges v1.1

**Le code couvre les fonctions ; la recette automatisée de la section 13 est exécutée sur
3 appels d'offres réels de tailles différentes (8, 22 et 95 pages) + 1 scan, du PDF à
l'export, et validée sur Docker Compose.**
Restent à réaliser par l'équipe : les sessions avec 3 à 5 utilisateurs réels et la mesure
avant/après. Les limites de qualité mesurées (rappel sur le dossier de 95 pages et sur le
scan) sont détaillées ci-dessous.

## Fait dans le code

| Exigence | État |
|---|---|
| Upload, texte natif / OCR, redressement et seuillage adaptatif | Fait (Tesseract `fra+ara+eng`, testé sur scan image seule) |
| Fenêtres avec chevauchement, schéma strict, dédoublonnage | Fait ; découpage adaptatif des fenêtres sur quota 413 |
| Nouvelle tentative si un extrait échoue (7.1) | Fait |
| Filet de sécurité éliminatoire | Fait : phrases explicites « sera éliminé / rejeté » récupérées avec citation vérifiée |
| Vérification des extraits, nombres et date limite exacts | Fait |
| Sources de l'en-tête et des critères | Fait |
| Forme de la caution (R4) | Fait pour bancaire, chèque, espèces |
| Taux d'extraits non confirmés | Fait (application et `scripts/evaluate.py`) |
| Règles R1 à R7, avec tests | Fait (58 tests `pytest`) |
| 2 profils de test, formulaire, suppression | Fait |
| Matrice, écarts, validation humaine, journal | Fait |
| Trame du mémoire | Fait, remplie par le code (voir écarts) |
| Export PDF et DOCX | Fait ; repli PyMuPDF si WeasyPrint indisponible (Vercel) |
| Secours si l'API LLM tombe | Cache par fenêtre : rejoue un dossier **déjà analysé** ; démo pré-calculée `mode="precalcule"` |
| Mesure | Chronomètre et `scripts/evaluate.py` (précision, rappel, `structured_params`) |
| Purge des données | `scripts/purge.py` |
| Démo 10× sans erreur | Fait : **10/10** en mode `demo` et **10/10** en mode `llm` (`samples/terrain/rapports/repetitions.json`) |
| Docker Compose | Validé sur le PC de démo : `docker compose up --build` OK, conteneur `Up`, **10/10** répétitions HTTP contre le conteneur (`samples/terrain/rapports/repetitions_docker.json`) |

## Recette terrain automatisée (§13)

Archives, vérité terrain relevée à la main et rapports détaillés dans `samples/terrain/`.
4 PDF de tailles différentes, tous issus d'appels d'offres publics marocains (`tanmia.ma`, `apdn.ma`) :

| Dossier | Pages | Précision | Rappel | `structured_params` | Extraits non confirmés | Éliminatoires oubliées | `date_limite` | Sans source | PDF / DOCX |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| `ao_01` RC AMMS UMMS/01/2025 | 8 | 0,667 | 1,000 | 4/5 | 0,083 | 0 / 5 | non renseignée dans l'AO | 0 | 200 / 200 |
| `ao_02` COSPE_MA_001/2025 | 22 | 0,421 | 1,000 | 2/3 | 0,053 | 0 / 6 | `2025-04-14T12:00` (vérifiée) | 0 | 200 / 200 |
| `ao_03` APDN Souk Jebha 37-15 | 95 | 0,208 | 0,556 | 5/7 | 0,125 | 2 / 7 (`situation fiscale régulière`, `moins de 60 points`) | absente du PDF | 0 | 200 / 200 |
| `scan_04` (image seule, dérivé de `ao_01`) | 8 | 0,667 | 0,750 | 1/5 | 0,111 | 2 / 6 (`CNSS`, `registre de commerce`) | non renseignée dans l'AO | 0 | 200 / 200 |

Méthode : Groq `openai/gpt-oss-120b` via l'API compatible OpenAI, `WINDOW_SIZE=5` avec
découpage adaptatif sur erreur de quota 413, cache par fenêtre, score par
`scripts.evaluate.score`. Les 33 exigences des checklists `verite_*.json` ont toutes été
vérifiées mot pour mot dans leur PDF source. « Précision » = exigences de la vérité terrain
retrouvées / exigences extraites ; « rappel » = retrouvées / attendues.

Durées d'un premier passage **sans cache** : 151 s (`ao_01`, 8 p.), 34,4 s (`ao_02`, 22 p.),
141,9 s (`scan_04`, 8 p. avec OCR). Avec cache chaud : 0,1–0,2 s pour les AO natifs,
37 s pour le scan (OCR rejoué à chaque lecture), 10,4 s pour `ao_03` (95 p., cache constitué
par passages successifs ; son premier passage complet sans cache n'a pas été chronométré).

**Écarts honnêtes** :
- `ao_03` (95 p.) est désormais **mesuré** (précision 0,208, rappel 0,556, 5/7 paramètres,
  2 éliminatoires oubliées sur 7, 0 sans source, exports PDF/DOCX 200). Le palier gratuit
  Groq plafonne à 8 000 tokens/minute (`413`, découpage adaptatif) et applique des `429`
  avec `retry-after` longs ; le cache par fenêtre a permis d'aboutir, mais la couverture
  reste faible sur ce dossier long : 4 exigences sur 9 manquent
  (`situation fiscale régulière`, `bordereaux de CNSS des trois derniers mois`,
  `Références des travaux similaires`, `moins de 60 points`).
- Sur les 2 AO natifs courts, toutes les exigences éliminatoires de la vérité terrain sont détectées.
- Sur le scan reconstitué, 2 exigences éliminatoires (`CNSS`, `registre de commerce`) sont
  manquées : l'OCR sur pages inclinées et bruitées reste le point faible. Ce scan est un
  **dérivé image-seul d'un AO réel** (0 caractère natif), pas un original papier scanné.
- Aucune exigence publiée sans source (`sans_source = 0` sur les 4 dossiers mesurés).
- Sur Vercel, Tesseract/OCR n'est pas disponible ; la démonstration `mode="precalcule"`
  (`samples/demo_extraction.json`) n'en a pas besoin.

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
| 3 à 5 utilisateurs réels | Protocole + questionnaire prêts dans `docs/TERRAIN.md` ; profils proches de leurs entreprises |
| Mesure avant/après | Chronométrer aussi le travail manuel ; publier les mesures avec `n = 3 à 5`, sans extrapolation |
| Variables LLM sur Vercel | **Fait** : projet Vercel `safqatek` lié au dépôt, 8 variables configurées, déploiement automatique sur `main` ; production `https://safqatek-seven.vercel.app` vérifiée (voir `docs/VERCEL.md`) |
