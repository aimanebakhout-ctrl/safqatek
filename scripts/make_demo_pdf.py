"""Creates a FICTITIOUS tender used for demos and tests."""
from pathlib import Path

from weasyprint import HTML

PAGES = [
    ["ÉCHANTILLON FICTIF — à des fins de test uniquement.",
     "Appel d'offres ouvert n° 01/2027/DEMO.",
     "Maître d'ouvrage : Commune fictive de Démonstration.",
     "Objet : Refonte du portail web et maintenance.",
     "La date limite de dépôt des plis est fixée au 15/02/2027 à 10h00."],
    ["Le concurrent retenu doit fournir une attestation fiscale délivrée depuis moins d'un an.",
     "Le concurrent retenu doit fournir une attestation de la CNSS délivrée depuis moins d'un an.",
     "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement de l'offre."],
    ["Le concurrent doit présenter au moins 2 références d'un montant minimal de 500 000 DH "
     "réalisées durant les 5 dernières années.",
     "Le prestataire doit assurer une formation des utilisateurs.",
     "Critère : Méthodologie proposée : 40 points.",
     "Critère : Références et expérience : 30 points.",
     "Critère : Moyens humains : 30 points."],
]

if __name__ == "__main__":
    body = "".join(
        '<div style="break-after: page">' + "".join(f"<p>{line}</p>" for line in lines) + "</div>"
        for lines in PAGES)
    target = Path(__file__).resolve().parent.parent / "samples" / "cps_demo_fictif.pdf"
    HTML(string=f'<body style="font: 12pt sans-serif">{body}</body>').write_pdf(target)
    print(target)
