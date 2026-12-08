from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.auth import COOKIE_NAME, create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import MembershipPlan, User

router = APIRouter()


@router.post("/register")
async def register(request: Request, name: str = Form(...), email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == email.lower().strip()).first()
    if existing:
        return RedirectResponse(url="/register?error=Email+already+registered", status_code=303)
    basic = db.query(MembershipPlan).filter_by(strategy_key="basic").first()
    user = User(name=name.strip(), email=email.lower().strip(), password_hash=hash_password(password), role="member", plan_id=basic.id if basic else None)
    db.add(user)
    db.commit()
    db.refresh(user)
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(COOKIE_NAME, create_access_token(user.id), httponly=True, samesite="lax")
    return response


@router.post("/login")
async def login(email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user or not verify_password(password, user.password_hash):
        return RedirectResponse(url="/login?error=Invalid+email+or+password", status_code=303)
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(COOKIE_NAME, create_access_token(user.id), httponly=True, samesite="lax")
    return response


@router.post("/logout")
async def logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(COOKIE_NAME)
    return response
