"""Crée un appel d'offres FICTIF mais réaliste (RC + CPS, texte natif) pour tester Safqatek.

Sortie : samples/cps_rc_demo_realiste.pdf (5 pages, texte sélectionnable, sans OCR).
"""
from pathlib import Path

import pymupdf

WIDTH, HEIGHT = 595, 842
LEFT, RIGHT = 56, 539
TOP, BOTTOM = 64, 790
FONT, BOLD = "helv", "hebo"

PAGE_HEADER = "Royaume du Maroc - Commune fictive de Démonstration - ÉCHANTILLON FICTIF"

PAGES = [
    [
        ("h1", "ROYAUME DU MAROC"),
        ("h2", "Commune fictive de Démonstration"),
        ("p", "ÉCHANTILLON FICTIF - à des fins de test uniquement."),
        ("spacer", 12),
        ("h1", "Règlement de Consultation (RC)"),
        ("h1", "et Cahier des Prescriptions Spéciales (CPS)"),
        ("spacer", 8),
        ("p", "Appel d'offres ouvert n° 01/2027/DEMO."),
        ("p", "Maître d'ouvrage : Commune fictive de Démonstration."),
        ("p", "Objet : Refonte du portail web et maintenance."),
        ("p", "La date limite de dépôt des plis est fixée au 15/02/2027 à 10h00."),
        ("spacer", 16),
        ("h2", "Sommaire"),
        ("p", "Règlement de Consultation (RC) : pages 2 et 3."),
        ("p", "Cahier des Prescriptions Spéciales (CPS) : pages 4 et 5."),
        ("spacer", 16),
        ("p", "Ce document est fictif et généré pour la démonstration de Safqatek. "
              "Toute ressemblance avec un appel d'offres réel serait fortuite."),
    ],
    [
        ("h1", "Règlement de Consultation (RC)"),
        ("h3", "Article 1 - Objet de la consultation"),
        ("p", "La présente consultation porte sur la refonte du portail web de la Commune "
              "fictive de Démonstration et sur la maintenance applicative associée. "
              "Le présent règlement fixe les conditions de participation et d'évaluation "
              "des propositions."),
        ("h3", "Article 2 - Conditions de participation"),
        ("p", "La consultation est ouverte aux personnes morales. Les pièces à produire sont "
              "énumérées à l'article 3 ci-après. La langue de la consultation est le français."),
        ("h3", "Article 3 - Pièces administratives"),
        ("p", "Le dossier administratif comprend les pièces suivantes :"),
        ("p", "Le concurrent retenu doit fournir une attestation fiscale délivrée depuis "
              "moins d'un an."),
        ("p", "Le concurrent retenu doit fournir une attestation de la CNSS délivrée depuis "
              "moins d'un an."),
        ("p", "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement "
              "de l'offre."),
        ("p", "Les documents sont rédigés en français et les montants sont exprimés en "
              "dirhams marocains (MAD)."),
    ],
    [
        ("h1", "Règlement de Consultation (RC) - suite"),
        ("h3", "Article 4 - Références professionnelles"),
        ("p", "Le concurrent doit présenter au moins 2 références d'un montant minimal de "
              "500 000 DH réalisées durant les 5 dernières années."),
        ("p", "Ces références concernent des prestations similaires de développement ou de "
              "maintenance de portails web."),
        ("h3", "Article 5 - Mémoire technique et critères d'attribution"),
        ("p", "Le mémoire technique doit obligatoirement comprendre le programme de "
              "formation des utilisateurs. Il est évalué selon les critères suivants :"),
        ("p", "Critère : Méthodologie proposée : 40 points."),
        ("p", "Critère : Références et expérience : 30 points."),
        ("p", "Critère : Moyens humains : 30 points."),
    ],
    [
        ("h1", "Cahier des Prescriptions Spéciales (CPS)"),
        ("h3", "Article 1 - Objet et périmètre"),
        ("p", "Le présent cahier décrit les spécifications techniques de la refonte du portail "
              "web et de sa maintenance. Le périmètre comprend la conception, le développement, "
              "la mise en service et l'accompagnement au changement."),
        ("h3", "Article 2 - Spécifications fonctionnelles"),
        ("p", "Le portail comporte un espace public d'information, un espace agent sécurisé, "
              "un moteur de recherche, un module de publication d'actualités et un tableau de "
              "bord de suivi des demandes. L'interface est responsive et accessible."),
        ("h3", "Article 3 - Architecture et technologies"),
        ("p", "La solution retenue s'appuie sur une architecture web modulaire, une base de "
              "données relationnelle et des interfaces de programmation documentées. "
              "Les composants sont déployés dans un environnement infogéré avec des "
              "sauvegardes régulières."),
    ],
    [
        ("h1", "Cahier des Prescriptions Spéciales (CPS) - suite"),
        ("h3", "Article 4 - Livrables"),
        ("p", "Les livrables comprennent le dossier d'architecture, le code source documenté, "
              "le guide d'administration, le manuel d'utilisation, le support de formation et "
              "le rapport de mise en service."),
        ("h3", "Article 5 - Sécurité et continuité"),
        ("p", "Le système intègre une gestion des habilitations, un chiffrement des échanges, "
              "une journalisation des opérations sensibles et une procédure de reprise après "
              "incident. Les sauvegardes sont contrôlées périodiquement."),
        ("h3", "Article 6 - Réception et réversibilité"),
        ("p", "À l'issue des tests de mise en service, un procès-verbal de réception est "
              "établi. Le titulaire remet les éléments nécessaires à la reprise de la "
              "maintenance par un tiers ou par les services de la Collectivité."),
        ("h3", "Article 7 - Confidentialité et propriété"),
        ("p", "Les données de la Collectivité restent sa propriété. Le titulaire s'engage à "
              "préserver leur confidentialité et à restituer l'ensemble des éléments à la "
              "fin du marché."),
    ],
]


def wrap(text: str, fontsize: float, fontname: str, max_width: float) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if pymupdf.get_text_length(candidate, fontname=fontname, fontsize=fontsize) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def build(target: Path) -> None:
    doc = pymupdf.open()
    total = len(PAGES)
    for index, blocks in enumerate(PAGES, start=1):
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.insert_text((LEFT, 38), PAGE_HEADER, fontsize=8, fontname=FONT)
        y = TOP
        for kind, value in blocks:
            if kind == "spacer":
                y += value
                continue
            if kind == "h1":
                size, name, lead, before, after = 17, BOLD, 22, 4, 8
            elif kind == "h2":
                size, name, lead, before, after = 14, BOLD, 19, 10, 6
            elif kind == "h3":
                size, name, lead, before, after = 12, BOLD, 17, 12, 4
            else:
                size, name, lead, before, after = 10.5, FONT, 15.5, 2, 5
            y += before
            for line in wrap(value, size, name, RIGHT - LEFT):
                if y + lead > BOTTOM:
                    raise RuntimeError(f"Page {index} pleine avant la fin du contenu.")
                page.insert_text((LEFT, y + size), line, fontsize=size, fontname=name)
                y += lead
            y += after
        page.insert_text((LEFT, 815), f"Échantillon fictif - Safqatek - Page {index}/{total}",
                         fontsize=8, fontname=FONT)
    doc.save(target)
    doc.close()


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "samples" / "cps_rc_demo_realiste.pdf"
    build(out)
    print(out)
