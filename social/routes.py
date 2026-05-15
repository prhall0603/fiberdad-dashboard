from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(prefix="/social", tags=["social"])
templates = Jinja2Templates(directory="templates")


@router.get("/")
async def social_index(request: Request):
    return templates.TemplateResponse("social.html", {"request": request, "active": "social"})
