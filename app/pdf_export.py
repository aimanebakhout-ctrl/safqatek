"""WeasyPrint-free PDF report fallback (PyMuPDF only).

WeasyPrint needs native Pango/Cairo libraries that are absent from some serverless
runtimes (Vercel). This renderer produces the same report with the PDF library
already required for ingestion, so "Exporter en PDF" always works.
"""
import unicodedata

import pymupdf

PAGE_W, PAGE_H = 595, 842
MARGIN = 45
WIDTH = PAGE_W - 2 * MARGIN
REPLACEMENTS = {
    "œ": "oe", "Œ": "OE", "’": "'", "‘": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "…": "...", "✔": "OK", "→": "->", "⚠": "!",
    " ": " ", " ": " ", "×": "x",
}


def latin1(text) -> str:
    """Built-in PDF fonts cover Latin-1 only: transliterate without losing meaning."""
    if text is None:
        return ""
    value = str(text)
    for src, dst in REPLACEMENTS.items():
        value = value.replace(src, dst)
    value = unicodedata.normalize("NFKC", value)
    return value.encode("latin-1", "replace").decode("latin-1")


class Report:
    def __init__(self):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=PAGE_W, height=PAGE_H)
        self.y = MARGIN

    def ensure(self, height: float) -> None:
        if self.y + height > PAGE_H - MARGIN - 20:
            self.page = self.doc.new_page(width=PAGE_W, height=PAGE_H)
            self.y = MARGIN

    def text(self, value: str, size: float = 9, bold: bool = False,
             color=(0.08, 0.13, 0.24), indent: float = 0) -> float:
        font = "hebo" if bold else "helv"
        value = latin1(value)
        rect = pymupdf.Rect(MARGIN + indent, self.y, PAGE_W - MARGIN, PAGE_H - MARGIN)
        leftover = self.page.insert_textbox(
            rect, value, fontsize=size, fontname=font, color=color, lineheight=1.35)
        used = rect.height - (leftover if leftover is not None else 0)
        self.y += used + 4
        return used

    def heading(self, value: str) -> None:
        self.ensure(36)
        self.y += 6
        self.text(value, size=12.5, bold=True, color=(0.04, 0.36, 0.27))
        self.page.draw_line(
            pymupdf.Point(MARGIN, self.y), pymupdf.Point(PAGE_W - MARGIN, self.y),
            color=(0.78, 0.82, 0.88), width=0.7)
        self.y += 7

    def paragraph(self, value: str, size: float = 9, indent: float = 0) -> None:
        # Estimate wrapped height before drawing to keep a block on one page.
        approx = max(1, (len(value) * size * 0.50) / max(WIDTH - indent, 100))
        self.ensure(min(approx * size * 1.35 + 10, 200))
        self.text(value, size=size, indent=indent)

    def row(self, cells: list[str], widths: list[float], bold: bool = False,
            fill=None) -> None:
        sizes = [8.2] * len(cells)
        heights = []
        for cell, width, size in zip(cells, widths, sizes):
            approx_chars = max(1, int(width / (size * 0.50)))
            lines = max(1, (len(cell) + approx_chars - 1) // approx_chars)
            heights.append(lines * size * 1.35 + 6)
        height = max(heights)
        self.ensure(height + 2)
        x = MARGIN
        for cell, width in zip(cells, widths):
            if fill:
                self.page.draw_rect(pymupdf.Rect(x, self.y, x + width, self.y + height),
                                    color=None, fill=fill)
            self.page.insert_textbox(
                pymupdf.Rect(x + 4, self.y + 3, x + width - 4, self.y + height - 2),
                latin1(cell), fontsize=8.2, fontname="hebo" if bold else "helv",
                lineheight=1.3)
            x += width
        self.y += height

    def finish(self) -> bytes:
        total = self.doc.page_count
        for index, page in enumerate(self.doc, start=1):
            page.insert_text((MARGIN, PAGE_H - 24),
                             f"Safqatek - Rapport de conformite - page {index} / {total}",
                             fontsize=7.5, fontname="helv", color=(0.45, 0.5, 0.58))
        return self.doc.tobytes()


def build(tender, profile, checks, gaps, actions, alert, outline,
          corrections=None) -> bytes:
    report = Report()
    report.text("Safqatek - Rapport de conformite", size=17, bold=True)
    report.paragraph(
        f"Reference : {tender.reference or 'non identifiee'} | {tender.objet or ''}", size=10)
    report.paragraph(f"Maitre d'ouvrage : {tender.maitre_ouvrage or 'non identifie'}")
    report.paragraph(
        "Date limite : " + (tender.date_limite.strftime("%d/%m/%Y %H:%M")
                            if tender.date_limite else "a verifier")
        + f" | Profil : {profile.raison_sociale}")
    stats = (tender.header or {}).get("extraits", {})
    report.paragraph(
        f"Exigences : {len(checks)} | Ecarts : {len(gaps)} | "
        f"Extraits non confirmes : {stats.get('non_confirmes', 0)} / {stats.get('total', 0)}"
        + (" | Mode demonstration (extraction pre-calculee)" if tender.mode == "precalcule" else ""))
    if alert:
        report.paragraph(f"Alerte : {alert}", size=9)

    report.heading("Matrice de conformite")
    widths = [80, 34, WIDTH - 114]
    report.row(["Statut", "Regle", "Exigence et justification"], widths, bold=True,
               fill=(0.91, 0.94, 0.92))
    for c in checks:
        req = c.requirement
        report.row([
            c.statut, c.rule or "-",
            f"{req.texte} [{req.categorie}, {c.gravite}]\n"
            f"{c.justification} (source : page {req.page}, extrait verifie : "
            f"{'oui' if req.verified else 'non'})",
        ], widths)

    report.heading("Rapport d'ecarts")
    if gaps:
        for c in gaps:
            report.paragraph(
                f"- [{c.statut}, {c.gravite}, {c.rule or '-'}] {c.requirement.texte} "
                f"-> {actions.get(c.statut, '')}", size=8.5)
    else:
        report.paragraph("Aucun ecart detecte. Relire tout de meme le dossier.")

    report.heading("Trame du memoire technique")
    for section in outline or []:
        weight = f" ({section['ponderation']:g} pts)" if section.get("ponderation") is not None else ""
        report.paragraph(f"{section['libelle']}{weight}", size=9.5)
        report.paragraph(section.get("amorce", ""), size=8.5, indent=12)

    if corrections:
        report.heading("Journal des corrections")
        for correction in corrections:
            stamp = correction.horodatage.strftime("%d/%m/%Y %H:%M") if correction.horodatage else ""
            report.paragraph(
                f"- {stamp} UTC : {correction.ancienne_valeur} -> {correction.nouvelle_valeur} "
                f"{correction.commentaire}", size=8.5)
    return report.finish()
