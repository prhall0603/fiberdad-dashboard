from fastapi import APIRouter, Request

from templates_config import templates

router = APIRouter(prefix="/content", tags=["content"])


@router.get("/")
async def content_index(request: Request):
    return templates.TemplateResponse(request, "content.html", {"active": "content"})
