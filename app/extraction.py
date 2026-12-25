"""Window splitting, validation, retry, verification and de-duplication."""
import hashlib
import json
import re
from datetime import datetime, time

from pydantic import ValidationError
from rapidfuzz import fuzz

from . import config, verification
from .ingestion import Page
from .llm import SYSTEM_PROMPT, QuotaTooLarge
from .schemas import Extraction, Source


def windows(pages: list[Page], size: int | None = None) -> list[list[Page]]:
    size = max(2, size or config.WINDOW_SIZE)
    result, start = [], 0
    while start < len(pages):
        result.append(pages[start:start + size])
        if start + size >= len(pages):
            break
        start += size - 1  # one page of overlap
    return result


def cache_path(window: list[Page], attempt: int):
    digest = hashlib.sha256(f"{config.LLM_BASE_URL}|{config.LLM_MODEL}|{attempt}|{SYSTEM_PROMPT}".encode())
    for page in window:
        digest.update(f"|{page.num}|{page.text}|{page.image_b64}".encode())
    return config.CACHE_DIR / f"{digest.hexdigest()}.json"


def extract_window(provider, window: list[Page], attempt: int = 0) -> Extraction:
    """One retry. An invalid answer is rejected, never silently repaired."""
    cached = cache_path(window, attempt) if config.LLM_CACHE and getattr(provider, "name", "") == "llm" else None
    if cached and cached.exists():
        return Extraction.model_validate_json(cached.read_text(encoding="utf-8"))
    error: Exception | None = None
    for _ in range(2):
        try:
            answer = provider.extract(window)
            result = Extraction.model_validate_json(answer)
        except ValidationError as exc:
            error = exc
            continue
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(answer, encoding="utf-8")
        return result
    raise ValueError(f"Sortie LLM invalide pour les pages {window[0].num}-{window[-1].num}: {error}")


def _merge_extractions(parts: list[Extraction]) -> Extraction:
    merged: dict = {"tender": {"sources": {}}, "requirements": [], "criteres_attribution": []}
    for part in parts:
        data = part.model_dump()
        for key, value in data["tender"].items():
            if key == "sources":
                for skey, svalue in value.items():
                    if svalue and not merged["tender"]["sources"].get(skey):
                        merged["tender"]["sources"][skey] = svalue
            elif value and merged["tender"].get(key) is None:
                merged["tender"][key] = value
        merged["requirements"].extend(data["requirements"])
        merged["criteres_attribution"].extend(data["criteres_attribution"])
    return Extraction.model_validate(merged)


def extract_window_adaptive(provider, window: list[Page], attempt: int = 0) -> Extraction:
    """On a per-minute token quota error, split the window into smaller calls."""
    try:
        return extract_window(provider, window, attempt)
    except QuotaTooLarge:
        if len(window) < 2:
            raise
        mid = len(window) // 2
        return _merge_extractions([
            extract_window_adaptive(provider, window[:mid], attempt),
            extract_window_adaptive(provider, window[mid:], attempt),
        ])


def to_requirement(item, by_num: dict, in_window: set) -> dict:
    page = by_num.get(item.source.page) if item.source.page in in_window else None
    # Image-only pages have no independent text, so they can never be verified.
    verified = bool(page and page.method != "image"
                    and verification.verify_quote(item.source.extrait, page.text))
    params, rejected = verification.verify_params(
        item.structured_params.model_dump(), item.source.extrait)
    if verified:
        # A rejected junk caution_form must not block labelling the deposit from the verified quote.
        params = verification.infer_doc_params(params, item.source.extrait)
    return {
        # None: image-only page, nothing independent to compare with.
        "quote_found": None if page and page.method == "image" else bool(
            page and verification.verify_quote(item.source.extrait, page.text)),
        "categorie": item.categorie,
        "texte": item.texte,
        "page": item.source.page,
        "extrait_source": item.source.extrait,
        "eliminatoire": item.eliminatoire,
        "confiance": item.confiance,
        "verified": verified and not rejected,
        "structured_params": params,
    }


def retry_unverified(provider, window: list[Page], found: list[dict], by_num: dict,
                     second: Extraction | None = None) -> list[dict]:
    """Section 7.1: ask once more for quotes that failed. Lines are never dropped."""
    text_pages = {p.num for p in window if p.method != "image"}
    failed = [r for r in found if not r["verified"] and r["page"] in text_pages]
    if not failed:
        return found
    if second is None:
        try:
            second = extract_window(provider, window, attempt=1)
        except Exception:  # the first answer stays, marked "À vérifier"
            return found
    in_window = {p.num for p in window}
    candidates = [to_requirement(i, by_num, in_window) for i in second.requirements]
    for requirement in failed:
        for other in candidates:
            if (other["verified"] and other["page"] == requirement["page"]
                    and fuzz.ratio(other["texte"], requirement["texte"]) > 75):
                requirement.update(other)
                break
    return found


