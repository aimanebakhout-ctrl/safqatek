# Reste à faire

Fait : vrai LLM (Groq `openai/gpt-oss-120b`), 3 AO publics réels + 1 scan image seule,
vérité terrain manuelle, précision/rappel/`structured_params`, 10 répétitions sans erreur.
Voir `docs/CONFORMITE.md` et `samples/terrain/`.

1. **3 à 5 utilisateurs réels** : faire passer le protocole `docs/TERRAIN.md` avec un profil
   proche de leur entreprise et consigner les mesures avant/après (taille d'échantillon `n`).
2. **Docker Compose sur la machine de démo** : `docker compose up --build` puis
   `python -m scripts.rehearse_http 10 8765` (aucun démon Docker sur la machine de dev).
3. **Variables LLM sur Vercel** : à configurer par l'ami (aucune clé dans le dépôt public).
4. **Terminer `ao_03` (95 p.)** : vérité terrain prête, évaluation bloquée par le quota
   Groq (8 000 TPM / 429) ; relancer lorsque le quota sera rétabli ou avec un palier supérieur.
5. **OCR sur scans dégradés** : 2 exigences éliminatoires manquées sur le scan reconstitué
   (`CNSS`, `registre de commerce`) ; améliorer le prétraitement ou la résolution d'entrée.
6. **Calibrer** `FUZZY_MIN`, `CONFIDENCE_MIN` et les délais à partir des retours utilisateurs.
7. **Valider les règles R2, R3, R6** avec une personne qui répond à des appels d'offres.
