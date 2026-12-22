# Safqatek

Analyse d'appels d'offres publics marocains : lecture du PDF, matrice de conformité, rapport
d'écarts, trame de mémoire et export PDF ou Word. **Le LLM extrait, le code vérifie, l'humain valide.**

## Démarrage avec Docker

```bash
cp .env.example .env
docker compose up --build
```
Ouvrir http://localhost:8000 et charger `samples/cps_demo_fictif.pdf`.

## Démarrage sans Docker

Il faut Python 3.11 ou plus, Tesseract (`fra`, `ara`) et les
[dépendances de WeasyPrint](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
python -m pytest -q              # tests
```

## Brancher un vrai LLM

Par défaut, `LLM_PROVIDER=demo` extrait par mots-clés, **sans LLM**. Pour de vrais dossiers, dans `.env` :

```
LLM_PROVIDER=openai
LLM_BASE_URL=...   # toute API compatible OpenAI, ou un modèle local
LLM_API_KEY=...
LLM_MODEL=...
```
Seul le texte (ou l'image) de l'appel d'offres est envoyé. Le profil PME n'est jamais transmis.

## Mesurer et purger

```bash
python -m scripts.evaluate samples/cps_demo_fictif.pdf samples/verite_demo.json
python -m scripts.purge --yes   # serveur arrêté
```
Les réponses du LLM sont gardées dans `data/cache` (`LLM_CACHE=true`) ; la purge les supprime.

## Répétition de la démo

```bash
python -m scripts.rehearse samples/cps_demo_fictif.pdf
```
Enchaîne 10 fois l'analyse, la matrice et les exports. Ne remplace pas la répétition à l'écran.

## Organisation

| Fichier | Rôle |
|---|---|
| `app/ingestion.py` | Texte natif, OCR |
| `app/llm.py`, `app/extraction.py` | Fournisseurs, fenêtres, validation, dédoublonnage |
| `app/verification.py` | Extraits et nombres |
| `app/rules.py` | Règles R1 à R7 |
| `app/services.py`, `app/main.py` | Traitements, API REST, pages HTMX |
| `docs/CONFORMITE.md` | Couverture du cahier des charges |
| `docs/ROADMAP.md` | Ce qui reste à faire |

Documentation interactive de l'API : http://localhost:8000/docs (nécessite Internet).

## Écarts assumés avec la v1.1

- Attestations fiscale et CNSS, registre de commerce : traités comme pièces demandées à l'attributaire
  (lecture du décret 2-22-431, **à confirmer** pour chaque règlement de consultation).
- La trame du mémoire est remplie par le code, sans LLM, pour respecter la confidentialité.
- Les documents et références se saisissent dans le formulaire de profil.

## Avant toute utilisation réelle

Aucun compte ni mot de passe : ne pas exposer l'application sur un réseau. Vérifier l'ordre des
classes de qualification (`CLASS_ORDER`) et les délais estimés (`app/config.py`).
