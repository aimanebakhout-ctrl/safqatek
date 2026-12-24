# Archives de recette terrain (§13 CDC v1.1)

Quatre PDF, trois tailles + un scan, tous dérivés d'appels d'offres publics marocains réels
téléchargés sur les portes ouvertes `tanmia.ma` et `apdn.ma` :

| Fichier | Pages | Nature | Source |
|---|---:|---|---|
| `ao_01_rc_amms_umms_01_2025_8p.pdf` | 8 | natif | `tanmia.ma` — RC AMMS, UMMS/01/2025 (matériel médical) |
| `ao_02_cospe_ma_001_2025_22p.pdf` | 22 | natif | `tanmia.ma` — COSPE_MA_001/2025 (fourniture bureau) |
| `ao_03_apdn_souk_jebha_37_15_95p.pdf` | 95 | natif | `apdn.ma` — DCT/AMENAG-SOUK JEBHA/CH/37-15 |
| `scan_04_rc_amms_umms_01_2025_8p.pdf` | 8 | **image seule** (0 caractère natif) | **scan reconstitué** depuis `ao_01` : rendu 160 dpi en niveaux de gris, inclinaison ±1,5–1,8° et bruit léger sur les pages 4, 5 et 8 |

Les URL exactes figurent dans chaque `verite_*.json`. Les checklists « vérité terrain »
ont été relevées manuellement page par page (`page`, `mots`, `eliminatoire`, `params`).
Le scan conserve la même pagination que `ao_01`, donc la même vérité terrain
(`verite_scan_04_rc_amms.json`) s'applique.

Les rapports chiffrés (précision, rappel, `structured_params`, extraits non confirmés,
exigences éliminatoires oubliées, durées, exports) sont dans `rapports/`.
Le protocole pour les 3 à 5 utilisateurs réels est dans `docs/TERRAIN.md`.
