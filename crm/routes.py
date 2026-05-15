from fastapi import APIRouter, Request

from templates_config import templates

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/")
async def crm_index(request: Request):
    return templates.TemplateResponse(request, "crm.html", {"active": "crm"})
