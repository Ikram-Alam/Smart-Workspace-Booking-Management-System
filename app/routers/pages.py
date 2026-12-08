from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.database import get_db
from app.models import Addon, Booking, MembershipPlan, Notification, Payment, User, WorkspaceNode
from app.patterns.composite import build_tree, path_of
from app.services.booking_service import (
    BookingConflictError,
    cancel_booking,
    create_booking,
    preview,
)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def page_context(request: Request, db: Session):
    token_user = None
    latest_notifications = []
    unread_notification_count = 0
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
    if token_user:
        latest_notifications = (
            db.query(Notification)
            .filter_by(user_id=token_user.id)
            .order_by(Notification.created_at.desc())
            .limit(5)
            .all()
        )
        unread_notification_count = (
            db.query(Notification)
            .filter_by(user_id=token_user.id, is_read=False)
            .count()
        )
    return {
        "request": request,
        "current_user": token_user,
        "latest_notifications": latest_notifications,
        "unread_notification_count": unread_notification_count,
    }


def parse_booking_range(date: str, start_time: str, end_time: str) -> tuple[datetime, datetime]:
    try:
        return (
            datetime.fromisoformat(f"{date}T{start_time}"),
            datetime.fromisoformat(f"{date}T{end_time}"),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Choose a valid date and time.") from error


def authorized_booking(db: Session, user: User, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None or (booking.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking


def payment_for_booking(db: Session, booking_id: int) -> Payment | None:
    return (
        db.query(Payment)
        .filter_by(booking_id=booking_id)
        .order_by(Payment.created_at.desc())
        .first()
    )


@router.get("/", response_class=HTMLResponse)
async def landing(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "landing.html", page_context(request, db))


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "login.html", page_context(request, db))


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "register.html", page_context(request, db))


@router.get("/explore", response_class=HTMLResponse)
async def explore(request: Request, db: Session = Depends(get_db)):
    context = page_context(request, db)
    if not context["current_user"]:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login?error=Please+login+to+explore", status_code=303)
    return templates.TemplateResponse(request, "explore.html", context)


@router.get("/workspaces/{workspace_id}", response_class=HTMLResponse)
async def workspace_detail(workspace_id: int, request: Request, db: Session = Depends(get_db)):
    context = page_context(request, db)
    if not context["current_user"]:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login?error=Please+login+to+view+this+workspace", status_code=303)

    workspace = db.get(WorkspaceNode, workspace_id)
    if not workspace or not workspace.is_active:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Workspace not found")

    all_nodes = db.query(WorkspaceNode).all()
    by_id = {node.id: node for node in all_nodes}
    tree = build_tree(all_nodes)
    context.update({
        "workspace": workspace,
        "path": path_of(workspace, by_id),
        "tree": tree,
        "addons": db.query(Addon).order_by(Addon.price).all(),
    })
    return templates.TemplateResponse(request, "workspace_detail.html", context)


@router.post("/checkout", response_class=HTMLResponse)
async def checkout_preview(
    request: Request,
    workspace_id: int = Form(...),
    date: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    addon_keys: list[str] = Form([]),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start, end = parse_booking_range(date, start_time, end_time)
    try:
        quote = preview(db, user, workspace_id, start, end, addon_keys)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    workspace = db.get(WorkspaceNode, workspace_id)
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "workspace": workspace,
        "pricing": quote,
        "date": date,
        "start_time": start_time,
        "end_time": end_time,
        "addon_keys": addon_keys,
        "checkout_error": None,
    })
    return templates.TemplateResponse(request, "checkout.html", context)


