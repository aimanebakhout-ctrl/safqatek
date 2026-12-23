"""Workflows shared by the JSON API and the HTML pages."""
import logging
import time

from sqlalchemy import select

from . import extraction, ingestion, llm, models, rules

log = logging.getLogger("safqatek")
SEVERITY_ORDER = {"éliminatoire": 0, "majeur": 1, "mineur": 2}
STATUS_ORDER = {"Manquant": 0, "Expiré": 1, "Non conforme": 2, "À vérifier": 3, "Conforme": 4}
ACTIONS = {
    "Manquant": "Obtenir la pièce et l'ajouter au profil.",
    "Expiré": "Demander une nouvelle pièce.",
    "Non conforme": "Vérifier l'exigence ; envisager un groupement ou renoncer.",
    "À vérifier": "Lire la page source et trancher.",
}


def analyze(session_factory, tender_id: int) -> None:
    """Background job. Document contents are never written to the logs."""
    started = time.perf_counter()
    with session_factory() as db:
        tender = db.get(models.Tender, tender_id)

        def step(status: str, progress: int) -> None:
            tender.status, tender.progress = status, progress
            db.commit()

        try:
            step("lecture", 10)
            pages = ingestion.read_pdf(tender.source_pdf, lambda: step("OCR", 20))
            provider = llm.get_provider()
            tender.mode = provider.name
            step("extraction", 35)
            data = extraction.extract(
                provider, pages, lambda done, total: step("extraction", 35 + 55 * done // total),
                lambda: step("vérification des extraits", tender.progress))
            info = data["tender"]
            tender.reference = info.get("reference") or ""
            tender.maitre_ouvrage = info.get("maitre_ouvrage") or ""
            tender.objet = info.get("objet") or ""
            # An unverified deadline is shown but never used by the rules.
            deadline = data["champs"].get("date_limite", {})
            tender.date_limite = (extraction.parse_deadline(deadline["valeur"])
                                  if deadline.get("verifie") else None)
            tender.header = {"champs": data["champs"], "extraits": data["extraits"]}
            tender.criteres = data["criteres"]
            tender.requirements = [models.Requirement(**r) for r in data["requirements"]]
            tender.duration_s = round(time.perf_counter() - started, 2)
            step("termine", 100)
        except Exception as exc:  # shown to the user, never swallowed
            db.rollback()
            log.error("analysis %s failed: %s", tender_id, type(exc).__name__)
            tender = db.get(models.Tender, tender_id)
            tender.status, tender.error = "erreur", f"{type(exc).__name__}: {str(exc)[:300]}"
            db.commit()


def context(tender) -> rules.Context:
    field = (tender.header or {}).get("champs", {}).get("reference", {})
    return rules.Context(tender.date_limite, tender.reference if field.get("verifie", True) else "")


def run_checks(db, tender, profile) -> list[models.Check]:
    """Recompute undecided lines; lines decided by a person are kept."""
    existing = {c.requirement_id: c for c in checks_for(db, tender.id, profile.id)}
    ctx = context(tender)
    for requirement in tender.requirements:
        check = existing.get(requirement.id)
        if check and check.decision:
            continue
        result = rules.verify(requirement, profile, ctx)
        check = check or models.Check(
            tender_id=tender.id, profile_id=profile.id, requirement=requirement)
        check.statut, check.justification = result.statut, result.justification
        check.gravite, check.rule = result.gravite, result.rule
        db.add(check)
    db.commit()
    return checks_for(db, tender.id, profile.id)


def checks_for(db, tender_id: int, profile_id: int) -> list[models.Check]:
    query = select(models.Check).where(
        models.Check.tender_id == tender_id, models.Check.profile_id == profile_id)
    return sorted(db.scalars(query).all(), key=lambda c: (c.requirement.page, c.id))


def gaps(checks):
    open_lines = [c for c in checks if c.statut != "Conforme" and c.decision != "rejetee"]
    return sorted(open_lines, key=lambda c: (SEVERITY_ORDER[c.gravite], STATUS_ORDER[c.statut]))


def alert(tender, checks) -> str | None:
    pairs = [(c.requirement, c) for c in checks if c.decision != "rejetee"]
    return rules.rule_deadline(pairs, context(tender))


def set_deadline(db, tender, value) -> None:
    """A person read the source and gives the deadline."""
    header = dict(tender.header or {})
    fields = dict(header.get("champs", {}))
    old = fields.get("date_limite", {})
    fields["date_limite"] = {**old, "valeur": value.isoformat(timespec="minutes"),
                             "verifie": True, "saisie_manuelle": True}
    tender.header = {**header, "champs": fields}
    tender.date_limite = value.replace(tzinfo=None)
    db.commit()


def patch_check(db, check, decision: str, statut: str | None, commentaire: str = ""):
    new_status = statut if decision == "corrigee" and statut else check.statut
    db.add(models.Correction(
        check_id=check.id,
        ancienne_valeur=f"{check.statut} / {check.decision or 'non validée'}",
        nouvelle_valeur=f"{new_status} / {decision}",
        commentaire=commentaire[:500],
    ))
    check.statut, check.decision = new_status, decision
    db.commit()
    return check


def outline(tender, profile) -> list[dict]:
    """Memo outline filled by code: the profile is never sent to a model (sections 3 and 11)."""
    criteria = tender.criteres or [
        {"libelle": "Méthodologie", "ponderation": None},
        {"libelle": "Moyens humains et matériels", "ponderation": None},
        {"libelle": "Références", "ponderation": None},
    ]
    refs = "; ".join(f"{r.objet} ({r.annee}, {r.montant:,.0f} DH)" for r in profile.references)
    quals = ", ".join(f"{q.get('secteur', '')} classe {q.get('classe', '')}".strip()
                      for q in profile.qualifications)
    sections = []
    for criterion in criteria:
        label = criterion["libelle"].lower()
        if "référence" in label or "expérience" in label:
            text = (f"Références vérifiables du profil : {refs}."
                    if refs else "À compléter : aucune référence au profil.")
        elif "moyen" in label or "humain" in label or "équipe" in label:
            text = (f"{profile.raison_sociale} compte {profile.effectif} collaborateurs"
                    + (f" et les qualifications : {quals}" if quals else "")
                    + ". À compléter : équipe affectée, rôles et matériel.")
        elif "méthodologie" in label or "démarche" in label or "organisation" in label:
            text = (f"Démarche proposée par {profile.raison_sociale} : cadrage, planification, "
                    "suivi de qualité et livrables. À compléter avec le calendrier de l'offre.")
        elif "formation" in label:
            text = ("À compléter : programme de formation des utilisateurs, supports et "
                    "nombre de sessions prévues.")
        elif "délai" in label:
            text = "À compléter : planning détaillé et engagement sur le délai demandé."
        elif "prix" in label or "financ" in label:
            text = "À compléter : décomposition du prix conforme au bordereau, sans modification des pièces officielles."
        else:
            text = "À compléter : réponse argumentée à ce critère à partir des éléments du profil."
        sections.append({**criterion, "amorce": text})
    return sections
