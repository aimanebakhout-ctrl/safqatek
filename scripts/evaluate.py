"""Precision and recall of the extraction against a hand-made checklist (section 13).

Usage: python -m scripts.evaluate tender.pdf truth.json
Truth format: see samples/verite_demo.json
"""
import json
import sys
import time

from rapidfuzz import fuzz

from app import extraction, ingestion, llm
from app.verification import normalize


def score(expected: list[dict], found: list[dict]) -> dict:
    unused = list(found)
    matched, missed, params_total, params_ok = 0, [], 0, 0
    for truth in expected:
        hit = next((f for f in unused if f["page"] == truth["page"]
                    and fuzz.partial_ratio(normalize(truth["mots"]), normalize(f["extrait_source"])) >= 85), None)
        params_total += len(truth.get("params", {}))
        if not hit:
            missed.append(truth)
            continue
        unused.remove(hit)
        matched += 1
        for name, value in truth.get("params", {}).items():
            got = hit["structured_params"].get(name)
            params_ok += (got.get("valeur") if isinstance(got, dict) else got) == value
    return {
        "attendues": len(expected),
        "trouvees": len(found),
        "precision": round(matched / len(found), 3) if found else 0.0,
        "rappel": round(matched / len(expected), 3) if expected else 0.0,
        "parametres_corrects": f"{params_ok}/{params_total}",
        "eliminatoires_oubliees": [t["mots"] for t in missed if t.get("eliminatoire")],
        "manquees": [t["mots"] for t in missed],
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[2], encoding="utf-8") as handle:
        truth = json.load(handle)["requirements"]
    started = time.perf_counter()
    provider = llm.get_provider()
    result = extraction.extract(provider, ingestion.read_pdf(sys.argv[1]))
    report = score(truth, result["requirements"])
    stats = result["extraits"]
    report["taux_extraits_non_confirmes"] = (
        round(stats["non_confirmes"] / stats["total"], 3) if stats["total"] else 0.0)
    report["date_limite"] = result["champs"].get("date_limite")
    report.update(mode=provider.name, duree_s=round(time.perf_counter() - started, 2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
