"""Deterministic rules R1-R7. Pure functions: (requirement, profile, context) -> Result."""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import config, verification

# Under decree 2-22-431 these are asked from the bidder considered for award, must be
# under one year old when produced, and are not part of the initial bid. CONFIRM per tender.
AT_AWARD = {"attestation_fiscale", "attestation_cnss", "registre_commerce"}
MAX_AGE_DAYS = {"attestation_fiscale": 365, "attestation_cnss": 365}

LABELS = {
    "attestation_fiscale": "Attestation fiscale",
    "attestation_cnss": "Attestation CNSS",
    "registre_commerce": "Registre de commerce",
    "caution_provisoire": "Caution provisoire",
}


@dataclass
class Context:
    deadline: datetime | None
    reference: str = ""
    today: date | None = None

    @property
    def now(self) -> date:
        return self.today or date.today()

    @property
    def due(self) -> date:
        return self.deadline.date() if self.deadline else self.now


@dataclass
class Result:
    statut: str
    justification: str
    gravite: str
    rule: str


def severity(req) -> str:
    return "éliminatoire" if req.eliminatoire else "majeur"


def review(req, why: str, rule: str = "R7") -> Result:
    return Result("À vérifier", why, severity(req), rule)


def rule_document(req, profile, ctx: Context) -> Result:
    """R2 (missing) and R3 (expired)."""
    kind = req.structured_params["required_doc_type"]
    label = LABELS.get(kind, kind)
    at_award = kind in AT_AWARD
    gravity = "majeur" if at_award else severity(req)
    owned = [d for d in profile.documents if d.type == kind]
    if not owned:
        note = " (à produire si l'entreprise est retenue)" if at_award else ""
        return Result("Manquant", f"{label} absente du profil{note}.", gravity, "R2")

    doc = max(owned, key=lambda d: d.date_emission or date.min)
    # A document asked at award is judged when produced, not at the submission deadline.
    check_date = ctx.now if at_award else ctx.due
    if doc.date_expiration and doc.date_expiration < check_date:
        return Result("Expiré", f"{label} expirée le {doc.date_expiration:%d/%m/%Y}.", gravity, "R3")
    limit = MAX_AGE_DAYS.get(kind)
    if limit:
        if not doc.date_emission:
            return review(req, f"{label} : date de délivrance inconnue.", "R3")
        if check_date - doc.date_emission >= timedelta(days=limit):
            return Result("Expiré", f"{label} délivrée le {doc.date_emission:%d/%m/%Y}, soit un an ou plus.",
                          gravity, "R3")
    if doc.date_expiration and not at_award and not ctx.deadline:
        return review(req, f"{label} : date limite non vérifiée, validité à contrôler.", "R3")
    note = " À revalider à la date où elle sera demandée." if at_award else ""
    return Result("Conforme", f"{label} présente et valide.{note}", gravity, "R2")


def rule_caution(req, profile, ctx: Context) -> Result:
    """R4: amount and form of the provisional deposit for this tender."""
    if not ctx.reference:
        return review(req, "Référence de l'appel d'offres non vérifiée.", "R4")
    owned = [d for d in profile.documents
             if d.type == "caution_provisoire" and ctx.reference and d.tender_reference == ctx.reference]
    if not owned:
        return Result("Manquant", "Aucune caution provisoire enregistrée pour cet appel d'offres.",
                      severity(req), "R4")
    required = req.structured_params.get("caution_amount_mad")
    if not required:
        return review(req, "Montant exigé de la caution non identifié.", "R4")
    enough = [d for d in owned if (d.montant or 0) >= required["valeur"]]
    if not enough:
        best = max(d.montant or 0 for d in owned)
        return Result("Non conforme", f"Caution de {best:,.0f} DH pour {required['valeur']:,.0f} DH exigés.",
                      severity(req), "R4")
    wanted = verification.caution_forms(req.structured_params.get("caution_form") or "")
    quote = getattr(req, "extrait_source", "")
    if not wanted:
        if verification.caution_forms(quote):
            return review(req, "Une forme de caution est citée mais n'a pas été extraite.", "R4")
        return Result("Conforme", "Montant suffisant. Aucune forme exigée dans l'extrait.",
                      severity(req), "R4")
    held = [verification.caution_forms(getattr(d, "forme", "") or "") for d in enough]
    if any(forms and forms <= wanted for forms in held):
        return Result("Conforme", "Montant et forme conformes. Vérifier le texte de l'original.",
                      severity(req), "R4")
    if not all(held):
        return review(req, "Forme de la caution du profil absente ou non reconnue.", "R4")
    return Result("Non conforme", f"Forme exigée : {', '.join(sorted(wanted))}.", severity(req), "R4")


