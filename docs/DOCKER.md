# Lancement local avec Docker Compose

## Prérequis
- Docker Engine + Docker Compose (Docker Desktop sur Windows, avec WSL2 activé).
- Sur Windows : activer `VirtualMachinePlatform` (PowerShell admin : `wsl --install`, puis redémarrer),
  installer Docker Desktop avec le backend **WSL 2**.
- Copier `.env.example` vers `.env` si un LLM externe est souhaité. **Ne jamais committer `.env` ni de clé API.**
- Sur une connexion lente, prévoir du temps pour le premier build (téléchargement des wheels Python) ;
  le `Dockerfile` installe les dépendances avec `uv` (téléchargements parallèles).

## Commandes
```bash
docker compose up --build
# http://127.0.0.1:8000
```

`Dockerfile` :
- `python:3.12-slim` + Tesseract (`fra`, `ara`, `eng`) + bibliothèques WeasyPrint ;
- `uv pip install --system` pour les dépendances Python ;
- `USER safqatek` (non-root) ; volume `safqatek-data` monté sur `/app/data` ;
- `CMD uvicorn app.main:app --host 0.0.0.0 --port 8000`.

Sur Vercel, Tesseract n'est pas présent ; la démonstration pré-calculée
(`samples/demo_extraction.json`, `mode="precalcule"`) ne dépend ni d'OCR ni de LLM.
Le repli PDF par PyMuPDF prend le relais si WeasyPrint échoue.

## Validation de la répétition « 10 fois sans erreur »
`python -m scripts.rehearse_http 10 8765` lance exactement la commande `uvicorn` du `CMD`
sur un port libre, avec une base temporaire, et vérifie à chaque passage : page d'accueil,
démo pré-calculée, upload PDF → analyse → matrice → écarts → trame → export PDF et DOCX.

Résultats enregistrés dans `samples/terrain/rapports/repetitions.json` :
- **10/10** en mode `demo` (équivalent Vercel, sans LLM) ;
- **10/10** en mode `llm` (Groq `openai/gpt-oss-120b`, cache par fenêtre).

**Validé sur le PC de démo** (Docker Desktop 4.103, WSL 2) :
- `docker compose up --build` : image construite, conteneur `Up` sur `127.0.0.1:8000` ;
- démo pré-calculée `mode="precalcule"` : `/`, `/ui/tenders/1`, matrice, écarts, exports PDF/DOCX `200` ;
- upload réel de `samples/cps_demo_fictif.pdf` en `mode="llm"` (Groq, `.env` local non commité) :
  statut `termine`, exports PDF/DOCX `200`, trame `200` ;
- répétition complète **10/10** contre le conteneur :
  `REHEARSE_URL=http://127.0.0.1:8000 python -m scripts.rehearse_http 10 8765`
  (15,68 s au total, mode `llm`), résultats dans `samples/terrain/rapports/repetitions_docker.json`.

`scripts/rehearse_http.py` accepte `REHEARSE_URL` pour cibler un serveur déjà lancé (conteneur
Docker) au lieu de démarrer son propre `uvicorn`. Sans `REHEARSE_URL`, il teste la commande `CMD`
directement sur un port libre.
