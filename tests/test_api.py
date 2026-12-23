"""End to end with the fictitious tender: upload, check, correct, export."""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "cps_demo_fictif.pdf"


def test_full_flow():
    with TestClient(app) as client:
        files = {"file": ("cps.pdf", SAMPLE.read_bytes(), "application/pdf")}
        response = client.post("/tenders", files=files)
        assert response.status_code == 202
        tid = response.json()["tender_id"]
        status = client.get(f"/tenders/{tid}/status").json()
        assert status["status"] == "termine", status

        matrix = client.get(f"/tenders/{tid}/matrix?profile_id=1").json()
        by_rule = {line["regle"]: line["statut"] for line in matrix["lignes"]}
        assert by_rule["R4"] == "Manquant"
        assert by_rule["R5"] == "Conforme"
        assert "Expiré" in [line["statut"] for line in matrix["lignes"]]
        assert all(line["page"] and line["extrait"] for line in matrix["lignes"])

        line = matrix["lignes"][0]
        patched = client.patch(f"/checks/{line['id']}", json={"decision": "corrigee", "statut": "À vérifier"})
        assert patched.json()["decision"] == "corrigee"
        rerun = client.post(f"/tenders/{tid}/check?profile_id=1").json()
        assert rerun[0]["statut"] == "À vérifier"  # human decisions survive a re-run

        assert client.get(f"/tenders/{tid}/page/1").headers["content-type"] == "image/png"
        assert client.get(f"/ui/tenders/{tid}?profile_id=1").status_code == 200
        pdf = client.get(f"/tenders/{tid}/export?profile_id=1")
        assert pdf.content.startswith(b"%PDF")
        assert client.delete(f"/tenders/{tid}").status_code == 204


def test_demo_tender_seeded_and_exportable():
    """The shared demo link works out of the box and the PDF never 500s."""
    with TestClient(app) as client:
        page = client.get("/ui/tenders/1")
        assert page.status_code == 200
        assert "Matrice de conformité" in page.text
        matrix = client.get("/tenders/1/matrix?profile_id=1").json()
        assert len(matrix["lignes"]) == 5
        assert all(line["page"] and line["extrait"] for line in matrix["lignes"])
        pdf = client.get("/tenders/1/export?profile_id=1")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_rejects_non_pdf_and_foreign_origin():
    with TestClient(app) as client:
        assert client.post("/tenders", files={"file": ("a.pdf", b"hello")}).status_code == 415
        response = client.post("/profiles", json={"raison_sociale": "x"},
                               headers={"origin": "https://evil.example"})
        assert response.status_code == 403


def test_profile_form():
    with TestClient(app) as client:
        form = {"raison_sociale": "PME", "references": "Site web;100000;2025;Client",
                "documents": "attestation_cnss;2026-11-01"}
        assert client.post("/ui/profiles", data=form, follow_redirects=False).status_code == 303
        bad = client.post("/ui/profiles", data={**form, "references": "Site;abc;2025"})
        assert bad.status_code == 200 and "montant" in bad.text
