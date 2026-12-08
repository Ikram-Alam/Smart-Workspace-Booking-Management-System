from collections import defaultdict
from datetime import datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Booking, MembershipPlan, Payment, User, WorkspaceNode


def dashboard_stats(db: Session, now: datetime | None = None) -> dict:
    current = now or datetime.utcnow()
    today = current.date()
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)
    month_start = datetime(today.year, today.month, 1)
    next_month_start = (
        datetime(today.year + 1, 1, 1)
        if today.month == 12
        else datetime(today.year, today.month + 1, 1)
    )

    users_count = db.query(User).count()
    today_bookings = db.query(Booking).filter(
        Booking.created_at >= today_start,
        Booking.created_at < tomorrow_start,
    ).count()
    active_members = (
        db.query(User)
        .join(MembershipPlan, User.plan_id == MembershipPlan.id)
        .filter(User.role == "member", MembershipPlan.monthly_price > 0)
        .count()
    )
    monthly_revenue = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(
            Payment.status == "SUCCESS",
            Payment.created_at >= month_start,
            Payment.created_at < next_month_start,
        )
        .scalar()
    )

    first_day = today - timedelta(days=13)
    daily_counts = {first_day + timedelta(days=offset): 0 for offset in range(14)}
    daily_bookings = db.query(Booking.created_at).filter(
        Booking.created_at >= datetime.combine(first_day, time.min),
        Booking.created_at < tomorrow_start,
    ).all()
    for (created_at,) in daily_bookings:
        day = created_at.date()
        if day in daily_counts:
            daily_counts[day] += 1

    type_rows = (
        db.query(WorkspaceNode.node_type, func.count(Booking.id))
        .join(Booking, Booking.workspace_id == WorkspaceNode.id)
        .group_by(WorkspaceNode.node_type)
        .order_by(WorkspaceNode.node_type)
        .all()
    )

    current_week = today - timedelta(days=today.weekday())
    week_starts = [current_week - timedelta(weeks=offset) for offset in (3, 2, 1, 0)]
    week_labels = [week.strftime("%b %d") for week in week_starts]
    revenue = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    revenue_rows = (
        db.query(Payment.amount, Payment.created_at, MembershipPlan.name)
        .join(Booking, Booking.id == Payment.booking_id)
        .join(User, User.id == Booking.user_id)
        .outerjoin(MembershipPlan, MembershipPlan.id == User.plan_id)
        .filter(
            Payment.status == "SUCCESS",
            Payment.created_at >= datetime.combine(week_starts[0], time.min),
            Payment.created_at < tomorrow_start,
        )
        .all()
    )
    week_indexes = {week: index for index, week in enumerate(week_starts)}
    for amount, created_at, plan_name in revenue_rows:
        week = created_at.date() - timedelta(days=created_at.weekday())
        index = week_indexes.get(week)
        if index is not None:
            revenue[plan_name or "Basic"][index] += amount

    latest_rows = (
        db.query(Booking, User.name, WorkspaceNode.name)
        .join(User, User.id == Booking.user_id)
        .join(WorkspaceNode, WorkspaceNode.id == Booking.workspace_id)
        .order_by(Booking.created_at.desc())
        .limit(8)
        .all()
    )

    return {
        "stats": {
            "users": users_count,
            "today_bookings": today_bookings,
            "active_members": active_members,
            "monthly_revenue": float(monthly_revenue or 0),
        },
        "bookings_last_14_days": {
            "labels": [day.strftime("%b %d") for day in daily_counts],
            "values": list(daily_counts.values()),
        },
        "bookings_by_type": {
            "labels": [node_type.replace("_", " ").title() for node_type, _ in type_rows],
            "values": [count for _, count in type_rows],
        },
        "revenue_by_plan": {
            "labels": week_labels,
            "datasets": [
                {"label": plan, "data": amounts}
                for plan, amounts in sorted(revenue.items())
            ],
        },
        "latest_bookings": [
            {
                "code": booking.code,
                "user": user_name,
                "workspace": workspace_name,
                "status": booking.status,
                "total": booking.total,
                "created_at": booking.created_at.isoformat(),
            }
            for booking, user_name, workspace_name in latest_rows
        ],
    }