_HOURS = re.compile(r"\b([01]?\d|2[0-3]) ?(?:h|heures?|:) ?([0-5]\d)?(?!\w)")


def _deadline_from_quote(extrait: str) -> datetime | None:
    """Read a deadline from a quote already verified against the page."""
    dates = verification.dates_in(extrait)
    if len(dates) != 1:
        return None
    hours = {(int(h), int(m or 0)) for h, m in _HOURS.findall(extrait.lower())}
    if len(hours) > 1:
        return None
    hour, minute = next(iter(hours), (0, 0))
    return datetime.combine(dates[0], time(hour, minute))


def parse_deadline(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=None)
    except ValueError:
        pass
    return _deadline_from_quote(value)


HEADER_FIELDS = ("reference", "maitre_ouvrage", "objet", "date_limite")


def _source_lines(page_text: str) -> list[str]:
    """Verbatim sentence/line candidates (and adjacent pairs when a value spans lines)."""
    parts = [" ".join(raw.split()) for raw in re.split(r"(?<=[.;!?])\s+|\n+", page_text)
             if len(" ".join(raw.split())) >= 3]
    return parts + [f"{a} {b}" for a, b in zip(parts, parts[1:])]


def find_source(value: str, by_num: dict, in_window: set, require_numbers=None) -> Source | None:
    """Locate a verbatim page quote for a header value the LLM left unsourced.

    The code only compares text that is already on the page: it never invents a source.
    """
    needle = verification.normalize(value)
    if not needle:
        return None
    hits: list[Source] = []
    for num in sorted(in_window):
        page = by_num.get(num)
        if not page or page.method == "image":
            continue
        for line in _source_lines(page.text):
            if f" {needle} " not in f" {verification.normalize(line)} ":
                continue
            if require_numbers is not None and require_numbers not in verification.numbers(line):
                continue
            if verification.verify_quote(line, page.text):
                hits.append(Source(page=num, extrait=line))
    return min(hits, key=lambda s: len(s.extrait)) if hits else None


def quote_on_page(source, by_num: dict, in_window: set) -> bool:
    page = by_num.get(source.page) if source and source.page in in_window else None
    return bool(page and page.method != "image"
                and verification.verify_quote(source.extrait, page.text))


def header_field(name: str, value: str, source, by_num: dict, in_window: set) -> dict:
    # A header value with no usable source is not trusted until the text itself confirms it.
    if not quote_on_page(source, by_num, in_window):
        source = find_source(value, by_num, in_window)
    if source is None:
        return {"valeur": value, "page": None, "extrait": "", "verifie": False}
    verified = quote_on_page(source, by_num, in_window)
    if verified and name == "date_limite":
        parsed = parse_deadline(value) or _deadline_from_quote(source.extrait)
        verified = bool(parsed) and verification.verify_deadline(parsed, source.extrait)
        if verified:
            value = parsed.isoformat(timespec="minutes")
    elif verified:
        verified = f" {verification.normalize(value)} " in f" {verification.normalize(source.extrait)} "
    return {"valeur": value, "page": source.page,
            "extrait": source.extrait, "verifie": verified}


def criterion_entry(criterion, by_num: dict, in_window: set) -> dict:
    source, weight = criterion.source, criterion.ponderation
    if not quote_on_page(source, by_num, in_window) or not (
        verification.normalize(criterion.libelle) in verification.normalize(source.extrait)
        and (weight is None or weight in verification.numbers(source.extrait))
    ):
        source = find_source(criterion.libelle, by_num, in_window, require_numbers=weight)
    verified = (quote_on_page(source, by_num, in_window)
                and bool(source)
                and verification.normalize(criterion.libelle) in verification.normalize(source.extrait)
                and (weight is None or weight in verification.numbers(source.extrait)))
    return {"libelle": criterion.libelle, "ponderation": weight, "verifie": bool(verified),
            "page": source.page if source else None, "extrait": source.extrait if source else ""}


ELIGIBILITY_WORDS = (
    "soumission", "soumissionnaire", "offre", "concurrent", "candidat",
    "attestation", "certificat", "caution", "référence", "qualification",
    "chiffre d'affaires", "registre", "groupement", "sous-trait",
    "éliminat", "rejet", "sous peine", "exclu", "critère",
)
EXECUTION_NOISE = (
    "matériaux", "matériau", "sable", "ciment", "béton", "mortier", "agrégat", "liant",
    "essai", "échantillon", "plan", "calque", "tirage", "cote", "règlement de police",
    "voirie", "chantier", "malfaçon", "réception", "pénalité", "ordre de service",
    "délai d'exécution", "norme p", "c.c.a.g.t", "c c a g t", "échafaudage",
    "main d'œuvre", "mesure", "acompte", "décompte", "sécurité", "protection",
)


