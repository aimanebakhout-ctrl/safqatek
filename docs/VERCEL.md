# Déploiement sur Vercel

Le dépôt `aimanebakhout-ctrl/safqatek` est lié au projet Vercel **`safqatek`**
(compte `aimanebakhout-ctrl`, plan Hobby, framework FastAPI) ; tout push sur `main`
redéploie automatiquement la production. Ne jamais écrire de clé API dans le dépôt.

## Déploiement en place

- URL de production : **https://safqatek-seven.vercel.app**
- Les 8 variables ci-dessous sont configurées dans le projet (valeurs sensibles non
  recopiées ici). `LLM_API_KEY` est une clé Groq ; en cas de fuite ou de collage dans une
  conversation, la révoquer et la remplacer dans **Settings → Environment Variables**.
- `https://safqatek-aimanebakhout-ctrl.vercel.app` renvoie vers la page de connexion Vercel
  (alias non exploitable) et `https://safqatek.vercel.app` appartient à un autre compte :
  utiliser `safqatek-seven.vercel.app`.
- Vérifié le 2026-12-25 sur la production : `GET /` 200, `/tenders/1/status`
  `termine` / `mode=precalcule`, matrice 5 lignes, exports PDF (`%PDF-`) et DOCX (`PK`)
  200, upload de `samples/cps_demo_fictif.pdf` → `202`, statut `termine` en ~4 s en
  `mode=llm`, matrice 4 lignes, exports 200.

## Variables d'environnement (Production)

| Variable | Valeur | Rôle |
|---|---|---|
| `ALLOWED_HOSTS` | `<ton-domaine>.vercel.app,localhost,127.0.0.1` | Hôtes autorisés (`Invalid host header` sinon) |
| `LLM_PROVIDER` | `openai` (ou `demo` sans LLM) | `openai` = API compatible OpenAI ; toute autre valeur = extraction par mots-clés |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` | Exemple : Groq |
| `LLM_API_KEY` | *(secret, à saisir uniquement dans Vercel)* | Requis si `LLM_PROVIDER=openai` |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Modèle vérifié avec Groq |
| `WINDOW_SIZE` | `2` (Groq gratuit : 8 000 tokens/minute) | Pages par fenêtre LLM |
| `LLM_CACHE` | `true` | Cache par fenêtre (secours + coût) |
| `LLM_VISION` | `false` | `openai/gpt-oss-120b` n'accepte pas les images |
| `OCR_LANGS` | `fra+ara` | Utile seulement si Tesseract est présent |
| `CONFIDENCE_MIN` | `0.6` | Seuil de confiance |
| `FUZZY_MIN` | `85` | Seuil de correspondance floue |

## Limites de Vercel (déjà gérées par le code)

- **Pas de Tesseract/OCR** sur Vercel : les PDF texte natif fonctionnent ; la démo
  `mode="precalcule"` (`samples/demo_extraction.json`) ne dépend ni d'OCR ni de LLM.
- **Système de fichiers en lecture seule** : `DATA_DIR` bascule automatiquement sur `/tmp` ;
  SQLite y est éphémère (la base de démo est re-seedée au démarrage).
- **WeasyPrint indisponible** : l'export PDF bascule sur le repli PyMuPDF.
- **Quota Groq gratuit** : `413` (fenêtre trop grande) → découpage adaptatif automatique ;
  `429` avec attente longue → message « Quota LLM épuisé ». Une clé à palier supérieur évite ce cas.

## Vérification après déploiement

1. `GET /` → 200.
2. `GET /tenders/1/status` → `{"status":"termine","mode":"precalcule",...}`.
3. `GET /tenders/1/export?profile_id=1` → PDF (`%PDF`), `...&format=docx` → DOCX (`PK`).
4. Déposer un PDF natif depuis l'interface → statut `termine`, mode `llm`.
