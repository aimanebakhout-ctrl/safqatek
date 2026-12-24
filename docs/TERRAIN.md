# Protocole de validation terrain (§13 CDC v1.1)

Objectif : faire tester Safqatek par **3 à 5 utilisateurs réels** avec **un profil proche de leur propre entreprise**
(pas uniquement les deux profils de test injectés au démarrage), et mesurer le travail manuel « avant » vs l'outil « après ».

## 1. Participants (à recruter)

| # | Entreprise / secteur | Rôle | Profil Safqatek à créer | Date | Durée |
|---|---|---|---|---|---|
| 1 | … | … | … | … | … |
| 2 | … | … | … | … | … |
| 3 | … | … | … | … | … |
| 4 | … | … | … | … | … |
| 5 | … | … | … | … | … |

Choisir des PME marocaines susceptibles de répondre à des marchés publics (BTP, fourniture, matériel médical,
services, imprimerie…), avec des tailles et niveaux de qualification différents.

## 2. Déroulé d'une session (≈ 20 min par personne)

1. **Avant (chronomètre)** : donner à l'utilisateur `samples/terrain/ao_01_rc_amms_umms_01_2025_8p.pdf` (8 pages)
   et lui demander de repérer à la main, sur le PDF seul, les pièces à fournir, le cautionnement, les références,
   le délai de validité et le seuil d'élimination. Noter `temps_avant_s` et la liste trouvée.
2. **Profil réel** : dans l'application → *Nouveau profil* → saisir la raison sociale, l'ICE, l'effectif,
   les qualifications et les documents réellement détenus par l'entreprise (attestation fiscale, CNSS,
   registre de commerce, caution, références avec montants et années).
3. **Analyse** : déposer le même PDF → attendre la fin → ouvrir la page du dossier.
4. **Lecture critique** : vérifier chaque ligne de la matrice, en particulier :
   - chaque exigence affichée porte-t-elle une **source/page** vérifiable ?
   - les montants, dates et seuils sont-ils exacts ?
   - toute exigence éliminatoire est-elle détectée ou marquée **À vérifier** ?
   - l'utilisateur corrige ce qui est faux via la **validation humaine** (confirmée / corrigée / rejetée) et
     le **journal de corrections** enregistre-t-il l'action ?
5. **Écarts & export** : consulter *Rapport d'écarts*, *Trame du mémoire*, télécharger le **PDF** et le **DOCX**.
6. **Après (chronomètre)** : noter `temps_apres_s` (analyse + relecture + correction), puis poser les questions.

## 3. Questionnaire (à remplir par chaque participant)

1. Secteur et effectif de l'entreprise :
2. Temps manuel « avant » : ___ min | Temps avec Safqatek « après » : ___ min
3. Exigences éliminatoires manquées à la main : ___ | manquées par l'outil : ___
4. Citations erronées ou non vérifiables : ___ (préciser lesquelles)
5. La matrice reflète-t-elle votre situation réelle ? ☐ oui ☐ partiellement ☐ non — pourquoi :
6. Avez-vous compris le statut « À vérifier » ? ☐ oui ☐ non
7. L'export PDF est-il présentable à un dirigeant ? ☐ oui ☐ non — remarques :
8. Quel est le principal manque pour utiliser l'outil sur un vrai AO de votre secteur ?
9. Recommanderiez-vous l'outil à un autre soumissionnaire ? note /10 : ___

## 4. Consignation des résultats

Rassembler les fiches remplies + les chronomètres dans `samples/terrain/rapports/utilisateurs/`.
Publier les mesures **telles que mesurées**, avec la taille de l'échantillon (`n = 3 à 5`), sans extrapolation.
Respecter l'anonymat si le participant le demande (initiales suffisent).

## 5. État actuel

Ce protocole est prêt à l'emploi ; **les sessions elles-mêmes restent à réaliser** (elles exigent de vraies
personnes et leurs données d'entreprise). Les tests d'intégration automatisés, eux, sont documentés dans
`docs/CONFORMITE.md` et `samples/terrain/rapports/`.
