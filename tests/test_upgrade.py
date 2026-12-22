import io
import json
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import extraction, ingestion, llm
from app.main import app
from scripts.evaluate import score

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PAGE = "Le concurrent doit fournir une attestation fiscale délivrée depuis moins d'un an."


def answer(extrait):
    return json.dumps({"requirements": [{
        "categorie": "administratif", "texte": "Attestation fiscale", "confiance": 0.9,
        "source": {"page": 1, "extrait": extrait}}]})


class Fake:
    name = "llm"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def extract(self, _pages):
        self.calls += 1
        return self.answers[min(self.calls, len(self.answers)) - 1]


def test_bad_quote_is_retried_then_replayed_from_cache():
    pages = [ingestion.Page(1, PAGE, "natif")]
    provider = Fake(answer("phrase inventée par le modèle"), answer(PAGE))
    first = extraction.extract(provider, pages)["requirements"]
    assert provider.calls == 2 and first[0]["verified"] and len(first) == 1

    class Down(Fake):
        def extract(self, _pages):
            raise ConnectionError("API down")

    replay = extraction.extract(Down(), pages)["requirements"]
    assert replay == first


def test_tilted_page_is_straightened():
    image = Image.new("L", (800, 800), 255)
    draw = ImageDraw.Draw(image)
    for y in range(150, 650, 50):
        draw.rectangle([150, y, 650, y + 12], fill=0)
    assert ingestion.skew_angle(image.rotate(3, fillcolor=255)) == -3.0
    assert ingestion.skew_angle(image) == 0.0


def test_evaluation_of_the_sample():
    truth = json.loads((SAMPLES / "verite_demo.json").read_text(encoding="utf-8"))["requirements"]
    pages = ingestion.read_pdf(str(SAMPLES / "cps_demo_fictif.pdf"))
    report = score(truth, extraction.extract(llm.Demo(), pages)["requirements"])
    assert report["rappel"] == 1.0 and report["eliminatoires_oubliees"] == []


def test_word_export_and_profile_deletion():
    with TestClient(app) as client:
        files = {"file": ("cps.pdf", (SAMPLES / "cps_demo_fictif.pdf").read_bytes())}
        tid = client.post("/tenders", files=files).json()["tender_id"]
        profile = client.post("/profiles", json={"raison_sociale": "Temporaire"}).json()
        response = client.get(f"/tenders/{tid}/export?profile_id={profile['id']}&format=docx")
        text = "\n".join(p.text for p in Document(io.BytesIO(response.content)).paragraphs)
        assert "Temporaire" in text
        assert client.delete(f"/profiles/{profile['id']}").status_code == 204
        assert client.get(f"/profiles/{profile['id']}").status_code == 404
        client.delete(f"/tenders/{tid}")
