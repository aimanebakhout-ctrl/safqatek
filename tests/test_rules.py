from datetime import date, datetime
from types import SimpleNamespace as NS

from app import rules

CTX = rules.Context(datetime(2027, 1, 15, 10), "12/2026", date(2026, 12, 22))


def req(params=None, verified=True, confiance=0.9, eliminatoire=True):
    return NS(structured_params=params or {}, verified=verified, confiance=confiance,
              eliminatoire=eliminatoire)


def doc(kind, emission=date(2026, 10, 1), expiration=None, montant=None, ref=None):
    return NS(type=kind, date_emission=emission, date_expiration=expiration,
              montant=montant, tender_reference=ref)


def profile(documents=(), references=(), qualifications=()):
    return NS(documents=list(documents), references=list(references), qualifications=list(qualifications))


def run(params, p, **kw):
    return rules.verify(req(params, **kw), p, CTX)


CNSS = {"required_doc_type": "attestation_cnss"}
CAUTION = {"required_doc_type": "caution_provisoire", "caution_amount_mad": {"valeur": 20000}}
REFS = {"min_count": {"valeur": 2}, "min_amount_mad": {"valeur": 500000}, "max_age_years": {"valeur": 5}}
QUAL = {"required_qualification": {"secteur": "BTP", "classe": "3"}}


def test_document_missing_present_expired():
    missing = run(CNSS, profile())
    assert (missing.statut, missing.gravite) == ("Manquant", "majeur")  # asked at award
    assert run(CNSS, profile([doc("attestation_cnss")])).statut == "Conforme"
    assert run(CNSS, profile([doc("attestation_cnss", date(2025, 1, 1))])).statut == "Expiré"
    assert run(CNSS, profile([doc("attestation_cnss", None)])).statut == "À vérifier"


def test_caution():
    assert run(CAUTION, profile()).statut == "Manquant"
    assert run(CAUTION, profile([doc("caution_provisoire", montant=10000, ref="12/2026")])).statut == "Non conforme"
    assert run(CAUTION, profile([doc("caution_provisoire", montant=20000, ref="12/2026")])).statut == "Conforme"
    other = profile([doc("caution_provisoire", montant=20000, ref="99/2020")])
    assert run(CAUTION, other).statut == "Manquant"


def test_references():
    good = NS(montant=600000, annee=2025)
    too_old = NS(montant=600000, annee=2015)
    assert run(REFS, profile(references=[good, good])).statut == "Conforme"
    assert run(REFS, profile(references=[good, too_old])).statut == "Non conforme"


def test_qualification_lower_number_is_higher():
    def held(classe):
        return profile(qualifications=[{"secteur": "btp", "classe": classe}])
    assert run(QUAL, held("2")).statut == "Conforme"
    assert run(QUAL, held("4")).statut == "Non conforme"
    assert run({"required_qualification": {"secteur": "", "classe": "3"}}, held("1")).statut == "À vérifier"


def test_never_conforme_by_default():
    owned = profile([doc("attestation_cnss")])
    assert run({}, owned).statut == "À vérifier"
    assert run(CNSS, owned, verified=False).statut == "À vérifier"
    assert run(CNSS, owned, confiance=0.2).statut == "À vérifier"


def test_deadline_alert():
    short = rules.Context(datetime(2026, 12, 24), today=date(2026, 12, 22))
    missing = rules.Result("Manquant", "", "éliminatoire", "R4")
    assert "Alerte" in rules.rule_deadline([(req(CAUTION), missing)], short)
    assert rules.rule_deadline([(req(CAUTION), missing)], CTX) is None
    assert "dépassée" in rules.rule_deadline([], rules.Context(datetime(2026, 1, 1), today=date(2026, 12, 22)))
