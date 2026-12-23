"""Word version of the report (optional deliverable of the spec)."""
import io

from docx import Document

from .services import ACTIONS


def _table(doc, header: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    for cell, text in zip(table.rows[0].cells, header):
        cell.text = text
    for row in rows:
        for cell, text in zip(table.add_row().cells, row):
            cell.text = text


def build(tender, profile, checks, gaps, alert, outline, corrections=None) -> bytes:
    doc = Document()
    doc.add_heading("Safqatek — Rapport de conformité", 0)
    deadline = tender.date_limite.strftime("%d/%m/%Y %H:%M") if tender.date_limite else "à vérifier"
    for line in (f"{tender.reference} — {tender.objet}", tender.maitre_ouvrage,
                 f"Date limite : {deadline}", f"Profil : {profile.raison_sociale}"):
        doc.add_paragraph(line)
    if tender.mode == "demo":
        doc.add_paragraph("Produit en mode démo (sans LLM) : liste possiblement incomplète.")
    if alert:
        doc.add_paragraph(f"⚠ {alert}")
    doc.add_heading("Écarts", 1)
    _table(doc, ["Statut", "Gravité", "Exigence", "Action"],
           [[c.statut, c.gravite, c.requirement.texte, ACTIONS[c.statut]] for c in gaps])
    doc.add_heading("Matrice complète", 1)
    _table(doc, ["Statut", "Exigence et justification", "Page", "Validation"],
           [[c.statut, f"{c.requirement.texte}\n{c.justification}", str(c.requirement.page),
             c.decision or "non validée"] for c in checks])
    doc.add_heading("Trame du mémoire technique", 1)
    for section in outline:
        weight = f" ({section['ponderation']:g} pts)" if section.get("ponderation") is not None else ""
        doc.add_heading(section["libelle"] + weight, 2)
        doc.add_paragraph(section["amorce"])
    if corrections:
        doc.add_heading("Journal des corrections", 1)
        for correction in corrections:
            stamp = correction.horodatage.strftime("%d/%m/%Y %H:%M") if correction.horodatage else ""
            doc.add_paragraph(f"{stamp} UTC : {correction.ancienne_valeur} -> "
                              f"{correction.nouvelle_valeur} {correction.commentaire}")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
