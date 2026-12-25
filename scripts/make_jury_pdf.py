"""Creates the FICTITIOUS 3-page tender used for the live jury demo (PyMuPDF only)."""
from pathlib import Path

import pymupdf

PAGES = [
    ["ÉCHANTILLON FICTIF - démonstration devant jury - usage de test uniquement.",
     "Appel d'offres ouvert n° 02/2027/JURY.",
     "Maître d'ouvrage : Commune fictive de Démonstration.",
     "Objet : Refonte du portail web et maintenance.",
     "La date limite de dépôt des plis est fixée au 15/03/2027 à 10h00."],
    ["Le concurrent doit fournir une attestation fiscale délivrée depuis moins d'un an.",
     "Le concurrent doit fournir une attestation de la CNSS délivrée depuis moins d'un an.",
     "Le cautionnement provisoire est de 20 000,00 DH, sous peine d'élimination de l'offre.",
     "Le concurrent doit fournir un registre de commerce délivré depuis moins d'un an."],
    ["Le concurrent doit présenter au moins 2 références d'un montant minimal",
     "de 500 000 DH réalisées durant les 5 dernières années.",
     "Critère : Méthodologie proposée : 40 points.",
     "Critère : Références et expérience : 30 points.",
     "Critère : Moyens humains : 30 points."],
]

if __name__ == "__main__":
    doc = pymupdf.open()
    for lines in PAGES:
        page = doc.new_page(width=595, height=842)
        y = 72
        for line in lines:
            page.insert_text((50, y), line, fontsize=11, fontname="helv")
            y += 24
    target = Path(__file__).resolve().parent.parent / "samples" / "demo_jury_safqatek.pdf"
    doc.save(target)
    doc.close()
    print(target)
