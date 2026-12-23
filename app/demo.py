"""Precomputed demonstration tender (CDC sections 11 and 14: offline fallback).

Every quote in samples/demo_extraction.json is re-verified against the actual PDF
pages before being stored, so the demo never publishes an unchecked citation.
"""
import json
import shutil
import time
from pathlib import Path

from sqlalchemy import select

from . import config, extraction, ingestion, models, verification


def seed_demo(session) -> models.Tender | None:
    """Create the demo analysis once, when the database is empty."""
    if session.scalar(select(models.Tender.id).limit(1)) is not None:
        return None
    started = time.perf_counter()
    sample_pdf = config.ROOT / "samples" / "cps_demo_fictif.pdf"
    sample_json = config.ROOT / "samples" / "demo_extraction.json"
    if not sample_pdf.exists() or not sample_json.exists():
        return None
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    destination = config.UPLOAD_DIR / "demo_cps_fictif.pdf"
    shutil.copyfile(sample_pdf, destination)
    pages = {p.num: p.text for p in ingestion.read_pdf(str(destination))}
    data = json.loads(sample_json.read_text(encoding="utf-8"))

    verified_total, verified_failed = 0, 0
    requirements = []
    for item in data["requirements"]:
        quote = item["extrait_source"]
        ok = bool(quote and item["page"] in pages
                  and verification.verify_quote(quote, pages[item["page"]]))
        verified_total += 1
        verified_failed += not ok
        requirements.append(models.Requirement(**{**item, "verified": ok}))

    for field in data["champs"].values():
        if not field.get("extrait") or field["page"] not in pages:
            field["verifie"] = False
        else:
            field["verifie"] = verification.verify_quote(field["extrait"], pages[field["page"]])
    for criterion in data["criteres"]:
        if not criterion.get("extrait") or criterion.get("page") not in pages:
            criterion["verifie"] = False
        else:
            criterion["verifie"] = verification.verify_quote(
                criterion["extrait"], pages[criterion["page"]])

    info = data["tender"]
    tender = models.Tender(
        reference=info.get("reference") or "",
        maitre_ouvrage=info.get("maitre_ouvrage") or "",
        objet=info.get("objet") or "",
        date_limite=parse_verified_deadline(data["champs"].get("date_limite", {})),
        criteres=data["criteres"],
        header={"champs": data["champs"],
                "extraits": {"total": verified_total, "non_confirmes": verified_failed}},
        source_pdf=str(destination),
        status="termine",
        progress=100,
        mode="precalcule",
        duration_s=round(time.perf_counter() - started, 2),
        requirements=requirements,
    )
    session.add(tender)
    session.commit()
    return tender


def parse_verified_deadline(field: dict):
    parsed = extraction.parse_deadline(field.get("valeur"))
    if parsed and field.get("verifie") and verification.verify_deadline(parsed, field["extrait"]):
        return parsed
    return None
