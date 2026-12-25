# Reste à faire

Fait : vrai LLM (Groq `openai/gpt-oss-120b`), 3 AO publics réels (8, 22 et 95 pages) + 1 scan
image seule, évalués avec vérité terrain manuelle (précision, rappel, `structured_params`),
10 répétitions sans erreur, et `docker compose up --build` + 10 répétitions contre le
conteneur sur le PC de démo. Voir `docs/CONFORMITE.md`, `docs/DOCKER.md` et `samples/terrain/`.

1. **3 à 5 utilisateurs réels** : faire passer le protocole `docs/TERRAIN.md` avec un profil
   proche de leur entreprise et consigner les mesures avant/après (taille d'échantillon `n`).
2. **Variables LLM sur Vercel** : à configurer dans le compte Vercel (aucune clé dans le
   dépôt) ; valeurs exactes et limites dans `docs/VERCEL.md`.
3. **Qualité d'extraction** : rappel parfait sur `ao_01`/`ao_02`, mais faible sur `ao_03`
   (rappel 0,556 ; 2 éliminatoires oubliées sur 7) et sur le scan reconstitué
   (rappel 0,750 ; 2 éliminatoires oubliées sur 6 : `CNSS`, `registre de commerce`).
   Pistes : relever puis compléter les exigences manquées sur les dossiers longs, améliorer
   le prétraitement OCR (inclinaison, bruit) et la vérification des citations.
4. **Calibrer** `FUZZY_MIN`, `CONFIDENCE_MIN` et les délais à partir des retours utilisateurs.
5. **Valider les règles R2, R3, R6** avec une personne qui répond à des appels d'offres.
