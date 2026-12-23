"""FastAPI application: JSON routes (section 9) and HTMX pages under /ui."""
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, db, demo, docx_export, ingestion, models, pdf_export, profiles, services
from .schemas import CheckPatch, DeadlineIn, ProfileIn

HERE = Path(__file__).parent
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
templates = Jinja2Templates(directory=HERE / "templates")


@asynccontextmanager
async def lifespan(_app):
    db.init_db()
    with db.SessionLocal() as session:
        profiles.seed(session)
        demo.seed_demo(session)
        for tender in session.scalars(select(models.Tender)):
            if tender.status not in ("termine", "erreur"):
                tender.status, tender.error = "erreur", "Analyse interrompue : relancer l'envoi."
        session.commit()
    yield
    if os.getenv("PURGE_ON_EXIT", "false").lower() == "true":
        purge_session()


def purge_session() -> None:
    """Remove uploaded PDFs, their analyses and real profiles. The LLM cache is kept."""
    with db.SessionLocal() as session:
        for tender in session.scalars(select(models.Tender)).all():
            Path(tender.source_pdf).unlink(missing_ok=True)
            session.delete(tender)
        for profile in session.scalars(select(models.CompanyProfile)).all():
            if not profile.profil_test:
                session.delete(profile)
        session.commit()


