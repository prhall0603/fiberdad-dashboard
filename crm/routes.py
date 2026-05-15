from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/crm", tags=["crm"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def crm_index(request: Request):
    return templates.TemplateResponse("crm.html", {"request": request, "active": "crm"})
