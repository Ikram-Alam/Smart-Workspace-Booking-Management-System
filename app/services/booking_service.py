from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Addon, User, WorkspaceNode
from app.patterns.composite import WorkspaceComponent, WorkspaceLeaf, build_tree, path_of
from app.patterns.decorator import BaseCost, decorate
from app.patterns.factory import BookingFactory
from app.patterns.strategy import PricingContext, strategy_for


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