app = FastAPI(title="Safqatek", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=os.getenv(
    "ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(","))


@app.middleware("http")
async def same_origin(request: Request, call_next):
    """No accounts in the MVP, so at least refuse writes coming from another website."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        if urlsplit(origin).netloc != request.headers.get("host"):
            return PlainTextResponse("Origine refusée.", status_code=403)
    return await call_next(request)


def get_or_404(session: Session, model, key: int):
    item = session.get(model, key)
    if not item:
        raise HTTPException(404, "Introuvable.")
    return item


def profile_json(p) -> dict:
    columns = lambda obj, skip=(): {
        c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in skip}
    return {**columns(p),
            "documents": [columns(d, ("id", "profile_id")) for d in p.documents],
            "references": [columns(r, ("id", "profile_id")) for r in p.references]}


def check_json(c) -> dict:
    r = c.requirement
    return {"id": c.id, "statut": c.statut, "gravite": c.gravite, "regle": c.rule,
            "justification": c.justification, "decision": c.decision,
            "exigence": r.texte, "page": r.page, "extrait": r.extrait_source}


def ready_tender(session, tender_id):
    tender = get_or_404(session, models.Tender, tender_id)
    if tender.status != "termine":
        raise HTTPException(409, "Analyse non terminée.")
    return tender


def checked(session, tender_id, profile_id):
    tender = ready_tender(session, tender_id)
    profile = get_or_404(session, models.CompanyProfile, profile_id)
    # Always recompute so a profile change shows up; decided lines are kept.
    checks = services.run_checks(session, tender, profile)
    return tender, profile, checks


async def store_upload(file: UploadFile) -> str:
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Fichier de plus de {config.MAX_UPLOAD_MB} Mo.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "Seuls les fichiers PDF sont acceptés.")
    path = config.UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"
    path.write_bytes(data)
    return str(path)


async def new_tender(file, background, session) -> models.Tender:
    tender = models.Tender(source_pdf=await store_upload(file))
    session.add(tender)
    session.commit()
    background.add_task(services.analyze, db.SessionLocal, tender.id)
    return tender


# ---------- JSON API ----------

@app.post("/profiles", status_code=201)
def create_profile(data: ProfileIn, session: Session = Depends(db.get_db)):
    return profile_json(profiles.save_profile(session, data))


@app.get("/profiles/{profile_id}")
def read_profile(profile_id: int, session: Session = Depends(db.get_db)):
    return profile_json(get_or_404(session, models.CompanyProfile, profile_id))


@app.put("/profiles/{profile_id}")
def update_profile(profile_id: int, data: ProfileIn, session: Session = Depends(db.get_db)):
    profile = get_or_404(session, models.CompanyProfile, profile_id)
    return profile_json(profiles.save_profile(session, data, profile))


@app.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: int, session: Session = Depends(db.get_db)):
    session.delete(get_or_404(session, models.CompanyProfile, profile_id))
    session.commit()


@app.post("/tenders", status_code=202)
async def create_tender(file: UploadFile, background: BackgroundTasks,
                        session: Session = Depends(db.get_db)):
    tender = await new_tender(file, background, session)
    return {"tender_id": tender.id, "status": tender.status}


@app.get("/tenders/{tender_id}/status")
def tender_status(tender_id: int, session: Session = Depends(db.get_db)):
    t = get_or_404(session, models.Tender, tender_id)
    return {"status": t.status, "progress": t.progress, "error": t.error,
            "mode": t.mode, "duration_s": t.duration_s}


@app.get("/tenders/{tender_id}/requirements")
def tender_requirements(tender_id: int, session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    return [{"id": r.id, "categorie": r.categorie, "texte": r.texte, "eliminatoire": r.eliminatoire,
             "confiance": r.confiance, "verified": r.verified,
             "source": {"page": r.page, "extrait": r.extrait_source},
             "structured_params": r.structured_params} for r in tender.requirements]


@app.post("/tenders/{tender_id}/check")
def check_tender(tender_id: int, profile_id: int, session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    profile = get_or_404(session, models.CompanyProfile, profile_id)
    return [check_json(c) for c in services.run_checks(session, tender, profile)]


@app.get("/tenders/{tender_id}/matrix")
def matrix(tender_id: int, profile_id: int, session: Session = Depends(db.get_db)):
    tender, _, checks = checked(session, tender_id, profile_id)
    return {"alerte": services.alert(tender, checks), "lignes": [check_json(c) for c in checks]}


@app.get("/tenders/{tender_id}/gaps")
def gap_report(tender_id: int, profile_id: int, session: Session = Depends(db.get_db)):
    _, _, checks = checked(session, tender_id, profile_id)
    return [{**check_json(c), "action": services.ACTIONS[c.statut]} for c in services.gaps(checks)]


@app.patch("/checks/{check_id}")
def patch_check(check_id: int, data: CheckPatch, session: Session = Depends(db.get_db)):
    check = get_or_404(session, models.Check, check_id)
    if data.decision == "corrigee" and not data.statut:
        raise HTTPException(422, "Un statut est requis pour corriger.")
    return check_json(services.patch_check(session, check, data.decision, data.statut, data.commentaire))


@app.post("/tenders/{tender_id}/outline")
def memo_outline(tender_id: int, profile_id: int, session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    return services.outline(tender, get_or_404(session, models.CompanyProfile, profile_id))


@app.get("/tenders/{tender_id}/export")
def export(tender_id: int, profile_id: int, format: str = "pdf",
           session: Session = Depends(db.get_db)):
    if format not in ("pdf", "docx"):
        raise HTTPException(400, "Format attendu : pdf ou docx.")
    tender, profile, checks = checked(session, tender_id, profile_id)
    gaps, alert, outline = services.gaps(checks), services.alert(tender, checks), services.outline(tender, profile)
    corrections = session.scalars(
        select(models.Correction)
        .where(models.Correction.check_id.in_([c.id for c in checks]))
        .order_by(models.Correction.id.desc())).all()
    if format == "docx":
        content = docx_export.build(tender, profile, checks, gaps, alert, outline, corrections)
        return Response(content, media_type=DOCX_TYPE, headers={
            "Content-Disposition": f'attachment; filename="safqatek_{tender.id}.docx"'})
    try:
        from weasyprint import HTML  # imported late: needs system libraries
        html = templates.get_template("export.html").render(
            tender=tender, profile=profile, checks=checks, gaps=gaps,
            actions=services.ACTIONS, alert=alert, outline=outline, corrections=corrections)
        content = HTML(string=html).write_pdf()
    except (ImportError, OSError, ValueError) as exc:
        # Serverless runtimes (Vercel) lack Pango/Cairo: use the PyMuPDF renderer.
        logging.getLogger("safqatek").warning("WeasyPrint unavailable (%s): PDF fallback", type(exc).__name__)
        content = pdf_export.build(tender, profile, checks, gaps, services.ACTIONS,
                                   alert, outline, corrections)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="safqatek_{tender.id}.pdf"'})


@app.get("/tenders/{tender_id}/page/{num}")
def page_image(tender_id: int, num: int, session: Session = Depends(db.get_db)):
    tender = get_or_404(session, models.Tender, tender_id)
    try:
        return Response(ingestion.render_page(tender.source_pdf, num), media_type="image/png")
    except (IndexError, RuntimeError):
        raise HTTPException(404, "Page introuvable.")


@app.delete("/tenders/{tender_id}", status_code=204)
def delete_tender(tender_id: int, session: Session = Depends(db.get_db)):
    tender = get_or_404(session, models.Tender, tender_id)
    Path(tender.source_pdf).unlink(missing_ok=True)
    session.delete(tender)
    session.commit()


@app.put("/tenders/{tender_id}/deadline")
def put_deadline(tender_id: int, data: DeadlineIn, session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    services.set_deadline(session, tender, data.date_limite)
    return {"date_limite": tender.date_limite}


@app.get("/tenders/{tender_id}/header")
def tender_header(tender_id: int, session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    return {**(tender.header or {}), "criteres": tender.criteres}


# ---------- HTML pages ----------

@app.post("/ui/tenders/{tender_id}/deadline")
def ui_deadline(tender_id: int, date_limite: str = Form(), profile_id: int | None = Form(None),
                session: Session = Depends(db.get_db)):
    try:
        data = DeadlineIn(date_limite=date_limite)
    except ValidationError:
        raise HTTPException(422, "Date invalide.")
    put_deadline(tender_id, data, session)
    query = f"?profile_id={profile_id}" if profile_id else ""
    return RedirectResponse(f"/ui/tenders/{tender_id}{query}", status_code=303)

def page(request: Request, name: str, **data) -> HTMLResponse:
    return templates.TemplateResponse(request, name, data)


@app.get("/", response_class=HTMLResponse)
def home(request: Request, session: Session = Depends(db.get_db)):
    return page(request, "home.html",
                tenders=session.scalars(select(models.Tender).order_by(models.Tender.id.desc())).all(),
                profiles=session.scalars(select(models.CompanyProfile)).all())


@app.post("/ui/tenders")
async def ui_upload(file: UploadFile, background: BackgroundTasks,
                    session: Session = Depends(db.get_db)):
    tender = await new_tender(file, background, session)
    return RedirectResponse(f"/ui/tenders/{tender.id}", status_code=303)


@app.get("/ui/tenders/{tender_id}", response_class=HTMLResponse)
def ui_tender(request: Request, tender_id: int, profile_id: int | None = None,
              session: Session = Depends(db.get_db)):
    tender = get_or_404(session, models.Tender, tender_id)
    profiles_list = session.scalars(select(models.CompanyProfile)).all()
    # A bare /ui/tenders/{id} link opens the complete demo, not an empty header.
    if profile_id is None and profiles_list and tender.status == "termine":
        profile_id = profiles_list[0].id
    data = {"tender": tender, "profile": None, "checks": [], "gaps": [], "alert": None,
            "outline": [], "corrections": [], "actions": services.ACTIONS,
            "profiles": profiles_list}
    if profile_id and tender.status == "termine":
        _, profile, checks = checked(session, tender_id, profile_id)
        data.update(profile=profile, checks=checks, gaps=services.gaps(checks),
                    alert=services.alert(tender, checks),
                    outline=services.outline(tender, profile),
                    corrections=session.scalars(
                        select(models.Correction)
                        .where(models.Correction.check_id.in_([c.id for c in checks]))
                        .order_by(models.Correction.id.desc())).all())
    return page(request, "tender.html", **data)


@app.get("/ui/tenders/{tender_id}/progress", response_class=HTMLResponse)
def ui_progress(request: Request, tender_id: int, session: Session = Depends(db.get_db)):
    tender = get_or_404(session, models.Tender, tender_id)
    response = page(request, "_progress.html", tender=tender)
    if tender.status in ("termine", "erreur"):
        response.headers["HX-Refresh"] = "true"
    return response


@app.post("/ui/tenders/{tender_id}/check")
def ui_check(tender_id: int, profile_id: int = Form(), session: Session = Depends(db.get_db)):
    tender = ready_tender(session, tender_id)
    services.run_checks(session, tender, get_or_404(session, models.CompanyProfile, profile_id))
    return RedirectResponse(f"/ui/tenders/{tender_id}?profile_id={profile_id}", status_code=303)


@app.post("/ui/checks/{check_id}")
def ui_patch(check_id: int, decision: str = Form(), statut: str = Form(""),
             commentaire: str = Form(""), session: Session = Depends(db.get_db)):
    check = get_or_404(session, models.Check, check_id)
    try:
        data = CheckPatch(decision=decision, statut=statut or None, commentaire=commentaire)
    except ValidationError:
        raise HTTPException(422, "Valeur invalide.")
    services.patch_check(session, check, data.decision, data.statut, data.commentaire)
    # HTMX reloads the page so that the gap report and the journal stay in step.
    return Response(status_code=204, headers={"HX-Refresh": "true"})


@app.post("/ui/tenders/{tender_id}/delete")
def ui_delete(tender_id: int, session: Session = Depends(db.get_db)):
    delete_tender(tender_id, session)
    return RedirectResponse("/", status_code=303)


@app.post("/ui/profiles/{profile_id}/delete")
def ui_delete_profile(profile_id: int, session: Session = Depends(db.get_db)):
    delete_profile(profile_id, session)
    return RedirectResponse("/", status_code=303)


def rows(text: str, names: list[str]) -> list[dict]:
    """One item per line, fields separated by ';'. Empty fields are omitted."""
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        values = [v.strip() for v in line.split(";")]
        if len(values) > len(names):
            raise ValueError(f"Trop de champs : {line}")
        result.append({k: v for k, v in zip(names, values) if v})
    return result


DOC_FIELDS = ["type", "date_emission", "date_expiration", "montant", "forme", "tender_reference", "fichier"]
REF_FIELDS = ["objet", "montant", "annee", "client"]
QUAL_FIELDS = ["secteur", "classe"]


def as_lines(items: list[dict], names: list[str]) -> str:
    return "\n".join(
        ";".join("" if i.get(n) is None else str(i[n]) for n in names).rstrip(";") for i in items)


def profile_form(request, profile=None, values=None, error=""):
    if values is None:
        data = profile_json(profile) if profile else {}
        values = {k: data.get(k, "") for k in ("raison_sociale", "ice", "forme_juridique", "effectif")}
        for key, names in (("documents", DOC_FIELDS), ("references", REF_FIELDS),
                           ("qualifications", QUAL_FIELDS)):
            values[key] = as_lines(data.get(key, []), names)
    return page(request, "profile.html", profile=profile, values=values, error=error)


@app.get("/ui/profiles/new", response_class=HTMLResponse)
def ui_new_profile(request: Request):
    return profile_form(request)


@app.get("/ui/profiles/{profile_id}", response_class=HTMLResponse)
def ui_edit_profile(request: Request, profile_id: int, session: Session = Depends(db.get_db)):
    return profile_form(request, get_or_404(session, models.CompanyProfile, profile_id))


@app.post("/ui/profiles", response_class=HTMLResponse)
def ui_save_profile(request: Request, raison_sociale: str = Form(""), ice: str = Form(""),
                    forme_juridique: str = Form(""), effectif: int = Form(0),
                    documents: str = Form(""), references: str = Form(""),
                    qualifications: str = Form(""), profile_id: int | None = Form(None),
                    session: Session = Depends(db.get_db)):
    profile = get_or_404(session, models.CompanyProfile, profile_id) if profile_id else None
    values = dict(raison_sociale=raison_sociale, ice=ice, forme_juridique=forme_juridique,
                  effectif=effectif, documents=documents, references=references,
                  qualifications=qualifications)
    try:
        data = ProfileIn(**{**values, "documents": rows(documents, DOC_FIELDS),
                            "references": rows(references, REF_FIELDS),
                            "qualifications": rows(qualifications, QUAL_FIELDS)})
    except ValueError as exc:  # includes pydantic's ValidationError
        return profile_form(request, profile, values, error=str(exc))
    profiles.save_profile(session, data, profile)
    return RedirectResponse("/", status_code=303)
