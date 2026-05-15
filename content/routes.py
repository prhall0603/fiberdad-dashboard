from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/content", tags=["content"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def content_index(request: Request):
    return templates.TemplateResponse("content.html", {"request": request, "active": "content"})
