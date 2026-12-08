from datetime import datetime
from secrets import token_hex

from sqlalchemy.orm import Session

from app.models import Addon, Booking, Payment, User, WorkspaceNode
from app.patterns.adapter import get_gateway
from app.patterns.composite import WorkspaceComponent, WorkspaceLeaf, build_tree, path_of
from app.patterns.decorator import BaseCost, decorate
from app.patterns.factory import BookingFactory
from app.patterns.observer import default_bus
from app.patterns.strategy import PricingContext, strategy_for


class BookingConflictError(Exception):
    pass


def preview(
    db: Session,
    user: User,
    workspace_id: int,
    start: datetime,
    end: datetime,
    addon_keys: list[str],
) -> dict:
    if len(addon_keys) != len(set(addon_keys)):
        raise ValueError("Each add-on can only be selected once")

    workspace = db.get(WorkspaceNode, workspace_id)
    if workspace is None or not workspace.is_active:
        raise LookupError("Workspace not found")

    nodes = db.query(WorkspaceNode).all()
    tree = build_tree(nodes)
    if tree is None:
        raise ValueError("Workspace tree is unavailable")

    components: dict[int, WorkspaceComponent] = {}

    def index_components(component: WorkspaceComponent) -> None:
        components[component.node.id] = component
        if hasattr(component, "children"):
            for child in component.children:
                index_components(child)

    index_components(tree)
    if not isinstance(components.get(workspace_id), WorkspaceLeaf):
        raise ValueError("Only individual workspaces can be priced")

    booking = BookingFactory.create(workspace.node_type, user.id, workspace, start, end)
    selected_addons = (
        db.query(Addon).filter(Addon.key.in_(addon_keys)).all()
        if addon_keys
        else []
    )
    if len(selected_addons) != len(addon_keys):
        raise ValueError("One or more selected add-ons are unavailable")

    addon_prices = {addon.key: addon.price for addon in selected_addons}
    priced = decorate(
        BaseCost(workspace.name, booking.base_cost()),
        addon_keys,
        addon_prices,
    )
    subtotal = round(priced.cost(), 2)
    discount, total = PricingContext(strategy_for(user.plan)).apply(subtotal)
    plan = user.plan

    return {
        "path": path_of(workspace, {node.id: node for node in nodes}),
        "items": [
            {"label": label, "amount": amount}
            for label, amount in priced.items()
        ],
        "subtotal": subtotal,
        "discount": discount,
        "total": total,
        "plan": plan.name if plan else "Basic",
        "discount_percent": plan.discount_percent if plan else 0,
        "status": booking.initial_status,
    }


def create_booking(
    db: Session,
    user: User,
    workspace_id: int,
    start: datetime,
    end: datetime,
    addon_keys: list[str],
    provider: str,
    simulate: str = "success",
) -> tuple[Booking, Payment | None]:
    try:
        workspace = (
            db.query(WorkspaceNode)
            .filter(WorkspaceNode.id == workspace_id, WorkspaceNode.is_active.is_(True))
            .with_for_update()
            .first()
        )
        if workspace is None:
            raise LookupError("Workspace not found")

        quote = preview(db, user, workspace_id, start, end, addon_keys)
        conflict = db.query(Booking).filter(
            Booking.workspace_id == workspace_id,
            Booking.status != "CANCELLED",
            Booking.start_time < end,
            Booking.end_time > start,
        ).first()
        if conflict:
            raise BookingConflictError("This workspace is no longer available for that time.")

        addons = (
            db.query(Addon).filter(Addon.key.in_(addon_keys)).all()
            if addon_keys
            else []
        )
        booking = Booking(
            code=f"WS-{token_hex(4).upper()}",
            user_id=user.id,
            workspace_id=workspace_id,
            booking_type=workspace.node_type,
            start_time=start,
            end_time=end,
            status=quote["status"],
            subtotal=quote["subtotal"],
            discount=quote["discount"],
            total=quote["total"],
            addons=addons,
        )
        db.add(booking)
        db.flush()

        event_bus = default_bus()
        event_data = {
            "user_id": user.id,
            "code": booking.code,
            "amount": booking.total,
        }
        payment = None
        if booking.status == "PENDING_APPROVAL":
            event_bus.publish("booking.pending", event_data, db)
        else:
            result = get_gateway(provider).process_payment(booking.total, simulate)
            payment = Payment(
                booking_id=booking.id,
                provider=result.provider,
                amount=booking.total,
                status=result.status,
                reference=result.reference,
            )
            db.add(payment)
            if result.status == "SUCCESS":
                booking.status = "CONFIRMED"
                event_bus.publish("payment.success", event_data, db)
                event_bus.publish("booking.confirmed", event_data, db)
            elif result.status == "FAILED":
                booking.status = "CANCELLED"
                event_bus.publish("payment.failed", event_data, db)
            else:
                booking.status = "PENDING_PAYMENT"
                event_bus.publish("payment.pending", event_data, db)

        db.commit()
        db.refresh(booking)
        return booking, payment
    except Exception:
        db.rollback()
        raise


def cancel_booking(db: Session, user: User, booking_id: int) -> tuple[Booking, float]:
    try:
        booking = (
            db.query(Booking)
            .filter(Booking.id == booking_id)
            .with_for_update()
            .first()
        )
        if booking is None:
            raise LookupError("Booking not found")
        if booking.user_id != user.id and user.role != "admin":
            raise LookupError("Booking not found")
        if booking.status == "CANCELLED":
            raise ValueError("This booking is already cancelled")

        payment = (
            db.query(Payment)
            .filter_by(booking_id=booking.id)
            .order_by(Payment.created_at.desc())
            .first()
        )
        refund_amount = 0.0
        if payment and payment.status == "SUCCESS":
            refund_amount = payment.amount
            payment.status = "REFUNDED"
        booking.status = "CANCELLED"

        default_bus().publish(
            "booking.cancelled",
            {
                "user_id": booking.user_id,
                "code": booking.code,
                "amount": booking.total,
                "refund_amount": refund_amount,
            },
            db,
        )
        db.commit()
        db.refresh(booking)
        return booking, refund_amount
    except Exception:
        db.rollback()
        raise


def approve_hall_booking(db: Session, booking_id: int) -> Booking:
    try:
        booking = (
            db.query(Booking)
            .filter(Booking.id == booking_id)
            .with_for_update()
            .first()
        )
        if booking is None:
            raise LookupError("Booking not found")
        if booking.booking_type != "conference_hall" or booking.status != "PENDING_APPROVAL":
            raise ValueError("Only pending conference hall bookings can be approved")

        result = get_gateway("a").process_payment(booking.total, "success")
        payment = Payment(
            booking_id=booking.id,
            provider=result.provider,
            amount=booking.total,
            status=result.status,
            reference=result.reference,
        )
        db.add(payment)
        event_data = {
            "user_id": booking.user_id,
            "code": booking.code,
            "amount": booking.total,
        }
        event_bus = default_bus()
        if result.status == "SUCCESS":
            booking.status = "CONFIRMED"
            event_bus.publish("payment.success", event_data, db)
            event_bus.publish("booking.confirmed", event_data, db)
        elif result.status == "FAILED":
            booking.status = "CANCELLED"
            event_bus.publish("payment.failed", event_data, db)
        else:
            booking.status = "PENDING_PAYMENT"
            event_bus.publish("payment.pending", event_data, db)

        db.commit()
        db.refresh(booking)
        return booking
    except Exception:
        db.rollback()
        raise