@router.post("/checkout/pay")
async def checkout_pay(
    request: Request,
    workspace_id: int = Form(...),
    date: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    addon_keys: list[str] = Form([]),
    provider: str = Form("a"),
    simulate: str = Form("success"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start, end = parse_booking_range(date, start_time, end_time)
    try:
        booking, _ = create_booking(
            db,
            user,
            workspace_id,
            start,
            end,
            addon_keys,
            provider,
            simulate,
        )
    except BookingConflictError as error:
        quote = preview(db, user, workspace_id, start, end, addon_keys)
        context = page_context(request, db)
        context.update({
            "current_user": user,
            "workspace": db.get(WorkspaceNode, workspace_id),
            "pricing": quote,
            "date": date,
            "start_time": start_time,
            "end_time": end_time,
            "addon_keys": addon_keys,
            "checkout_error": str(error),
        })
        return templates.TemplateResponse(
            request,
            "checkout.html",
            context,
            status_code=409,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return RedirectResponse(url=f"/checkout/{booking.id}", status_code=303)


@router.get("/checkout/{booking_id}", response_class=HTMLResponse)
async def checkout_result(
    booking_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    booking = authorized_booking(db, user, booking_id)
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "booking": booking,
        "workspace": db.get(WorkspaceNode, booking.workspace_id),
        "payment": payment_for_booking(db, booking.id),
    })
    return templates.TemplateResponse(request, "checkout.html", context)


@router.get("/my-bookings", response_class=HTMLResponse)
async def my_bookings(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bookings = (
        db.query(Booking)
        .filter_by(user_id=user.id)
        .order_by(Booking.created_at.desc())
        .all()
    )
    payments = (
        db.query(Payment)
        .filter(Payment.booking_id.in_([booking.id for booking in bookings]))
        .all()
        if bookings
        else []
    )
    payment_by_booking = {payment.booking_id: payment for payment in payments}
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "bookings": bookings,
        "payment_by_booking": payment_by_booking,
        "cancelled": request.query_params.get("cancelled") == "1",
    })
    return templates.TemplateResponse(request, "my_bookings.html", context)


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking_page(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        cancel_booking(db, user, booking_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return RedirectResponse(url="/my-bookings?cancelled=1", status_code=303)


@router.get("/invoice/{booking_id}", response_class=HTMLResponse)
async def invoice(
    booking_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    booking = authorized_booking(db, user, booking_id)
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "booking": booking,
        "billing_user": db.get(User, booking.user_id),
        "workspace": db.get(WorkspaceNode, booking.workspace_id),
        "payment": payment_for_booking(db, booking.id),
    })
    return templates.TemplateResponse(request, "invoice.html", context)


@router.get("/notifications", response_class=HTMLResponse)
async def notifications(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    context = page_context(request, db)
    context.update({"current_user": user, "notifications": items})
    return templates.TemplateResponse(request, "notifications.html", context)


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.is_read = True
    db.commit()
    return RedirectResponse(url="/notifications", status_code=303)


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter_by(user_id=user.id, is_read=False).update(
        {Notification.is_read: True},
        synchronize_session=False,
    )
    db.commit()
    return RedirectResponse(url="/notifications", status_code=303)


@router.get("/membership", response_class=HTMLResponse)
async def membership(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "plans": db.query(MembershipPlan).order_by(MembershipPlan.monthly_price).all(),
        "plan_updated": request.query_params.get("updated") == "1",
    })
    return templates.TemplateResponse(request, "membership.html", context)


@router.post("/membership")
async def update_membership(
    plan_id: int = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.get(MembershipPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Membership plan not found")
    user.plan_id = plan.id
    db.commit()
    return RedirectResponse(url="/membership?updated=1", status_code=303)


@router.get("/admin/workspaces", response_class=HTMLResponse)
async def admin_workspaces(request: Request, user=Depends(require_admin), db: Session = Depends(get_db)):
    nodes = db.query(WorkspaceNode).all()
    tree = build_tree(nodes)
    context = page_context(request, db)
    context.update({
        "tree": tree,
        "tree_lines": tree.describe() if tree else [],
    })
    return templates.TemplateResponse(request, "admin/workspaces.html", context)
