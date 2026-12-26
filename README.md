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

## Démonstration prête à l'emploi

Au premier démarrage (base vide), `app/demo.py` crée l'analyse `01/2027/DEMO` à partir de
`samples/cps_demo_fictif.pdf` et de `samples/demo_extraction.json` : toutes les citations sont
revérifiées sur les pages du PDF avant enregistrement. Le lien `/ui/tenders/1` affiche donc
directement la matrice, les écarts, la trame du mémoire, le journal et les exports, sans clé
LLM et sans dépendre d'un stockage persistant (utile sur Vercel où `/tmp` est éphémère).

`ALLOWED_HOSTS` doit inclure le domaine public (ex. `ALLOWED_HOSTS=safqatek-seven.vercel.app`, production du projet Vercel `safqatek` — voir `docs/VERCEL.md`).

### PDF de test RC + CPS (fictif, 5 pages)

`samples/cps_rc_demo_realiste.pdf` (généré par `python -m scripts.make_cps_rc_demo`) est un
appel d'offres fictif `01/2027/DEMO` avec RC et CPS en texte natif sélectionnable. Il reprend
le jeu d'exigences de la démo : attestation fiscale et attestation CNSS de moins d'un an,
cautionnement provisoire de 20 000,00 DH éliminatoire, 2 références ≥ 500 000 DH sur 5 ans,
formation des utilisateurs, et critères du mémoire technique 40/30/30. Résultat attendu en
analyse LLM : 5 exigences, 0 extrait non confirmé, 3 critères vérifiés et 5 lignes de matrice
par profil.

## Mesurer et purger

```bash
python -m scripts.evaluate samples/cps_demo_fictif.pdf samples/verite_demo.json
python -m scripts.purge --yes   # serveur arrêté
```
Les réponses du LLM sont gardées dans `data/cache` (`LLM_CACHE=true`) ; la purge les supprime.

## Répétition de la démo

```bash
python -m scripts.rehearse_http 10 8765
```
Enchaîne 10 fois le parcours complet sur HTTP (serveur `uvicorn`, la commande exacte du `CMD`
Docker) : démo pré-calculée, upload, analyse, matrice, écarts, trame et exports PDF/DOCX.
Voir `docs/DOCKER.md` et `samples/terrain/rapports/repetitions.json`. Ne remplace pas la
répétition à l'écran ni `docker compose up --build` sur la machine de démo.

## Organisation

| Fichier | Rôle |
|---|---|
| `app/ingestion.py` | Texte natif, OCR |
| `app/llm.py`, `app/extraction.py` | Fournisseurs, fenêtres, validation, dédoublonnage |
| `app/verification.py` | Extraits et nombres |
| `app/rules.py` | Règles R1 à R7 |
| `app/services.py`, `app/main.py` | Traitements, API REST, pages HTMX |
| `app/demo.py`, `samples/demo_extraction.json` | Analyse de démonstration pré-calculée |
| `app/pdf_export.py` | Export PDF de secours sans bibliothèques système (PyMuPDF) |
| `docs/CONFORMITE.md` | Couverture du cahier des charges |
| `docs/ROADMAP.md` | Ce qui reste à faire |
| `docs/DOCKER.md`, `docs/TERRAIN.md`, `docs/VERCEL.md`, `docs/DEMO_JURY.md` | Déploiement Compose, protocole utilisateurs réels, variables Vercel, scénario de démo jury |
| `samples/terrain/` | AO réels archivés, scans, vérité terrain et rapports |

Documentation interactive de l'API : http://localhost:8000/docs (nécessite Internet).

## Écarts assumés avec la v1.1

- Attestations fiscale et CNSS, registre de commerce : traités comme pièces demandées à l'attributaire
  (lecture du décret 2-22-431, **à confirmer** pour chaque règlement de consultation).
- La trame du mémoire est remplie par le code, sans LLM, pour respecter la confidentialité.
- Les documents et références se saisissent dans le formulaire de profil.

## Avant toute utilisation réelle

Aucun compte ni mot de passe : ne pas exposer l'application sur un réseau. Vérifier l'ordre des
classes de qualification (`CLASS_ORDER`) et les délais estimés (`app/config.py`).
