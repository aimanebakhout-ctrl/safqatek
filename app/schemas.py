"""Strict contract for LLM output (section 8 of the spec) and API input."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Param(Strict):
    brut: str
    valeur: float | None = None


class Qualification(Strict):
    secteur: str = ""
    classe: str


class StructuredParams(Strict):
    min_amount_mad: Param | None = None
    min_count: Param | None = None
    max_age_years: Param | None = None
    caution_amount_mad: Param | None = None
    caution_form: str | None = None
    required_doc_type: str | None = None
    required_qualification: Qualification | None = None


class Source(Strict):
    page: int = Field(ge=1)
    extrait: str = Field(min_length=3)


class ExtractedRequirement(Strict):
    categorie: Literal["administratif", "technique", "financier", "qualification", "delai"]
    texte: str
    eliminatoire: bool = False
    source: Source
    confiance: float = Field(ge=0, le=1)
    structured_params: StructuredParams = StructuredParams()


class Caution(Strict):
    montant: float | None = None
    forme: str | None = None


class HeaderSources(Strict):
    reference: Source | None = None
    maitre_ouvrage: Source | None = None
    objet: Source | None = None
    date_limite: Source | None = None


class TenderInfo(Strict):
    reference: str | None = None
    maitre_ouvrage: str | None = None
    objet: str | None = None
    date_limite: str | None = None
    caution_provisoire: Caution | None = None
    sources: HeaderSources = HeaderSources()


class Criterion(Strict):
    libelle: str
    ponderation: float | None = None
    source: Source | None = None


class Extraction(Strict):
    tender: TenderInfo = TenderInfo()
    requirements: list[ExtractedRequirement] = []
    criteres_attribution: list[Criterion] = []


class DocumentIn(Strict):
    type: str
    date_emission: date | None = None
    date_expiration: date | None = None
    montant: float | None = None
    forme: str | None = None
    tender_reference: str | None = None
    fichier: str | None = None


class ReferenceIn(Strict):
    objet: str
    montant: float
    annee: int = Field(ge=1950, le=2100)
    client: str = ""


class ProfileIn(Strict):
    raison_sociale: str = Field(min_length=1)
    ice: str = ""
    forme_juridique: str = ""
    effectif: int = Field(default=0, ge=0)
    qualifications: list[Qualification] = []
    documents: list[DocumentIn] = []
    references: list[ReferenceIn] = []


class DeadlineIn(Strict):
    date_limite: datetime


class CheckPatch(Strict):
    decision: Literal["confirmee", "corrigee", "rejetee"]
    statut: Literal["Conforme", "Non conforme", "Manquant", "Expiré", "À vérifier"] | None = None
    commentaire: str = ""
