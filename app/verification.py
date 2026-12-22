"""Quote and number verification (section 7.1). The LLM reads; the code compares."""
import re
import unicodedata
from datetime import date, datetime

from rapidfuzz import fuzz

from . import config

NEGATIONS = {"ne", "pas", "non", "aucun", "aucune", "sans", "ni", "jamais"}
WORD_NUMBERS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
    "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
}
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]
_NUMBER = re.compile(r"\d+(?:[ .]\d{3}(?!\d))*(?:,\d+)?|\d+(?:\.\d+)?")


def normalize(text: str) -> str:
    """Lowercase, undo line-break hyphenation, drop punctuation but keep decimal marks."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", " ", text)
    text = re.sub(r"[^\w.,%]+", " ", text)
    return " ".join(text.split())


def to_number(raw: str) -> float:
    raw = raw.replace(" ", "")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", raw):
        raw = raw.replace(".", "")
    return float(raw)


def numbers(text: str) -> list[float]:
    # PDF text often splits "500 000" across two lines.
    text = " ".join(unicodedata.normalize("NFKC", text).split())
    return [to_number(m) for m in _NUMBER.findall(text)]


def parse_value(brut: str) -> float | None:
    """Recompute a normalized value from the quoted text. None means ambiguous."""
    text = normalize(brut)
    found = numbers(brut)
    if not found:
        words = [WORD_NUMBERS[w] for w in text.split() if w in WORD_NUMBERS]
        return float(words[0]) if len(set(words)) == 1 else None
    if len(set(found)) != 1:
        return None
    value = found[0]
    if re.search(r"\b(mdh|millions?)\b", text) or re.search(r"\dmdh\b", text):
        value *= 1_000_000
    elif re.search(r"\b(kdh|mille)\b", text):
        value *= 1_000
    return value


def _contains_phrase(phrase: str, text: str) -> bool:
    return f" {phrase} " in f" {text} "


def _negated_context(quote: str, page_text: str) -> bool:
    """True if every sentence holding the quote has a negation that the quote leaves out."""
    sentences = [normalize(s) for s in re.split(r"(?<=[.;!?])\s+|\n\s*\n", page_text)]
    sentences = [s for s in sentences if s]
    kept = NEGATIONS & set(quote.split())
    found = False
    for end in range(len(sentences)):
        for start in range(end, -1, -1):  # shortest run of sentences ending here
            span = " ".join(sentences[start:end + 1])
            if quote in span:
                if NEGATIONS & set(span.split()) <= kept:
                    return False
                found = True
                break
    return found


def verify_quote(extrait: str, page_text: str) -> bool:
    quote, page = normalize(extrait), normalize(page_text)
    if not quote or len(page) < len(quote) * 0.8:
        return False
    alignment = fuzz.partial_ratio_alignment(quote, page)
    if alignment is None or alignment.score < config.FUZZY_MIN:
        return False
    # Every number must exist exactly on the page: "1,5" never validates "1,6".
    page_numbers = set(numbers(page_text))
    if any(n not in page_numbers for n in numbers(extrait)):
        return False
    # A fuzzy match must not add or lose a negation.
    window = page[max(0, alignment.dest_start - 5): alignment.dest_end + 5]
    quote_neg = {w for w in quote.split() if w in NEGATIONS}
    page_neg = {w for w in window.split()[1:-1] if w in NEGATIONS}
    if quote in page:
        return not _negated_context(quote, page_text)
    return quote_neg >= page_neg and all(_contains_phrase(w, window) for w in quote_neg)


def verify_params(params: dict, extrait: str) -> tuple[dict, list[str]]:
    """Keep numeric parameters only if their raw text is in the quote and re-parses."""
    clean, rejected = {}, []
    quote = normalize(extrait)
    for name, value in params.items():
        if value is None:
            continue
        if name == "required_qualification":
            level = normalize(str(value["classe"]))
            sector = normalize(value.get("secteur", ""))
            if (not level or not re.search(rf"\bclasse {re.escape(level)}\b", quote)
                    or (sector and not _contains_phrase(sector, quote))):
                rejected.append(name)
            else:
                clean[name] = value
            continue
        if name == "caution_form":
            if caution_forms(value) and _contains_phrase(normalize(value), quote):
                clean[name] = value
            else:
                rejected.append(name)
            continue
        if name == "required_doc_type":
            clean[name] = value
            continue
        brut = normalize(value["brut"])
        computed = parse_value(value["brut"])
        claimed = value.get("valeur")
        if not brut or not _contains_phrase(brut, quote) or computed is None:
            rejected.append(name)
        elif claimed is not None and abs(claimed - computed) > 0.005:
            rejected.append(name)
        else:
            clean[name] = {"brut": value["brut"], "valeur": computed}
    return clean, rejected


def dates_in(text: str) -> list[date]:
    """French dates, written 15/02/2027, 15-02-2027 or 15 février 2027."""
    text = " ".join(unicodedata.normalize("NFKC", text).lower().split())
    found = [(y, m, d) for d, m, y in re.findall(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", text)]
    for d, month, y in re.findall(rf"\b(\d{{1,2}})(?:er)? ({'|'.join(MONTHS)}) (\d{{4}})\b", text):
        found.append((y, MONTHS.index(month) + 1, d))
    result = []
    for y, m, d in found:
        try:
            result.append(date(int(y), int(m), int(d)))
        except ValueError:
            continue
    return result


def verify_deadline(value: datetime, extrait: str) -> bool:
    """The quote must hold exactly this date and, if it gives an hour, exactly this hour."""
    if set(dates_in(extrait)) != {value.date()}:
        return False
    hours = {(int(h), int(m or 0)) for h, m in
             re.findall(r"\b([01]?\d|2[0-3]) ?(?:h|heures?|:) ?([0-5]\d)?(?!\w)", extrait.lower())}
    return hours == {(value.hour, value.minute)} if hours else (value.hour, value.minute) == (0, 0)


def caution_forms(text: str) -> set[str]:
    text = normalize(text)
    patterns = {"caution bancaire": r"bancaire|personnelle et solidaire",
                "chèque": r"ch[eè]que", "espèces": r"esp[eè]ces|num[eé]raire"}
    return {name for name, pattern in patterns.items() if re.search(pattern, text)}


DOC_PATTERNS = {
    "attestation_fiscale": r"(?:attestation|certificat)[^.;]{0,60}fiscale|situation fiscale",
    "attestation_cnss": r"(?:attestation|certificat)[^.;]{0,60}cnss",
    "registre_commerce": r"registre de commerce|registre du commerce",
    "caution_provisoire": r"cautionnement provisoire|caution provisoire|caution personnelle et solidaire",
}
_DEPOSIT_AMOUNT = re.compile(
    r"(\d[\d .]*(?:,\d+)?|\d[\d.]*)\s*\)?\s*(million\s+de\s+dirhams|mdh|millions?|dirhams?|dhs?|mad)\b",
    re.I,
)
_FORM_PHRASES = ("caution bancaire", "caution personnelle et solidaire",
                 "chèque certifié", "chèque", "espèces")


def infer_doc_params(params: dict, quote: str) -> dict:
    """Complete document/deposit parameters from a verified quote when the LLM left them implicit.

    Only patterns actually present in the quote are used: the code compares, never invents.
    """
    out = dict(params)
    low = normalize(quote)
    kind = out.get("required_doc_type")
    if not kind:
        for name, pattern in DOC_PATTERNS.items():
            if re.search(pattern, low):
                out["required_doc_type"] = kind = name
                break
    if kind == "caution_provisoire":
        if not out.get("caution_amount_mad"):
            found = []
            for raw, unit in _DEPOSIT_AMOUNT.findall(quote):
                value = parse_value(f"{raw.strip()} {unit}")
                if value is not None:
                    found.append({"brut": f"{raw.strip()} {unit}", "valeur": value})
            if len({item["valeur"] for item in found}) == 1:
                out["caution_amount_mad"] = found[0]
        if not out.get("caution_form"):
            for phrase in _FORM_PHRASES:
                if _contains_phrase(phrase, low):
                    out["caution_form"] = phrase
                    break
    return out
