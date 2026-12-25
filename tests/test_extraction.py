import json

import pytest
from types import SimpleNamespace as NS

from app import extraction, rules, verification
from app.ingestion import Page

PAGE = "Le concurrent doit justifier de 1,6 MDH. Il ne doit pas sous-traiter le lot principal."


def test_quote_numbers_are_exact():
    assert verification.verify_quote("justifier de 1,6 MDH", PAGE)
    assert not verification.verify_quote("justifier de 1,5 MDH", PAGE)


def test_quote_cannot_drop_a_negation():
    assert not verification.verify_quote("Il doit sous-traiter le lot principal", PAGE)


@pytest.mark.parametrize("raw,value", [
    ("1,5 MDH", 1_500_000), ("1 500 000,00 DH", 1_500_000), ("1.500.000 DH", 1_500_000),
    ("au moins deux", 2), ("5 dernières années", 5), ("2 millions de dirhams", 2_000_000),
])
def test_parse_value(raw, value):
    assert verification.parse_value(raw) == value


def test_wrong_llm_value_is_rejected():
    params = {"min_amount_mad": {"brut": "1,6 MDH", "valeur": 1_500_000}}
    assert verification.verify_params(params, "un montant de 1,6 MDH") == ({}, ["min_amount_mad"])


def test_windows_overlap_by_one_page():
    pages = [Page(i, "", "natif") for i in range(1, 12)]
    assert [[p.num for p in w] for w in extraction.windows(pages, 5)] == [
        [1, 2, 3, 4, 5], [5, 6, 7, 8, 9], [9, 10, 11]]


def test_invalid_llm_output_is_rejected_after_one_retry():
    class Broken:
        calls = 0

        def extract(self, _pages):
            self.calls += 1
            return json.dumps({"unexpected": True})

    provider = Broken()
    with pytest.raises(ValueError):
        extraction.extract_window(provider, [Page(1, "x", "natif")])
    assert provider.calls == 2


def test_amount_split_across_lines_is_verified():
    assert verification.verify_quote("un montant de 500 000 DH", "un montant de 500\n000 DH exigé")


def test_header_values_without_llm_sources_are_recovered_from_the_page():
    page_text = ("Appel d'offres ouvert n° 01/2027/DEMO.\n"
                 "La date limite de dépôt des plis est fixée au 15/02/2027 à 10h00.")
    answer = json.dumps({
        "tender": {
            "reference": "01/2027/DEMO",
            "date_limite": "15/02/2027 à 10h00",
            "sources": {"reference": None, "maitre_ouvrage": None,
                        "objet": None, "date_limite": None},
        },
        "requirements": [],
        "criteres_attribution": [],
    })

    class Unsourced:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Unsourced(), [Page(1, page_text, "natif")])
    champs = result["champs"]
    assert champs["reference"]["verifie"]
    assert champs["reference"]["page"] == 1
    assert "01/2027/DEMO" in champs["reference"]["extrait"]
    assert champs["date_limite"]["verifie"]
    assert champs["date_limite"]["valeur"] == "2027-02-15T10:00"
    assert champs["date_limite"]["page"] == 1
    assert "15/02/2027 à 10h00" in champs["date_limite"]["extrait"]


def test_header_sources_are_retried_once_when_first_answer_lacks_them():
    page_text = "Appel d'offres n° AO 2027/01 pour la fourniture de matériel."
    first = json.dumps({
        "tender": {"reference": "REF-INVENTEE",
                   "sources": {"reference": None, "maitre_ouvrage": None,
                               "objet": None, "date_limite": None}},
        "requirements": [], "criteres_attribution": [],
    })
    second = json.dumps({
        "tender": {"reference": "AO 2027/01",
                   "sources": {"reference": {"page": 1, "extrait": "Appel d'offres n° AO 2027/01"}}},
        "requirements": [], "criteres_attribution": [],
    })

    class Retrying:
        name = "llm"
        calls = 0

        def extract(self, _pages):
            self.calls += 1
            return first if self.calls == 1 else second

    provider = Retrying()
    result = extraction.extract(provider, [Page(1, page_text, "natif")])
    assert provider.calls == 2
    assert result["champs"]["reference"]["verifie"]
    assert result["champs"]["reference"]["valeur"] == "AO 2027/01"
    assert result["champs"]["reference"]["page"] == 1
    assert result["champs"]["reference"]["extrait"] == "Appel d'offres n° AO 2027/01"


def test_criterion_without_source_is_recovered_from_the_page():
    page_text = "Qualifications du prestataire : 40 points."
    answer = json.dumps({
        "tender": {},
        "requirements": [],
        "criteres_attribution": [{"libelle": "Qualifications du prestataire", "ponderation": 40,
                                  "source": None}],
    })

    class Unsourced:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Unsourced(), [Page(1, page_text, "natif")])
    crit = result["criteres"][0]
    assert crit["verifie"] and crit["page"] == 1
    assert crit["extrait"] == "Qualifications du prestataire : 40 points."


