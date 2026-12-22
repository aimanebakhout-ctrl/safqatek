"""Window splitting, validation, retry, verification and de-duplication."""
import hashlib
from datetime import datetime

from pydantic import ValidationError
from rapidfuzz import fuzz

from . import config, verification
from .ingestion import Page
from .llm import SYSTEM_PROMPT
from .schemas import Extraction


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


def to_requirement(item, by_num: dict, in_window: set) -> dict:
    page = by_num.get(item.source.page) if item.source.page in in_window else None
    # Image-only pages have no independent text, so they can never be verified.
    verified = bool(page and page.method != "image"
                    and verification.verify_quote(item.source.extrait, page.text))
    params, rejected = verification.verify_params(
        item.structured_params.model_dump(), item.source.extrait)
    return {
        "categorie": item.categorie,
        "texte": item.texte,
        "page": item.source.page,
        "extrait_source": item.source.extrait,
        "eliminatoire": item.eliminatoire,
        "confiance": item.confiance,
        "verified": verified and not rejected,
        "structured_params": params,
    }


def retry_unverified(provider, window: list[Page], found: list[dict], by_num: dict) -> list[dict]:
    """Section 7.1: ask once more for quotes that failed. Lines are never dropped."""
    text_pages = {p.num for p in window if p.method != "image"}
    failed = [r for r in found if not r["verified"] and r["page"] in text_pages]
    if not failed:
        return found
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


def parse_deadline(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value).replace(tzinfo=None) if value else None
    except ValueError:
        return None


def extract(provider, pages: list[Page], on_progress=lambda done, total: None) -> dict:
    by_num = {p.num: p for p in pages}
    tender: dict = {}
    criteria: dict = {}
    requirements: list[dict] = []
    all_windows = windows(pages)
    for index, window in enumerate(all_windows, start=1):
        result = extract_window(provider, window)
        for key, value in result.tender.model_dump().items():
            if value and not tender.get(key):
                tender[key] = value
        for criterion in result.criteres_attribution:
            criteria.setdefault(criterion.libelle.lower(), criterion.model_dump())
        in_window = {p.num for p in window}
        found = [to_requirement(i, by_num, in_window) for i in result.requirements]
        for requirement in retry_unverified(provider, window, found, by_num):
            duplicate = any(
                r["page"] == requirement["page"]
                and verification.numbers(r["extrait_source"]) == verification.numbers(requirement["extrait_source"])
                and fuzz.ratio(r["extrait_source"], requirement["extrait_source"]) > 92
                for r in requirements
            )
            if not duplicate:
                requirements.append(requirement)
        on_progress(index, len(all_windows))

    _add_caution(tender, requirements, pages)
    return {"tender": tender, "requirements": requirements, "criteres": list(criteria.values())}


def _add_caution(tender: dict, requirements: list[dict], pages: list[Page]) -> None:
    """A deposit reported only in the tender header still needs a line in the matrix."""
    caution = tender.get("caution_provisoire") or {}
    if not caution.get("montant") or any(
        r["structured_params"].get("required_doc_type") == "caution_provisoire" for r in requirements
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
        "structured_params": {"required_doc_type": "caution_provisoire"},
    })
