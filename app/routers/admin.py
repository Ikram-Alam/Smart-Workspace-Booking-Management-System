from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models import Booking, MembershipPlan, Payment, User, WorkspaceNode
from app.patterns.strategy import STRATEGIES
from app.routers.pages import page_context
from app.services.analytics_service import dashboard_stats
from app.services.booking_service import approve_hall_booking, cancel_booking


router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def plans_error(message: str) -> RedirectResponse:
    return RedirectResponse(f"/admin/plans?error={quote(message)}", status_code=303)


def validate_plan(
    db: Session,
    name: str,
    monthly_price: float,
    discount_percent: float,
    strategy_key: str,
    exclude_id: int | None = None,
) -> str | None:
    name = name.strip()
    if not name:
        return "Plan name is required."
    if monthly_price < 0:
        return "Monthly price cannot be negative."
    if not 0 <= discount_percent <= 100:
        return "Discount must be between 0 and 100 percent."
    if strategy_key not in STRATEGIES:
        return "Choose a supported pricing strategy."
    duplicate_query = db.query(MembershipPlan).filter(
        func.lower(MembershipPlan.name) == name.lower()
    )
    if exclude_id is not None:
        duplicate_query = duplicate_query.filter(MembershipPlan.id != exclude_id)
    duplicate = duplicate_query.first()
    if duplicate:
        return "A plan with that name already exists."
    return None


@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    context = page_context(request, db)
    context["current_user"] = user
    return templates.TemplateResponse(request, "admin/dashboard.html", context)


@router.get("/api/admin/stats")
def admin_stats(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return dashboard_stats(db)


@router.get("/admin/bookings", response_class=HTMLResponse)
async def admin_bookings(
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Booking, User.name, WorkspaceNode.name)
        .join(User, User.id == Booking.user_id)
        .join(WorkspaceNode, WorkspaceNode.id == Booking.workspace_id)
        .order_by(Booking.created_at.desc())
        .all()
    )
    booking_ids = [booking.id for booking, _, _ in rows]
    payments = (
        db.query(Payment).filter(Payment.booking_id.in_(booking_ids)).all()
        if booking_ids
        else []
    )
    payment_by_booking = {payment.booking_id: payment for payment in payments}
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "rows": rows,
        "payment_by_booking": payment_by_booking,
        "message": request.query_params.get("message"),
        "error": request.query_params.get("error"),
    })
    return templates.TemplateResponse(request, "admin/bookings.html", context)


@router.post("/admin/bookings/{booking_id}/approve")
async def approve_booking(
    booking_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        approve_hall_booking(db, booking_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        return RedirectResponse(
            f"/admin/bookings?error={quote(str(error))}",
            status_code=303,
        )
    return RedirectResponse(
        "/admin/bookings?message=Hall+booking+approved+and+payment+simulated",
        status_code=303,
    )


@router.post("/admin/bookings/{booking_id}/cancel")
async def admin_cancel_booking(
    booking_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        cancel_booking(db, user, booking_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        return RedirectResponse(
            f"/admin/bookings?error={quote(str(error))}",
            status_code=303,
        )
    return RedirectResponse(
        "/admin/bookings?message=Booking+cancelled",
        status_code=303,
    )


@router.get("/admin/plans", response_class=HTMLResponse)
async def admin_plans(
    request: Request,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    plans = db.query(MembershipPlan).order_by(MembershipPlan.monthly_price).all()
    user_counts = dict(
        db.query(User.plan_id, func.count(User.id))
        .filter(User.plan_id.is_not(None))
        .group_by(User.plan_id)
        .all()
    )
    context = page_context(request, db)
    context.update({
        "current_user": user,
        "plans": plans,
        "user_counts": user_counts,
        "strategy_keys": sorted(STRATEGIES),
        "message": request.query_params.get("saved"),
        "error": request.query_params.get("error"),
    })
    return templates.TemplateResponse(request, "admin/plans.html", context)


@router.post("/admin/plans")
async def create_plan(
    name: str = Form(...),
    monthly_price: float = Form(...),
    discount_percent: float = Form(...),
    strategy_key: str = Form(...),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    error = validate_plan(db, name, monthly_price, discount_percent, strategy_key)
    if error:
        return plans_error(error)
    plan = MembershipPlan(
        name=name.strip(),
        monthly_price=monthly_price,
        discount_percent=discount_percent,
        strategy_key=strategy_key,
    )
    db.add(plan)
    db.commit()
    return RedirectResponse("/admin/plans?saved=created", status_code=303)


@router.post("/admin/plans/{plan_id}")
async def update_plan(
    plan_id: int,
    name: str = Form(...),
    monthly_price: float = Form(...),
    discount_percent: float = Form(...),
    strategy_key: str = Form(...),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(MembershipPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Membership plan not found")
    error = validate_plan(
        db,
        name,
        monthly_price,
        discount_percent,
        strategy_key,
        exclude_id=plan_id,
    )
    if error:
        return plans_error(error)
    plan.name = name.strip()
    plan.monthly_price = monthly_price
    plan.discount_percent = discount_percent
    plan.strategy_key = strategy_key
    db.commit()
    return RedirectResponse("/admin/plans?saved=updated", status_code=303)


@router.post("/admin/plans/{plan_id}/delete")
async def delete_plan(
    plan_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(MembershipPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Membership plan not found")
    assigned_count = db.query(User).filter_by(plan_id=plan_id).count()
    if assigned_count:
        return plans_error("This plan is assigned to users and cannot be deleted.")
    db.delete(plan)
    db.commit()
    return RedirectResponse("/admin/plans?saved=deleted", status_code=303)
