from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def page_context(request: Request, db: Session):
    token_user = None
    token = request.cookies.get("workspace_token")
    if token:
        try:
            from jose import jwt
            from app.config import settings
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            from app.models import User
            token_user = db.get(User, int(payload["sub"]))
        except Exception:
            token_user = None
    return {"request": request, "current_user": token_user}


@router.get("/", response_class=HTMLResponse)
async def landing(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "landing.html", page_context(request, db))


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "login.html", page_context(request, db))


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "register.html", page_context(request, db))