def _is_noise(item: dict) -> bool:
    """General works/site clauses are not bidder eligibility requirements."""
    if item["eliminatoire"] or item["structured_params"]:
        return False
    text = verification.normalize(item["texte"])
    raw = item["texte"].lower()
    if any(w in text or w in raw for w in ELIGIBILITY_WORDS):
        return False
    return any(w in text or w in raw for w in EXECUTION_NOISE)


def _param_identity(value):
    """Compare normalized parameter values, ignoring cosmetic differences in 'brut'."""
    if isinstance(value, dict) and "valeur" in value:
        return value["valeur"]
    return json.dumps(value, sort_keys=True, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def _is_duplicate(a: dict, b: dict) -> bool:
    pa, pb = a["structured_params"], b["structured_params"]
    if verification.numbers(a["extrait_source"]) != verification.numbers(b["extrait_source"]):
        return False
    ea, eb = verification.normalize(a["extrait_source"]), verification.normalize(b["extrait_source"])
    exact = fuzz.ratio(ea, eb) >= 97
    # Two lines calling for different documents, deposits or thresholds are never duplicates,
    # even when they share the same boilerplate wording ("fournir une attestation ...").
    for key in ("required_doc_type", "caution_form", "required_qualification",
                "caution_amount_mad", "min_count", "min_amount_mad", "max_age_years"):
        va, vb = _param_identity(pa.get(key)), _param_identity(pb.get(key))
        if va and vb and va != vb:
            return False
        if bool(va) != bool(vb) and not exact:
            return False
    ta, tb = verification.normalize(a["texte"]), verification.normalize(b["texte"])
    if fuzz.ratio(ta, tb) >= 85 or fuzz.ratio(ea, eb) >= 88:
        return True
    return (min(len(ea), len(eb)) / max(len(ea), len(eb), 1) >= 0.7
            and fuzz.partial_ratio(ea, eb) >= 92)


def _dedup(requirements: list[dict]) -> list[dict]:
    """Keep the best-sourced, richest version of requirements seen in several windows."""
    def score(r):
        return (r["verified"], len(r["structured_params"]), r["confiance"])

    kept: list[dict] = []
    for item in requirements:
        for i, existing in enumerate(kept):
            if _is_duplicate(existing, item):
                if score(item) > score(existing):
                    kept[i] = item
                break
        else:
            kept.append(item)
    return kept


def _clean_caution(caution: dict | None) -> dict | None:
    """Never publish a currency, amount or document name as a deposit form."""
    if not caution:
        return None
    clean = dict(caution)
    forms = verification.caution_forms(str(clean.get("forme") or ""))
    clean["forme"] = ", ".join(sorted(forms)) if forms else None
    return clean


def extract(provider, pages: list[Page], on_progress=lambda done, total: None,
            on_verify=lambda: None) -> dict:
    by_num = {p.num: p for p in pages}
    tender: dict = {}
    criteria: dict = {}
    requirements: list[dict] = []
    fields: dict = {}
    conflicts: set = set()
    all_windows = windows(pages)
    for index, window in enumerate(all_windows, start=1):
        result = extract_window_adaptive(provider, window)
        in_window = {p.num for p in window}
        text_pages = {p.num for p in window if p.method != "image"}
        on_verify()
        found = [to_requirement(i, by_num, in_window) for i in result.requirements]

        # One retry per window covers both unverified requirements and missing header/criterion sources.
        needs_retry = (
            any(not r["verified"] and r["page"] in text_pages for r in found)
            or any(getattr(result.tender, name)
                   and not header_field(name, getattr(result.tender, name),
                                        getattr(result.tender.sources, name), by_num, in_window)["verifie"]
                   for name in HEADER_FIELDS)
            or any(not criterion_entry(c, by_num, in_window)["verifie"]
                   for c in result.criteres_attribution)
        )
        second = None
        if needs_retry:
            try:
                second = extract_window_adaptive(provider, window, attempt=1)
            except Exception:  # the first answer stays, marked "À vérifier"
                second = None

        for answer in (result, second) if second else (result,):
            info = answer.tender
            if info.caution_provisoire and not tender.get("caution_provisoire"):
                tender["caution_provisoire"] = _clean_caution(info.caution_provisoire.model_dump())
            for name in HEADER_FIELDS:
                value = getattr(info, name)
                if not value:
                    continue
                entry = header_field(name, value, getattr(info.sources, name), by_num, in_window)
                known = fields.get(name)
                if not known or (entry["verifie"] and not known["verifie"]):
                    fields[name] = entry
                elif (entry["verifie"] and known["verifie"]
                      and verification.normalize(entry["valeur"]) != verification.normalize(known["valeur"])):
                    conflicts.add(name)
            for criterion in answer.criteres_attribution:
                entry = criterion_entry(criterion, by_num, in_window)
                known = criteria.get(criterion.libelle.lower())
                if not known or (entry["verifie"] and not known["verifie"]):
                    criteria[criterion.libelle.lower()] = entry

        requirements.extend(retry_unverified(provider, window, found, by_num, second=second))
        on_progress(index, len(all_windows))

    # Deduplicate across overlapping windows and drop general works/site boilerplate.
    requirements = _dedup([r for r in requirements if not _is_noise(r)])
    _add_eliminatory_sentences(requirements, pages)
    checkable = [r["quote_found"] for r in requirements if r["quote_found"] is not None]
    stats = {"total": len(checkable), "non_confirmes": checkable.count(False)}
    for requirement in requirements:
        del requirement["quote_found"]
    _add_caution(tender, requirements, pages)
    for name in conflicts:  # two different sourced values: a person decides
        fields[name]["verifie"] = False
    tender.update({name: entry["valeur"] for name, entry in fields.items()})
    return {"tender": tender, "champs": fields, "extraits": stats,
            "requirements": requirements, "criteres": list(criteria.values())}


_ELIMINATION = re.compile(
    r"(?:sera|seront|est|sont)\s+(?:éliminé[es]?|rejeté[es]?|écarté[es]?|exclu[es]?)"
    r"|sous peine d(?:'|e\s+)(?:élimination|rejet|écartement|exclusion)"
    r"|(?:élimination|rejet|exclusion)\s+systématique", re.I)
_BIDDER = re.compile(r"\b(?:concurrent|candidat|soumissionnaire|offre|dossier|plis?)\b", re.I)


def _add_eliminatory_sentences(requirements: list[dict], pages: list[Page]) -> None:
    """Safety net for explicit elimination clauses the LLM failed to return.

    Only verified quotes on actual bidder-elimination sentences are added, with a
    source page, so no requirement is ever published without a traceable citation.
    """
    added = 0
    for page in pages:
        if page.method == "image" or not _ELIMINATION.search(page.text):
            continue
        flat = " ".join(page.text.split())
        for match in _ELIMINATION.finditer(flat):
            starts = [i + 2 for i in (flat.rfind(". ", 0, match.start()),
                                      flat.rfind("; ", 0, match.start())) if i >= 0]
            start = max(starts) if starts else 0
            ends = [i + 1 for i in (flat.find(". ", match.end()), flat.find("; ", match.end())) if i >= 0]
            end = min(ends) if ends else len(flat)
            sentence = flat[start:end].strip(" ;")
            if len(sentence) > 400 or not _BIDDER.search(sentence):
                continue
            if not verification.verify_quote(sentence, page.text):
                continue
            norm = verification.normalize(sentence)
            matching = [r for r in requirements if r["page"] == page.num and norm
                        and (fuzz.partial_ratio(norm, verification.normalize(r["extrait_source"])) >= 85
                             or fuzz.partial_ratio(verification.normalize(r["extrait_source"]), norm) >= 85)]
            if matching:
                # The sentence was extracted, but the LLM forgot it is eliminatory.
                for requirement in matching:
                    requirement["eliminatoire"] = True
                continue
            requirements.append({
                "categorie": "technique", "texte": sentence, "page": page.num,
                "extrait_source": sentence, "eliminatoire": True,
                "confiance": 0.7, "quote_found": True, "verified": True,
                "structured_params": {},
            })
            added += 1
            if added >= 12:
                return


def _add_caution(tender: dict, requirements: list[dict], pages: list[Page]) -> None:
    """A deposit reported only in the tender header still needs a line in the matrix."""
    caution = tender.get("caution_provisoire") or {}
    if not caution.get("montant") or any(
        r["structured_params"].get("required_doc_type") == "caution_provisoire"
        or r["structured_params"].get("caution_amount_mad")
        for r in requirements
    ):
        return
    requirements.append({
        "categorie": "financier",
        "texte": f"Cautionnement provisoire : {caution['montant']} DH (source à retrouver)",
        "page": pages[0].num,
        "extrait_source": "",
        "eliminatoire": True,
        "confiance": 0.0,
        "verified": False,
        "structured_params": {
            "required_doc_type": "caution_provisoire",
            "caution_amount_mad": {"brut": str(caution["montant"]), "valeur": caution["montant"]},
        },
    })