def test_unlabelled_deposit_amount_runs_rule_caution_without_duplicate_line():
    quote = ("Le cautionnement provisoire à remettre est fixé à la somme de "
             "QUARANTE CINQ MILLE DIRHAMS (45.000,00) DHS.")
    answer = json.dumps({
        "tender": {"caution_provisoire": {"montant": 45000, "forme": "DIRHAMS"}},
        "requirements": [{
            "categorie": "financier",
            "texte": quote,
            "eliminatoire": True,
            "source": {"page": 1, "extrait": quote},
            "confiance": 1.0,
            "structured_params": {
                "caution_amount_mad": {"brut": "45.000,00", "valeur": 45000},
            },
        }],
        "criteres_attribution": [],
    })

    class Labelled:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Labelled(), [Page(1, quote, "natif")])
    assert len(result["requirements"]) == 1  # no placeholder duplicate
    assert result["requirements"][0]["verified"]
    params = result["requirements"][0]["structured_params"]
    assert params["required_doc_type"] == "caution_provisoire"
    assert params["caution_amount_mad"]["valeur"] == 45000
    assert verification.verify_params({"caution_form": "DIRHAMS"}, quote) == ({}, ["caution_form"])

    empty_profile = NS(documents=[], references=[], qualifications=[])
    ctx = rules.Context(None, "AO 38-2014")
    check = rules.verify(NS(**{k: v for k, v in result["requirements"][0].items()
                               if k in ("structured_params", "confiance", "eliminatoire", "verified")
                               } | {"extrait_source": quote}), empty_profile, ctx)
    assert (check.rule, check.statut) == ("R4", "Manquant")


def test_deposit_form_is_never_a_currency_or_an_amount():
    quote = "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement de l'offre."
    answer = json.dumps({
        "tender": {"caution_provisoire": {"montant": 20000, "forme": "DIRHAMS"}},
        "requirements": [{
            "categorie": "financier", "texte": quote, "eliminatoire": True,
            "source": {"page": 1, "extrait": quote}, "confiance": 1.0,
            "structured_params": {"required_doc_type": "caution_provisoire",
                                  "caution_amount_mad": {"brut": "20 000,00 DH", "valeur": 20000},
                                  "caution_form": "20 000,00 DH"},
        }],
        "criteres_attribution": [],
    })

    class Provider:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Provider(), [Page(1, quote, "natif")])
    assert result["tender"]["caution_provisoire"]["forme"] is None
    assert "caution_form" not in result["requirements"][0]["structured_params"]
    assert extraction._clean_caution({"forme": "caution personnelle et solidaire"}) == {
        "forme": "caution bancaire"}


def test_noise_and_cross_window_duplicates_are_removed():
    lines = [
        "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement de l'offre.",
        "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement de l'offre",
        "Le concurrent retenu doit fournir une attestation fiscale délivrée depuis moins d'un an.",
        "Le concurrent retenu doit fournir une attestation de la CNSS délivrée depuis moins d'un an.",
        "Seuls les matériaux Marocains sont utilisés sinon il est fait application de l'article 38.",
        "Le sable de mer ne doit pas contenir de grains passant au tamis de 0.1 mm.",
    ]
    requirements = []
    for i, line in enumerate(lines, start=1):
        requirements.append({
            "categorie": "technique", "texte": line, "eliminatoire": False,
            "source": {"page": 1, "extrait": line}, "confiance": 0.9,
            "structured_params": {},
        })
    answer = json.dumps({"tender": {}, "requirements": requirements, "criteres_attribution": []})

    class Provider:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Provider(), [Page(1, " ".join(lines), "natif")])
    texts = [r["texte"] for r in result["requirements"]]
    assert len(texts) == 3  # one deposit, one fiscale, one CNSS
    assert any("cautionnement provisoire" in t for t in texts)
    assert any("attestation fiscale" in t for t in texts)
    assert any("CNSS" in t for t in texts)


def test_explicit_elimination_clause_is_recovered_with_its_source():
    quote = "Tout concurrent ayant obtenu une note technique inférieure à 50/100 sera éliminé."
    answer = json.dumps({"tender": {}, "requirements": [], "criteres_attribution": []})

    class Silent:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Silent(), [Page(1, "Note technique.\n" + quote, "natif")])
    assert len(result["requirements"]) == 1
    line = result["requirements"][0]
    assert line["eliminatoire"] and line["verified"]
    assert line["page"] == 1 and line["extrait_source"] == quote


def test_elimination_clause_marks_existing_requirement_instead_of_duplicating():
    quote = "Le cautionnement provisoire est fixé à 20 000,00 DH, sous peine d'écartement de l'offre."
    answer = json.dumps({
        "tender": {},
        "requirements": [{
            "categorie": "financier", "texte": quote, "eliminatoire": False,
            "source": {"page": 1, "extrait": quote}, "confiance": 0.9,
            "structured_params": {"required_doc_type": "caution_provisoire"},
        }],
        "criteres_attribution": [],
    })

    class Provider:
        name = "llm"

        def extract(self, _pages):
            return answer

    result = extraction.extract(Provider(), [Page(1, "Article 4.\n" + quote, "natif")])
    assert len(result["requirements"]) == 1
    assert result["requirements"][0]["eliminatoire"] is True
