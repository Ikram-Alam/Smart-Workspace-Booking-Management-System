from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Addon, Notification, User, WorkspaceNode
from app.patterns.adapter import get_gateway
from app.patterns.composite import WorkspaceComponent, WorkspaceLeaf, build_tree, path_of
from app.patterns.decorator import BaseCost, decorate
from app.patterns.factory import BookingFactory
from app.patterns.observer import default_bus
from app.patterns.strategy import PricingContext, strategy_for
from app.routers.pages import page_context


router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/pattern-demo")
async def pattern_demo_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request,
        "pattern_demo.html",
        page_context(request, db),
    )


@router.get("/api/demo/run")
def run_pattern_demo(db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email="sara@example.com").first()
    workspace = db.query(WorkspaceNode).filter_by(
        name="Meeting Room A",
        node_type="meeting_room",
        is_active=True,
    ).first()
    if user is None or workspace is None:
        raise HTTPException(status_code=503, detail="Demo account or workspace is not available")

    nodes = db.query(WorkspaceNode).all()
    tree = build_tree(nodes)
    if tree is None:
        raise HTTPException(status_code=503, detail="Workspace tree is not available")

    components: dict[int, WorkspaceComponent] = {}

    def index_components(component: WorkspaceComponent) -> None:
        components[component.node.id] = component
        if hasattr(component, "children"):
            for child in component.children:
                index_components(child)

    index_components(tree)
    if not isinstance(components.get(workspace.id), WorkspaceLeaf):
        raise HTTPException(status_code=503, detail="Demo workspace is not bookable")

    start = datetime(2099, 12, 8, 10, 0)
    end = datetime(2099, 12, 8, 12, 0)
    booking = BookingFactory.create(workspace.node_type, user.id, workspace, start, end)
    addon_keys = ["projector", "refreshments"]
    addons = db.query(Addon).filter(Addon.key.in_(addon_keys)).all()
    if len(addons) != len(addon_keys):
        raise HTTPException(status_code=503, detail="Demo add-ons are not available")

    addon_prices = {addon.key: addon.price for addon in addons}
    priced = decorate(
        BaseCost(workspace.name, booking.base_cost()),
        addon_keys,
        addon_prices,
    )
    subtotal = round(priced.cost(), 2)
    addon_detail = " + ".join(
        f"{label} PKR {amount:,.0f}" for label, amount in priced.items()[1:]
    )
    pricing_strategy = strategy_for(user.plan)
    discount, total = PricingContext(pricing_strategy).apply(subtotal)
    payment = get_gateway("a").process_payment(total, "success")

    event_bus = default_bus()
    event_data = {"user_id": user.id, "code": "DEMO-BOOKING", "amount": total}
    event_bus.publish("payment.success", event_data, db)
    event_bus.publish("booking.confirmed", event_data, db)
    notification_count = sum(isinstance(item, Notification) for item in db.new)
    db.rollback()

    return {
        "steps": [
            {
                "pattern": "Composite",
                "detail": f"Resolved: {path_of(workspace, {node.id: node for node in nodes})}",
                "source": "app/patterns/composite.py",
            },
            {
                "pattern": "Factory",
                "detail": f"Created {booking.__class__.__name__} (hourly, min 1h)",
                "source": "app/patterns/factory.py",
            },
            {
                "pattern": "Decorator",
                "detail": (
                    f"PKR {booking.base_cost():,.0f} + {addon_detail} "
                    f"= PKR {subtotal:,.0f}"
                ),
                "source": "app/patterns/decorator.py",
            },
            {
                "pattern": "Strategy",
                "detail": (
                    f"{pricing_strategy.__class__.__name__}: "
                    f"-{user.plan.discount_percent if user.plan else 0:g}% "
                    f"= PKR {discount:,.0f} discount; total PKR {total:,.0f}"
                ),
                "source": "app/patterns/strategy.py",
            },
            {
                "pattern": "Adapter",
                "detail": f"ProviderA transaction for PKR {total:,.0f}: {payment.status}",
                "source": "app/patterns/adapter.py",
            },
            {
                "pattern": "Observer",
                "detail": (
                    f"Notified customer and admin; audit event recorded "
                    f"({notification_count} notifications queued)"
                ),
                "source": "app/patterns/observer.py",
            },
        ],
        "result": {
            "total": total,
            "status": payment.status,
            "notifications_created": notification_count,
        },
    }
