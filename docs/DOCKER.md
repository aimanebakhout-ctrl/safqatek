# Lancement local avec Docker Compose

## Prérequis
- Docker Engine + Docker Compose (Docker Desktop sur Windows, avec WSL2 activé).
- Copier `.env.example` vers `.env` si un LLM externe est souhaité. **Ne jamais committer `.env` ni de clé API.**

## Commandes
```bash
docker compose up --build
# http://127.0.0.1:8000
```

`Dockerfile` :
- `python:3.12-slim` + Tesseract (`fra`, `ara`, `eng`) + bibliothèques WeasyPrint ;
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

**Reste à faire sur la machine de démonstration** (aucun démon Docker disponible sur la machine
de développement) : exécuter `docker compose up --build` puis `python -m scripts.rehearse_http 10 8765`.
