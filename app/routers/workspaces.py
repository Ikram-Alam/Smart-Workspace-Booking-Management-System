from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Booking, WorkspaceNode
from app.patterns.composite import WorkspaceLeaf, build_tree, path_of


router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


@router.get("")
def list_workspaces(
    node_type: str | None = None,
    capacity: int | None = Query(default=None, ge=1),
    search: str | None = None,
    db: Session = Depends(get_db),
):
    nodes = db.query(WorkspaceNode).filter(
        WorkspaceNode.is_active == True,
        WorkspaceNode.node_type.in_(("desk", "meeting_room", "private_office", "conference_hall")),
    )
    if node_type:
        nodes = nodes.filter(WorkspaceNode.node_type == node_type)
    if capacity:
        nodes = nodes.filter(WorkspaceNode.capacity >= capacity)
    if search:
        nodes = nodes.filter(WorkspaceNode.name.ilike(f"%{search}%"))

    all_nodes = db.query(WorkspaceNode).all()
    by_id = {node.id: node for node in all_nodes}
    result = []
    for node in nodes.all():
        result.append({
            "id": node.id,
            "name": node.name,
            "node_type": node.node_type,
            "capacity": node.capacity,
            "price": node.price,
            "price_unit": node.price_unit,
            "description": node.description,
            "path": path_of(node, by_id),
        })
    return result


def has_booking_conflict(db: Session, workspace_id: int, start: datetime, end: datetime) -> bool:
    """A non-cancelled booking conflicts when both ranges overlap."""
    if end <= start:
        return True
    return db.query(Booking).filter(
        Booking.workspace_id == workspace_id,
        Booking.status != "CANCELLED",
        Booking.start_time < end,
        Booking.end_time > start,
    ).first() is not None


@router.get("/{workspace_id}/availability")
def workspace_availability(
    workspace_id: int,
    date: str,
    db: Session = Depends(get_db),
):
    try:
        selected_date = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Date must use YYYY-MM-DD format")

    node = db.get(WorkspaceNode, workspace_id)
    if not node or not node.is_active:
        raise HTTPException(status_code=404, detail="Workspace not found")

    all_nodes = db.query(WorkspaceNode).all()
    tree = build_tree(all_nodes)
    if tree is None:
        raise HTTPException(status_code=404, detail="Workspace tree not found")

    components = {}

    def index_components(component):
        components[component.node.id] = component
        if hasattr(component, "children"):
            for child in component.children:
                index_components(child)

    index_components(tree)
    component = components.get(workspace_id)
    if not component or not isinstance(component, WorkspaceLeaf):
        raise HTTPException(status_code=400, detail="Only individual workspaces can be booked")

    day_start = selected_date.replace(hour=8, minute=0, second=0, microsecond=0)
    day_end = selected_date.replace(hour=20, minute=0, second=0, microsecond=0)
    bookings = db.query(Booking).filter(
        Booking.workspace_id == workspace_id,
        Booking.status != "CANCELLED",
        Booking.start_time < day_end,
        Booking.end_time > day_start,
    ).all()

    slots = []
    for hour in range(8, 20):
        start = selected_date.replace(hour=hour, minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
        conflict = has_booking_conflict(db, workspace_id, start, end)
        slots.append({
            "start": start.strftime("%H:%M"),
            "end": end.strftime("%H:%M"),
            "available": not conflict,
        })

    return {
        "workspace_id": workspace_id,
        "date": date,
        "slots": slots,
        "bookings": [
            {
                "start": booking.start_time.strftime("%H:%M"),
                "end": booking.end_time.strftime("%H:%M"),
            }
            for booking in bookings
        ],
    }
