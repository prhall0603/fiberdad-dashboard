from datetime import date
from typing import Optional

from fastapi import APIRouter, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session

from database import get_session
from templates_config import templates
from crm import service

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/", response_class=HTMLResponse)
async def crm_index(
    request: Request,
    stage: Optional[str] = None,
    q: Optional[str] = None,
    session: Session = Depends(get_session),
):
    contacts = service.get_contacts(session, stage=stage, q=q)
    counts = service.get_stage_counts(session)
    today = date.today()
    ctx = {
        "active": "crm",
        "contacts": contacts,
        "counts": counts,
        "stage": stage or "all",
        "q": q,
        "today": today,
    }
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(request, "partials/contact_list.html", ctx)
    return templates.TemplateResponse(request, "crm.html", ctx)


@router.get("/contact/new", response_class=HTMLResponse)
async def crm_contact_new_form(request: Request):
    return templates.TemplateResponse(request, "partials/add_contact_form.html", {})


@router.post("/contacts", response_class=HTMLResponse)
async def crm_create_contact(
    request: Request,
    session: Session = Depends(get_session),
):
    form = await request.form()
    name = form.get("name", "")
    phone = form.get("phone", "") or None
    email = form.get("email", "") or None
    address = form.get("address", "") or None
    service_interest = form.get("service_interest", "") or None
    source = form.get("source", "") or None
    next_followup_str = form.get("next_followup", "") or None
    next_followup = date.fromisoformat(next_followup_str) if next_followup_str else None

    service.create_contact(
        session,
        name=name,
        phone=phone,
        email=email,
        address=address,
        service_interest=service_interest,
        source=source,
        next_followup=next_followup,
    )

    contacts = service.get_contacts(session)
    today = date.today()
    return templates.TemplateResponse(
        request,
        "partials/contact_list.html",
        {"contacts": contacts, "stage": "all", "q": None, "today": today},
    )


@router.get("/contact/{contact_id}")
async def crm_contact_detail(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    contact = service.get_contact(session, contact_id)
    if contact is None:
        return RedirectResponse("/crm/")
    jobs = service.get_jobs(session, contact_id)
    notes = service.get_notes(session, contact_id)
    return templates.TemplateResponse(
        request,
        "crm_detail.html",
        {"active": "crm", "contact": contact, "jobs": jobs, "notes": notes},
    )


@router.get("/contact/{contact_id}/edit", response_class=HTMLResponse)
async def crm_contact_edit_form(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    contact = service.get_contact(session, contact_id)
    return templates.TemplateResponse(
        request, "partials/contact_info.html", {"contact": contact}
    )


@router.patch("/contact/{contact_id}", response_class=HTMLResponse)
async def crm_update_contact(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    next_followup_str = form.get("next_followup", "") or None
    next_followup = date.fromisoformat(next_followup_str) if next_followup_str else None
    contact = service.update_contact(
        session,
        contact_id,
        name=form.get("name") or None,
        phone=form.get("phone") or None,
        email=form.get("email") or None,
        address=form.get("address") or None,
        next_followup=next_followup,
    )
    return templates.TemplateResponse(
        request, "partials/contact_info.html", {"contact": contact}
    )


@router.patch("/contact/{contact_id}/stage", response_class=HTMLResponse)
async def crm_update_stage(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    stage = form.get("stage", "")
    if not stage:
        from fastapi.responses import Response
        return Response(status_code=204)
    contact = service.update_stage(session, contact_id, stage)
    return templates.TemplateResponse(
        request, "partials/stage_badge.html", {"contact": contact}
    )


@router.delete("/contact/{contact_id}")
async def crm_delete_contact(
    contact_id: int,
    session: Session = Depends(get_session),
):
    service.delete_contact(session, contact_id)
    return RedirectResponse("/crm/", status_code=303)


@router.get("/contact/{contact_id}/jobs/new", response_class=HTMLResponse)
async def crm_add_job_form(request: Request, contact_id: int):
    return templates.TemplateResponse(
        request, "partials/add_job_form.html", {"contact_id": contact_id}
    )


@router.post("/contact/{contact_id}/jobs", response_class=HTMLResponse)
async def crm_create_job(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    svc = form.get("service", "")
    quote_str = form.get("quote_amount", "") or None
    try:
        quote_amount = float(quote_str) if quote_str else None
    except ValueError:
        quote_amount = None
    scheduled_str = form.get("scheduled_date", "") or None
    scheduled_date = date.fromisoformat(scheduled_str) if scheduled_str else None

    service.create_job(session, contact_id, svc, quote_amount, scheduled_date)
    jobs = service.get_jobs(session, contact_id)
    return templates.TemplateResponse(
        request, "partials/jobs_list.html", {"jobs": jobs, "contact_id": contact_id}
    )


@router.patch("/contact/{contact_id}/jobs/{job_id}", response_class=HTMLResponse)
async def crm_update_job(
    request: Request,
    contact_id: int,
    job_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    status = form.get("status", "quoted")
    job = service.update_job_status(session, job_id, status)
    return templates.TemplateResponse(
        request, "partials/job_item.html", {"job": job}
    )


@router.post("/contact/{contact_id}/notes", response_class=HTMLResponse)
async def crm_add_note(
    request: Request,
    contact_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    body = form.get("body", "").strip()
    if not body:
        from fastapi.responses import Response
        return Response(status_code=204)
    note = service.create_note(session, contact_id, body)
    return templates.TemplateResponse(
        request, "partials/note_item.html", {"note": note}
    )
