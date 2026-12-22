from pathlib import Path
from types import SimpleNamespace as NS

import httpx
from fastapi.testclient import TestClient

from app import llm, rules, verification
from app.main import app

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "cps_demo_fictif.pdf"


def test_exact_quote_cannot_cut_off_a_negation():
    page = "Le titulaire n'est pas autorisé à sous-traiter le lot."
    assert not verification.verify_quote("autorisé à sous-traiter le lot", page)
    assert verification.verify_quote("n'est pas autorisé à sous-traiter", page)
    other = "Aucune avance n'est prévue. Le titulaire doit assurer la formation."
    assert verification.verify_quote("Le titulaire doit assurer la formation.", other)


def test_qualification_must_match_the_quote():
    params = {"required_qualification": {"secteur": "BTP", "classe": "5"}}
    quote = "Qualification exigée : secteur BTP classe 1"
    assert verification.verify_params(params, quote)[1] == ["required_qualification"]
    params["required_qualification"]["classe"] = "1"
    assert verification.verify_params(params, quote)[1] == []


def test_missed_threshold_is_not_conforme():
    req = NS(structured_params={"min_count": {"valeur": 1}}, verified=True, confiance=0.9,
             eliminatoire=True, extrait_source="une référence d'au moins 500 000 DH")
    profile = NS(references=[NS(montant=1, annee=2020)])
    assert rules.verify(req, profile, rules.Context(None)).statut == "À vérifier"


def test_rate_limit_is_retried(monkeypatch):
    request = httpx.Request("POST", "https://example.test")
    answers = [httpx.Response(429, headers={"retry-after": "2"}, request=request),
               httpx.Response(200, request=request)]
    waits = []
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: answers.pop(0))
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    assert llm.post_with_retry("https://example.test").status_code == 200
    assert waits == [2.0]


def test_matrix_follows_profile_changes():
    with TestClient(app) as client:
        files = {"file": ("cps.pdf", SAMPLE.read_bytes())}
        tid = client.post("/tenders", files=files).json()["tender_id"]
        data = {"raison_sociale": "Changement"}
        pid = client.post("/profiles", json=data).json()["id"]

        def deposit():
            lines = client.get(f"/tenders/{tid}/matrix?profile_id={pid}").json()["lignes"]
            return [line["statut"] for line in lines if line["regle"] == "R4"]

        assert deposit() == ["Manquant"]
        data["documents"] = [{"type": "caution_provisoire", "montant": 20000,
                              "tender_reference": "01/2027/DEMO"}]
        client.put(f"/profiles/{pid}", json=data)
        assert deposit() == ["Conforme"]
        client.delete(f"/tenders/{tid}")
        client.delete(f"/profiles/{pid}")
