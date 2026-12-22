from datetime import date, datetime
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app import db, extraction, llm, rules, verification
from app.ingestion import Page
from app.main import app

CTX = rules.Context(datetime(2027, 1, 15, 10), "12/2026", date(2026, 12, 22))


def req(params, quote="", eliminatoire=True, verified=True):
    return NS(structured_params=params, verified=verified, confiance=0.9,
              eliminatoire=eliminatoire, extrait_source=quote)


def profile(documents=(), references=(), qualifications=()):
    return NS(documents=list(documents), references=list(references),
              qualifications=list(qualifications))


def deposit(forme, montant=20000):
    return NS(type="caution_provisoire", montant=montant, forme=forme,
              tender_reference="12/2026", date_emission=None, date_expiration=None)


CAUTION = {"required_doc_type": "caution_provisoire", "caution_amount_mad": {"valeur": 20000},
           "caution_form": "caution bancaire"}


@pytest.mark.parametrize("documents,expected", [
    ([], "Manquant"),
    ([deposit("bancaire")], "Conforme"),
    ([deposit("chèque certifié")], "Non conforme"),
    ([deposit("bancaire", 10)], "Non conforme"),
    ([deposit(None)], "À vérifier"),
])
def test_r4_statuses(documents, expected):
    assert rules.verify(req(CAUTION), profile(documents), CTX).statut == expected


@pytest.mark.parametrize("params,references,expected", [
    ({"min_count": {"valeur": 1}}, [NS(montant=1, annee=2026)], "Conforme"),
    ({"min_count": {"valeur": 2}}, [], "Non conforme"),
])
def test_r5_statuses(params, references, expected):
    assert rules.verify(req(params), profile(references=references), CTX).statut == expected


def test_expiry_needs_a_verified_deadline():
    document = NS(type="caution_x", date_emission=date(2026, 1, 1), date_expiration=date(2027, 6, 1))
    document.type = "agrement"
    requirement = req({"required_doc_type": "agrement"})
    requirement.structured_params = {"required_doc_type": "agrement"}
    unknown = rules.Context(None, today=date(2026, 12, 22))
    assert rules.rule_document(requirement, profile([document]), unknown).statut == "À vérifier"
    assert rules.rule_document(requirement, profile([document]), CTX).statut == "Conforme"


def test_minor_severity():
    assert rules.verify(req({}, eliminatoire=False), profile(), CTX).gravite == "mineur"
    assert rules.verify(req({}, eliminatoire=False, verified=False), profile(), CTX).gravite == "majeur"


@pytest.mark.parametrize("quote,ok", [
    ("date limite fixée au 15/02/2027 à 10h00", True),
    ("date limite fixée au 15 février 2027 à 10 heures", True),
    ("date limite fixée au 16/02/2027 à 10h00", False),
    ("date limite fixée au 15/02/2027 à 11h00", False),
    ("date limite fixée au 15/02/2027", False),
])
def test_deadline_must_match_the_quote(quote, ok):
    assert verification.verify_deadline(datetime(2027, 2, 15, 10), quote) is ok


def test_invented_header_is_not_verified():
    page = Page(1, "La date limite est le 15/02/2027.", "natif")
    source = NS(page=1, extrait="La date limite est le 15/02/2027.")
    good = extraction.header_field("date_limite", "2027-02-15T00:00", source, {1: page}, {1})
    wrong = extraction.header_field("date_limite", "2027-03-15T00:00", source, {1: page}, {1})
    assert good["verifie"] and not wrong["verifie"]


def test_sample_header_is_sourced_and_deadline_editable():
    pages = [Page(1, "Appel d'offres ouvert n° 01/2027. La date limite est le 15/02/2027 à 10h00.", "natif")]
    result = extraction.extract(llm.Demo(), pages)
    assert result["champs"]["date_limite"]["verifie"]
    assert result["champs"]["reference"]["page"] == 1
    with TestClient(app) as client:
        with open("samples/cps_demo_fictif.pdf", "rb") as handle:
            tid = client.post("/tenders", files={"file": ("a.pdf", handle)}).json()["tender_id"]
        header = client.get(f"/tenders/{tid}/header").json()
        assert all(f["verifie"] for f in header["champs"].values()), header
        assert all(c["verifie"] for c in header["criteres"]), header
        response = client.put(f"/tenders/{tid}/deadline", json={"date_limite": "2027-03-01T12:00"})
        assert response.json()["date_limite"].startswith("2027-03-01")
        assert client.get(f"/ui/tenders/{tid}?profile_id=1").status_code == 200
        client.delete(f"/tenders/{tid}")


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE tenders (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE documents (id INTEGER PRIMARY KEY)"))
    monkeypatch.setattr(db, "engine", engine)
    db._add_missing_columns()
    assert "header" in [c["name"] for c in inspect(engine).get_columns("tenders")]


def test_r1_unknown_deadline():
    assert "non identifiée" in rules.rule_deadline([], rules.Context(None))


def test_session_purge_keeps_test_profiles():
    from app.main import purge_session
    with TestClient(app) as client:
        pid = client.post("/profiles", json={"raison_sociale": "Réel"}).json()["id"]
        with open("samples/cps_demo_fictif.pdf", "rb") as handle:
            tid = client.post("/tenders", files={"file": ("a.pdf", handle)}).json()["tender_id"]
        purge_session()
        assert client.get(f"/tenders/{tid}/status").status_code == 404
        assert client.get(f"/profiles/{pid}").status_code == 404
        assert client.get("/profiles/1").status_code == 200
