from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Booking, User, WorkspaceNode
from app.patterns.composite import WorkspaceGroup, WorkspaceLeaf, build_tree
from app.patterns.factory import BookingFactory
from app.routers.workspaces import has_booking_conflict


def test_composite_floor_capacity_and_units():
    floor = SimpleNamespace(id=2, name="Floor 2", node_type="floor", parent_id=1, capacity=0)
    desk = SimpleNamespace(id=3, name="Desk B1", node_type="desk", parent_id=2, capacity=1)
    room = SimpleNamespace(id=4, name="Room B", node_type="meeting_room", parent_id=2, capacity=8)
    building = SimpleNamespace(id=1, name="WorkSpace HQ", node_type="building", parent_id=None, capacity=0)

    tree = build_tree([building, floor, desk, room])
    floor_component = tree.children[0]

    assert isinstance(floor_component, WorkspaceGroup)
    assert floor_component.total_capacity() == 9
    assert floor_component.count_units() == 2


def test_factory_returns_classes_and_hall_requires_approval():
    workspace = SimpleNamespace(price=2000)
    start = datetime(2026, 12, 8, 10, 0)
    end = datetime(2026, 12, 8, 12, 0)

    desk = BookingFactory.create("desk", 1, workspace, start, end)
    hall = BookingFactory.create("conference_hall", 1, workspace, start, end)

    assert desk.booking_type == "desk"
    assert desk.base_cost() == 4000
    assert hall.initial_status == "PENDING_APPROVAL"


def test_overlap_and_back_to_back():
    db = SessionLocal()
    try:
        workspace = db.query(WorkspaceNode).filter(
            WorkspaceNode.node_type.in_(("desk", "meeting_room", "private_office", "conference_hall"))
        ).first()
        user = db.query(User).first()
        if not workspace or not user:
            raise AssertionError("Seeded workspace and user are required")
        workspace_id = workspace.id
        user_id = user.id

        db.add(Booking(
            code="TEST-PHASE2",
            user_id=user_id,
            workspace_id=workspace_id,
            booking_type="desk",
            start_time=datetime(2099, 12, 8, 10, 0),
            end_time=datetime(2099, 12, 8, 12, 0),
            status="CONFIRMED",
            subtotal=100,
            discount=0,
            total=100,
        ))
        db.commit()

        assert has_booking_conflict(
            db, workspace_id,
            datetime(2099, 12, 8, 11, 0),
            datetime(2099, 12, 8, 13, 0),
        )
        assert not has_booking_conflict(
            db, workspace_id,
            datetime(2099, 12, 8, 12, 0),
            datetime(2099, 12, 8, 13, 0),
        )
    finally:
        db.query(Booking).filter_by(code="TEST-PHASE2").delete()
        db.commit()
        db.close()


def test_workspace_api_and_member_pages():
    with TestClient(app) as client:
        workspaces = client.get("/api/workspaces")
        assert workspaces.status_code == 200
        assert len(workspaces.json()) >= 9

        login = client.post(
            "/login",
            data={"email": "ali@example.com", "password": "member123"},
            follow_redirects=False,
        )
        assert login.status_code == 303

        explore = client.get("/explore")
        assert explore.status_code == 200
        assert "Find your perfect space" in explore.text

        workspace_id = workspaces.json()[0]["id"]
        availability = client.get(
            f"/api/workspaces/{workspace_id}/availability",
            params={"date": "2026-12-08"},
        )
        assert availability.status_code == 200
        assert len(availability.json()["slots"]) == 12

        detail = client.get(f"/workspaces/{workspace_id}")
        assert detail.status_code == 200


def test_admin_tree_requires_admin():
    with TestClient(app) as client:
        login = client.post(
            "/login",
            data={"email": "ali@example.com", "password": "member123"},
            follow_redirects=False,
        )
        assert login.status_code == 303
        assert client.get("/admin/workspaces").status_code == 403

        client.post(
            "/login",
            data={"email": "admin@workspace.com", "password": "admin123"},
            follow_redirects=False,
        )
        page = client.get("/admin/workspaces")
        assert page.status_code == 200
        assert "Composite workspace tree" in page.text
