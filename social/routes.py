from fastapi import APIRouter, Request

from templates_config import templates

router = APIRouter(prefix="/social", tags=["social"])


@router.get("/")
async def social_index(request: Request):
    return templates.TemplateResponse(request, "social.html", {"active": "social"})