# A threshold written in the quote but absent from the parameters was missed by extraction.
THRESHOLDS = {
    "min_count": r"\b(au moins|minimum de) (\d+(?![\d .,]*(m?dh|dirhams|million))|deux|trois|quatre|cinq)\b",
    "min_amount_mad": r"\d\s*(mdh|kdh|dh|dhs|dirhams|millions?)\b",
    "max_age_years": r"derni[eè]res années",
}


# A threshold written in the quote but absent from the parameters was missed by extraction.
THRESHOLDS = {
    "min_count": r"\b(au moins|minimum de) (\d+(?![\d .,]*(m?dh|dirhams|million))|deux|trois|quatre|cinq)\b",
    "min_amount_mad": r"\d\s*(mdh|kdh|dh|dhs|dirhams|millions?)\b",
    "max_age_years": r"derni[eè]res années",
}


def rule_references(req, profile, ctx: Context) -> Result:
    """R5: count, minimum amount and age of references."""
    params = req.structured_params
    quote = getattr(req, "extrait_source", "").lower()
    if any(name not in params and re.search(pattern, quote) for name, pattern in THRESHOLDS.items()):
        return review(req, "Un seuil cité dans l'extrait n'a pas été extrait.", "R5")
    count = int(params.get("min_count", {}).get("valeur", 1))
    amount = params.get("min_amount_mad", {}).get("valeur", 0)
    age = params.get("max_age_years", {}).get("valeur")
    matching = [r for r in profile.references
                if r.montant >= amount and (age is None or r.annee >= ctx.due.year - age)]
    detail = f"{len(matching)} référence(s) répondant aux seuils pour {count} exigée(s)"
    if len(matching) < count:
        return Result("Non conforme", detail + ".", severity(req), "R5")
    return Result("Conforme", detail + ". Vérifier que leur objet est similaire.", severity(req), "R5")


def rule_qualification(req, profile, ctx: Context) -> Result:
    """R6: classification level, ordered by CLASS_ORDER."""
    wanted = req.structured_params["required_qualification"]
    order = config.CLASS_ORDER
    level, sector = str(wanted["classe"]).upper(), wanted.get("secteur", "").lower()
    if level not in order or not sector:
        return review(req, "Secteur ou classe exigé non reconnu.", "R6")
    owned = [q for q in profile.qualifications
             if q["secteur"].lower() == sector and str(q["classe"]).upper() in order]
    if any(order.index(str(q["classe"]).upper()) >= order.index(level) for q in owned):
        return Result("Conforme", f"Qualification {sector.upper()} classe suffisante.", severity(req), "R6")
    return Result("Non conforme", f"Qualification {sector.upper()} classe {level} non détenue.",
                  severity(req), "R6")


def verify(req, profile, ctx: Context) -> Result:
    if not req.verified:
        return review(req, "Extrait non vérifié dans la page source.")
    if req.confiance < config.CONFIDENCE_MIN:
        return review(req, f"Confiance d'extraction trop faible ({req.confiance:.2f}).")
    params = req.structured_params or {}
    kind = params.get("required_doc_type")
    if kind == "caution_provisoire":
        return rule_caution(req, profile, ctx)
    if kind in LABELS:
        return rule_document(req, profile, ctx)
    if params.get("required_qualification"):
        return rule_qualification(req, profile, ctx)
    if any(k in params for k in ("min_count", "min_amount_mad", "max_age_years")):
        return rule_references(req, profile, ctx)
    result = review(req, "Exigence à apprécier par une personne.")
    if not req.eliminatoire:
        result.gravite = "mineur"
    return result


def rule_deadline(reqs_and_results, ctx: Context) -> str | None:
    """R1: global alert when the remaining time is too short for the missing pieces."""
    if not ctx.deadline:
        return "Date limite non identifiée : à vérifier dans le dossier."
    remaining = (ctx.due - ctx.now).days
    if remaining < 0:
        return "La date limite de dépôt est dépassée."
    needed = 0
    for req, result in reqs_and_results:
        if result.statut not in ("Manquant", "Expiré", "Non conforme"):
            continue
        params = req.structured_params or {}
        kind = params.get("required_doc_type")
        if kind in AT_AWARD:
            continue
        if not kind:
            kind = "qualification" if params.get("required_qualification") else "reference"
        needed = max(needed, config.DAYS_TO_OBTAIN.get(kind, config.DEFAULT_DAYS_TO_OBTAIN))
    if needed > remaining:
        return f"Alerte délai : {remaining} jour(s) restants, environ {needed} nécessaires (estimation)."
    return None
