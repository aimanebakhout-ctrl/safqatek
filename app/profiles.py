"""Create/update profiles and inject the two fictitious test profiles."""
from datetime import date, timedelta

from sqlalchemy import select

from . import models
from .schemas import ProfileIn


def save_profile(db, data: ProfileIn, profile=None, test: bool = False):
    profile = profile or models.CompanyProfile(profil_test=test)
    for field in ("raison_sociale", "ice", "forme_juridique", "effectif"):
        setattr(profile, field, getattr(data, field))
    profile.qualifications = [q.model_dump() for q in data.qualifications]
    profile.documents = [models.Document(**d.model_dump()) for d in data.documents]
    profile.references = [models.Reference(**r.model_dump()) for r in data.references]
    db.add(profile)
    db.commit()
    return profile


def test_profiles() -> list[ProfileIn]:
    today = date.today()
    recent, old = today - timedelta(days=60), today - timedelta(days=500)
    year = today.year
    return [
        ProfileIn(
            raison_sociale="Atlas Digital SARL (profil test)",
            ice="000000000000001",
            forme_juridique="SARL",
            effectif=12,
            documents=[
                {"type": "attestation_fiscale", "date_emission": recent},
                {"type": "attestation_cnss", "date_emission": old},
                {"type": "registre_commerce", "date_emission": recent},
            ],
            references=[
                {"objet": "Portail web communal", "montant": 650000, "annee": year - 1, "client": "Fictif A"},
                {"objet": "Maintenance applicative", "montant": 900000, "annee": year - 2, "client": "Fictif B"},
            ],
        ),
        ProfileIn(
            raison_sociale="Bati Fournitures SA (profil test)",
            ice="000000000000002",
            forme_juridique="SA",
            effectif=45,
            qualifications=[{"secteur": "BTP", "classe": "3"},
                            {"secteur": "informatique", "classe": "4"}],
            documents=[
                {"type": "registre_commerce", "date_emission": recent},
                {"type": "attestation_fiscale", "date_emission": recent},
                {"type": "attestation_cnss", "date_emission": recent},
                {"type": "declaration_honneur", "date_emission": recent},
                {"type": "caution_provisoire", "date_emission": recent,
                 "montant": 20000, "forme": "caution bancaire",
                 "tender_reference": "01/2027/DEMO"},
            ],
            references=[
                {"objet": "Fourniture de mobilier", "montant": 2100000, "annee": year - 3, "client": "Fictif C"},
                {"objet": "Refonte du portail web communal", "montant": 780000, "annee": year - 1, "client": "Fictif D"},
                {"objet": "Infogérance et maintenance applicative", "montant": 950000, "annee": year - 1, "client": "Fictif E"},
            ],
        ),
    ]


def seed(db) -> None:
    if db.scalar(select(models.CompanyProfile).where(models.CompanyProfile.profil_test)):
        return
    for data in test_profiles():
        save_profile(db, data, test=True)
