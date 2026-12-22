"""Database tables (class diagram of the spec, plus the fields its rules need)."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CompanyProfile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    raison_sociale: Mapped[str] = mapped_column(String(200))
    ice: Mapped[str] = mapped_column(String(30), default="")
    forme_juridique: Mapped[str] = mapped_column(String(50), default="")
    effectif: Mapped[int] = mapped_column(default=0)
    profil_test: Mapped[bool] = mapped_column(default=False)
    qualifications: Mapped[list] = mapped_column(JSON, default=list)  # [{"secteur", "classe"}]
    documents: Mapped[list["Document"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    references: Mapped[list["Reference"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(60))
    date_emission: Mapped[date | None]
    date_expiration: Mapped[date | None]
    montant: Mapped[float | None]  # caution only
    forme: Mapped[str | None]  # caution only
    tender_reference: Mapped[str | None]  # caution only
    fichier: Mapped[str | None]  # name or path of the scanned document


class Reference(Base):
    __tablename__ = "references"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    objet: Mapped[str] = mapped_column(String(300))
    montant: Mapped[float]
    annee: Mapped[int]
    client: Mapped[str] = mapped_column(String(200), default="")


class Tender(Base):
    __tablename__ = "tenders"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(100), default="")
    maitre_ouvrage: Mapped[str] = mapped_column(String(300), default="")
    objet: Mapped[str] = mapped_column(Text, default="")
    date_limite: Mapped[datetime | None]
    criteres: Mapped[list] = mapped_column(JSON, default=list)
    # {"champs": {name: {valeur, page, extrait, verifie}}, "extraits": {total, non_confirmes}}
    header: Mapped[dict] = mapped_column(JSON, default=dict)
    source_pdf: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default="lecture")
    progress: Mapped[int] = mapped_column(default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String(30), default="")
    duration_s: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    requirements: Mapped[list["Requirement"]] = relationship(
        cascade="all, delete-orphan", order_by="Requirement.page", lazy="selectin"
    )


class Requirement(Base):
    __tablename__ = "requirements"
    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    categorie: Mapped[str] = mapped_column(String(30))
    texte: Mapped[str] = mapped_column(Text)
    page: Mapped[int]
    extrait_source: Mapped[str] = mapped_column(Text)
    eliminatoire: Mapped[bool] = mapped_column(default=False)
    confiance: Mapped[float] = mapped_column(default=0.0)
    verified: Mapped[bool] = mapped_column(default=False)
    structured_params: Mapped[dict] = mapped_column(JSON, default=dict)


class Check(Base):
    __tablename__ = "checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id", ondelete="CASCADE"))
    statut: Mapped[str] = mapped_column(String(20))
    justification: Mapped[str] = mapped_column(Text)
    gravite: Mapped[str] = mapped_column(String(20))
    rule: Mapped[str] = mapped_column(String(5))
    decision: Mapped[str] = mapped_column(String(20), default="")  # confirmee|corrigee|rejetee
    requirement: Mapped[Requirement] = relationship(lazy="joined")


class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    check_id: Mapped[int] = mapped_column(ForeignKey("checks.id", ondelete="CASCADE"))
    ancienne_valeur: Mapped[str] = mapped_column(String(100))
    nouvelle_valeur: Mapped[str] = mapped_column(String(100))
    commentaire: Mapped[str] = mapped_column(Text, default="")
    horodatage: Mapped[datetime] = mapped_column(default=now)
