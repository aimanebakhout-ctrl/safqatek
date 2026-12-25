# Démonstration devant jury

## Fichier à tester en direct

- **`samples/demo_jury_safqatek.pdf`** (copie sur le Bureau : `Safqatek-demo-jury.pdf`).
- 3 pages, **100 % fictif**, texte natif (aucun OCR), 5 exigences + 3 critères.
- URL de production : **https://safqatek-seven.vercel.app**
- Analyse en direct : ≈ 5 s en `mode=llm` (quota gratuit Groq). En cas de lenteur ou
  d'échec du quota, la démo pré-calculée `/ui/tenders/1` reste disponible instantanément.
- **Ne pas téléverser** `ao_03` (95 pages) ni le scan pendant la démo.

## Déroulé conseillé (6–8 min)

1. Ouvrir `https://safqatek-seven.vercel.app` (page d'accueil).
2. Cliquer **« Voir la démonstration complète (dossier fictif) »** → `/ui/tenders/1`.
   - Profil **Atlas Digital SARL (profil test)** → **« Vérifier la conformité »**.
   - Montrer l'en-tête (référence `01/2027/DEMO`, date limite `15/02/2027 10:00`),
     les **sources** (page + extrait), les **5 lignes** de matrice et le **rapport d'écarts**.
3. Revenir à l'accueil → **Choisir le fichier** `demo_jury_safqatek.pdf` → **« Lancer l'analyse »**.
   - Le dossier s'ouvre, la progression tourne, puis la page se recharge seule.
4. Résultat attendu pour le dossier live `02/2027/JURY` :
   - En-tête : **5 exigences**, **0 / 5 extrait non confirmé**, date limite
     **15/03/2027 10:00** (vérifiée page 1), analyse ≈ 5 s, mode LLM.
   - Sources de l'en-tête : référence, maître d'ouvrage, objet et date limite **vérifiés** ;
     3 critères d'attribution vérifiés (40 / 30 / 30 points).
5. La matrice s'affiche avec le profil **Atlas Digital SARL** :

   | Statut | Gravité | Règle | Ligne | Explication |
   |---|---|---|---|---|
   | **Conforme** | majeur | R2 | Attestation fiscale (moins d'un an) | Document fourni, émis il y a 60 jours |
   | **Expiré** | majeur | R3 | Attestation CNSS (moins d'un an) | Document fourni mais émis il y a 500 jours |
   | **Conforme** | majeur | R2 | Registre de commerce (moins d'un an) | Document fourni récemment |
   | **Manquant** | **éliminatoire** | R4 | Cautionnement provisoire 20 000,00 DH | Aucune caution au profil → **écart éliminatoire** |
   | **Conforme** | éliminatoire | R5 | 2 références ≥ 500 000 DH sur 5 ans | 2 références au profil : 650 000 et 900 000 DH |

   Point clé à commenter : la **caution manquante est signalée éliminatoire** (R4) ;
   le rapport d'écarts la place en premier, avec CNSS expirée (R3).
   Le modèle a classé la ligne « références » comme éliminatoire ; pour ce profil elle
   est vérifiée **conforme**.
6. Ouvrir **« Source : page 2 »** puis **« Voir la page du PDF »** pour montrer que
   chaque affirmation est traçable dans le document.
7. **Validation humaine** : sur une ligne, changer le statut et/ou saisir un commentaire,
   puis cliquer **Confirmer**, **Corriger** ou **Rejeter** → le **journal des corrections**
   se met à jour (preuve du contrôle humain).
8. Montrer la **Trame du mémoire technique**, puis **Exporter en PDF** et **Exporter en Word**.

## Ce que l'on explique au jury

- **Le LLM extrait, le code vérifie, l'humain valide** : le modèle propose des exigences
  avec citation ; le code vérifie la citation mot pour mot dans la page et recalcule les
  montants, dates et paramètres ; l'utilisateur confirme ou corrige.
- **Traçabilité** : chaque ligne a une page et un extrait ; une exigence non vérifiable
  est affichée « À vérifier », jamais supprimée ni inventée.
- **Règles déterministes R1–R7** : la matrice compare l'exigence au profil (documents,
  dates de validité, montants, références, qualification). Résultat : Conforme,
  Non conforme, Manquant, Expiré ou À vérifier.
- **Confidentialité** : seul le PDF de l'appel d'offres est envoyé au LLM ; le profil de
  l'entreprise n'est jamais transmis.
- **Secours** : cache par fenêtre et dossier de démonstration pré-calculé si le LLM est
  indisponible ou si le quota gratuit est atteint.

## Chiffres à citer (mesurés, honnêtes)

- **58 / 58 tests** `pytest` (fichier `.github/workflows/tests.yml`).
- **3 AO réels + 1 scan image seule** avec vérité terrain manuelle :

  | Dossier | Pages | Précision | Rappel | Paramètres |
  |---|---:|---:|---:|---:|
  | `ao_01` RC AMMS | 8 | 0,667 | 1,000 | 4/5 |
  | `ao_02` COSPE | 22 | 0,421 | 1,000 | 2/3 |
  | `ao_03` APDN Souk Jebha | 95 | 0,208 | 0,556 | 5/7 |
  | `scan_04` (dérivé image seule) | 8 | 0,667 | 0,750 | 1/5 |

- **10 / 10 répétitions HTTP** sans erreur (dont 10/10 contre le conteneur Docker).
- **Vercel** vérifié : démo pré-calculée + upload réel en `mode=llm`.
- Limites assumées : rappel faible sur `ao_03` et sur le scan (2 éliminatoires manquées
  sur chacun) ; `scan_04` est un scan reconstitué, pas une feuille papier ; les sessions
  avec **3 à 5 utilisateurs réels** et la mesure avant/après restent à faire ; sur Vercel,
  pas d'authentification et stockage `/tmp` éphémère.

## Si un imprévu arrive pendant la démo

- **Upload lent / erreur LLM / quota** : rester sur le dossier pré-calculé
  `https://safqatek-seven.vercel.app/ui/tenders/1` (aucune dépendance au LLM) et expliquer
  que le quota gratuit est limité ; le dossier live n'est pas nécessaire au récit.
- **Dossier live disparu** (stockage éphémère Vercel) : revenir à l'accueil et re-téléverser
  `demo_jury_safqatek.pdf`.
- **Pas d'Internet** : basculer sur Docker local `http://127.0.0.1:8000` (Docker Desktop
  démarré, `docker compose up -d`), dossier de démo pré-calculé. En local, l'upload
  fonctionne en mode hors ligne (mots-clés) sans LLM.
- **Ne jamais ouvrir** le terminal, `.env`, le tableau de bord Vercel ou Groq pendant la démo.

## Checklist 30 minutes avant

- [ ] Ouvrir `https://safqatek-seven.vercel.app` et se connecter à Internet.
- [ ] Ouvrir `/ui/tenders/1`, choisir Atlas Digital SARL, vérifier la matrice (5 lignes).
- [ ] S'authentifier mentalement au parcours : confirmation → correction → journal.
- [ ] Téléverser `demo_jury_safqatek.pdf` une fois et vérifier : `termine`, `mode=llm`, 5 exigences.
- [ ] Télécharger l'export PDF et l'export Word (ils partent dans `Téléchargements`).
- [ ] Démarrer Docker Desktop et vérifier `http://127.0.0.1:8000` en secours.
- [ ] Fermer les onglets sensibles (Vercel, Groq, `.env`), zoom et plein écran réglés.
