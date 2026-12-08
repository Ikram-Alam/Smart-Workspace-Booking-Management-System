from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Booking, MembershipPlan, Notification, Payment, User, WorkspaceNode, booking_addons
from app.patterns.adapter import get_gateway
from app.patterns.composite import WorkspaceGroup, WorkspaceLeaf, build_tree
from app.patterns.decorator import BaseCost, Projector, Refreshments, decorate
from app.patterns.factory import BookingFactory
from app.patterns.observer import EventBus, Observer
from app.patterns.strategy import BasicStrategy, PremiumStrategy, PricingContext, strategy_for
from app.routers.workspaces import has_booking_conflict


def test_decorator_adds_selected_addons_and_database_prices():
    base = BaseCost("Meeting Room A", 4000)
    priced = decorate(base, ["projector", "refreshments"])

    assert priced.cost() == 5300
    assert priced.items() == [
        ("Meeting Room A", 4000),
        ("Projector", 500),
        ("Refreshments", 800),
    ]
    assert decorate(base, ["projector"], {"projector": 650}).cost() == 4650
    assert isinstance(priced, Refreshments)
    assert isinstance(priced.inner, Projector)


def test_strategy_applies_plan_discount_after_addons():
    discount, total = PricingContext(PremiumStrategy()).apply(5300)

    assert discount == 530
    assert total == 4770
    assert PricingContext(BasicStrategy()).apply(5300) == (0, 5300)
    assert strategy_for(None).name == "Basic"


def test_payment_adapters_normalize_all_simulated_outcomes():
    expected = {"success": "SUCCESS", "failed": "FAILED", "pending": "PENDING"}

    for provider in ("a", "b"):
        for outcome, status in expected.items():
            result = get_gateway(provider).process_payment(4200, outcome)
            assert result.status == status
            assert result.reference


def test_event_bus_notifies_subscribers():
    class Recorder(Observer):
        def __init__(self):
            self.events = []

        def update(self, event, data, db):
            self.events.append((event, data["code"]))

    bus = EventBus()
    observer = Recorder()
    bus.subscribe("booking.confirmed", observer)
    bus.publish("booking.confirmed", {"code": "WS-TEST"}, None)

    assert observer.events == [("booking.confirmed", "WS-TEST")]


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


def test_booking_price_preview_requires_login_and_uses_membership_and_addons():
    workspaces = SessionLocal()
    try:
        workspace = workspaces.query(WorkspaceNode).filter_by(node_type="meeting_room").first()
        workspace_id = workspace.id
    finally:
        workspaces.close()

    payload = {
        "workspace_id": workspace_id,
        "start": "2026-12-08T10:00:00",
        "end": "2026-12-08T12:00:00",
        "addon_keys": ["projector", "refreshments"],
    }
    with TestClient(app) as client:
        assert client.post("/api/bookings/preview", json=payload).status_code == 401
        client.post(
            "/login",
            data={"email": "sara@example.com", "password": "member123"},
            follow_redirects=False,
        )
        response = client.post("/api/bookings/preview", json=payload)

    assert response.status_code == 200
    preview = response.json()
    assert preview["plan"] == "Premium"
    assert preview["discount_percent"] == 10
    assert preview["subtotal"] > preview["discount"] > 0
    assert preview["total"] == preview["subtotal"] - preview["discount"]
    assert [item["label"] for item in preview["items"]][-2:] == ["Projector", "Refreshments"]


def test_membership_page_updates_and_persists_current_users_plan():
    db = SessionLocal()
    try:
        premium_plan_id = db.query(MembershipPlan).filter_by(strategy_key="premium").one().id
        original_plan_id = db.query(User).filter_by(email="ali@example.com").one().plan_id
    finally:
        db.close()

    try:
        with TestClient(app) as client:
            client.post(
                "/login",
                data={"email": "ali@example.com", "password": "member123"},
                follow_redirects=False,
            )
            page = client.get("/membership")
            assert page.status_code == 200
            assert "More focus, better rates" in page.text

            response = client.post("/membership", data={"plan_id": premium_plan_id}, follow_redirects=False)
            assert response.status_code == 303
            assert response.headers["location"] == "/membership?updated=1"
            updated_page = client.get(response.headers["location"])
            assert "Your membership has been updated" in updated_page.text
            assert "Your current plan" in updated_page.text
    finally:
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(email="ali@example.com").one()
            user.plan_id = original_plan_id
            db.commit()
        finally:
            db.close()


def test_checkout_booking_notifications_and_refund_lifecycle():
    db = SessionLocal()
    try:
        workspace_id = db.query(WorkspaceNode).filter_by(name="Meeting Room A").one().id
    finally:
        db.close()

    booking_ids = []
    try:
        with TestClient(app) as client:
            login = client.post(
                "/login",
                data={"email": "sara@example.com", "password": "member123"},
                follow_redirects=False,
            )
            assert login.status_code == 303

            form = {
                "workspace_id": workspace_id,
                "date": "2099-12-08",
                "start_time": "10:00",
                "end_time": "12:00",
                "addon_keys": ["projector", "refreshments"],
            }
            checkout = client.post("/checkout", data=form)
            assert checkout.status_code == 200
            assert "Provider A" in checkout.text

            payment = client.post(
                "/checkout/pay",
                data={**form, "provider": "a", "simulate": "success"},
                follow_redirects=False,
            )
            assert payment.status_code == 303
            booking_id = int(payment.headers["location"].rsplit("/", 1)[1])
            booking_ids.append(booking_id)
            result_page = client.get(payment.headers["location"])
            assert result_page.status_code == 200
            assert "Payment received" in result_page.text
            assert client.get(f"/invoice/{booking_id}").status_code == 200

            overlapping = client.post("/api/bookings", json={
                "workspace_id": workspace_id,
                "start": "2099-12-08T11:00:00",
                "end": "2099-12-08T13:00:00",
                "addon_keys": [],
                "provider": "a",
                "simulate": "success",
            })
            assert overlapping.status_code == 409

            pending = client.post("/api/bookings", json={
                "workspace_id": workspace_id,
                "start": "2099-12-08T12:00:00",
                "end": "2099-12-08T13:00:00",
                "addon_keys": [],
                "provider": "b",
                "simulate": "pending",
            })
            assert pending.status_code == 201
            pending_id = pending.json()["id"]
            booking_ids.append(pending_id)
            assert pending.json()["status"] == "PENDING_PAYMENT"

            failed = client.post("/api/bookings", json={
                "workspace_id": workspace_id,
                "start": "2099-12-08T13:00:00",
                "end": "2099-12-08T14:00:00",
                "addon_keys": [],
                "provider": "a",
                "simulate": "failed",
            })
            assert failed.status_code == 201
            failed_id = failed.json()["id"]
            booking_ids.append(failed_id)
            assert failed.json()["status"] == "CANCELLED"

            cancel = client.post(f"/bookings/{booking_id}/cancel", follow_redirects=False)
            assert cancel.status_code == 303
            pending_cancel = client.post(f"/api/bookings/{pending_id}/cancel")
            assert pending_cancel.status_code == 200
            assert pending_cancel.json()["refund_amount"] == 0

            my_bookings = client.get("/my-bookings")
            assert my_bookings.status_code == 200
            assert "My bookings" in my_bookings.text
            notification_page = client.get("/notifications")
            assert notification_page.status_code == 200
            assert "refund initiated" in notification_page.text
            assert "Payment for" in notification_page.text

        db = SessionLocal()
        try:
            payments = {
                payment.booking_id: payment.status
                for payment in db.query(Payment).filter(Payment.booking_id.in_(booking_ids)).all()
            }
            assert payments[booking_id] == "REFUNDED"
            assert payments[pending_id] == "PENDING"
            assert payments[failed_id] == "FAILED"
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            for booking_id in booking_ids:
                booking = db.get(Booking, booking_id)
                if booking is None:
                    continue
                db.query(Notification).filter(
                    Notification.message.contains(booking.code)
                ).delete(synchronize_session=False)
                db.query(Payment).filter_by(booking_id=booking_id).delete(synchronize_session=False)
                db.execute(
                    booking_addons.delete().where(booking_addons.c.booking_id == booking_id)
                )
                db.delete(booking)
            db.commit()
        finally:
            db.close()


def test_phase5_admin_dashboard_plans_hall_approval_and_pattern_demo():
    db = SessionLocal()
    try:
        hall_id = db.query(WorkspaceNode).filter_by(node_type="conference_hall").one().id
        basic_plan_id = db.query(MembershipPlan).filter_by(strategy_key="basic").one().id
        hall_start = None
        for day_offset in range(3650):
            candidate = datetime(2099, 12, 10, 10, 0) + timedelta(days=day_offset)
            conflict = db.query(Booking.id).filter(
                Booking.workspace_id == hall_id,
                Booking.status != "CANCELLED",
                Booking.start_time < candidate + timedelta(hours=2),
                Booking.end_time > candidate,
            ).first()
            if conflict is None:
                hall_start = candidate
                break
        assert hall_start is not None
    finally:
        db.close()

    booking_id = None
    try:
        with TestClient(app) as client:
            client.post(
                "/login",
                data={"email": "ali@example.com", "password": "member123"},
                follow_redirects=False,
            )
            assert client.get("/admin").status_code == 403
            assert client.get("/admin/plans").status_code == 403
            assert client.get("/api/admin/stats").status_code == 403

            client.post(
                "/login",
                data={"email": "admin@workspace.com", "password": "admin123"},
                follow_redirects=False,
            )
            dashboard = client.get("/admin")
            assert dashboard.status_code == 200
            stats = client.get("/api/admin/stats")
            assert stats.status_code == 200
            data = stats.json()
            assert data["stats"]["users"] >= 3
            assert len(data["bookings_last_14_days"]["labels"]) == 14
            assert len(data["revenue_by_plan"]["labels"]) == 4
            assert client.get("/admin/bookings").status_code == 200

            plans_page = client.get("/admin/plans")
            assert plans_page.status_code == 200
            protected_delete = client.post(f"/admin/plans/{basic_plan_id}/delete", follow_redirects=False)
            assert protected_delete.status_code == 303
            assert "assigned to users" in client.get(protected_delete.headers["location"]).text

            create_plan = client.post(
                "/admin/plans",
                data={
                    "name": "Phase 5 Temp",
                    "monthly_price": "1200",
                    "discount_percent": "12",
                    "strategy_key": "premium",
                },
                follow_redirects=False,
            )
            assert create_plan.status_code == 303
            db = SessionLocal()
            try:
                temp_plan_id = db.query(MembershipPlan).filter_by(name="Phase 5 Temp").one().id
            finally:
                db.close()

            update_plan = client.post(
                f"/admin/plans/{temp_plan_id}",
                data={
                    "name": "Phase 5 Updated",
                    "monthly_price": "1500",
                    "discount_percent": "15",
                    "strategy_key": "business",
                },
                follow_redirects=False,
            )
            assert update_plan.status_code == 303
            assert "Phase 5 Updated" in client.get("/admin/plans").text
            delete_plan = client.post(f"/admin/plans/{temp_plan_id}/delete", follow_redirects=False)
            assert delete_plan.status_code == 303

            client.post(
                "/login",
                data={"email": "sara@example.com", "password": "member123"},
                follow_redirects=False,
            )
            hall_booking = client.post("/api/bookings", json={
                "workspace_id": hall_id,
                "start": hall_start.isoformat(),
                "end": (hall_start + timedelta(hours=2)).isoformat(),
                "addon_keys": [],
                "provider": "a",
                "simulate": "success",
            })
            assert hall_booking.status_code == 201
            booking_id = hall_booking.json()["id"]
            assert hall_booking.json()["status"] == "PENDING_APPROVAL"
            assert hall_booking.json()["payment"] is None
            assert client.post(f"/admin/bookings/{booking_id}/approve").status_code == 403

            client.post(
                "/login",
                data={"email": "admin@workspace.com", "password": "admin123"},
                follow_redirects=False,
            )
            approval = client.post(
                f"/admin/bookings/{booking_id}/approve",
                follow_redirects=False,
            )
            assert approval.status_code == 303
            db = SessionLocal()
            try:
                approved_booking = db.get(Booking, booking_id)
                payment = db.query(Payment).filter_by(booking_id=booking_id).one()
                notification_count = db.query(Notification).filter(
                    Notification.message.contains(approved_booking.code)
                ).count()
                assert approved_booking.status == "CONFIRMED"
                assert payment.status == "SUCCESS"
                assert notification_count >= 2
            finally:
                db.close()
            managed = client.get("/admin/bookings")
            assert managed.status_code == 200
            assert "approved and payment simulated" in managed.text

            demo_page = client.get("/pattern-demo")
            assert demo_page.status_code == 200
            demo = client.get("/api/demo/run")
            assert demo.status_code == 200
            assert [step["pattern"] for step in demo.json()["steps"]] == [
                "Composite",
                "Factory",
                "Decorator",
                "Strategy",
                "Adapter",
                "Observer",
            ]
            assert demo.json()["result"]["status"] == "SUCCESS"
            assert demo.json()["result"]["notifications_created"] >= 2
            db = SessionLocal()
            try:
                assert db.query(Booking).filter_by(code="DEMO-BOOKING").count() == 0
                assert db.query(Notification).filter(
                    Notification.message.contains("DEMO-BOOKING")
                ).count() == 0
            finally:
                db.close()
    finally:
        db = SessionLocal()
        try:
            if booking_id is not None:
                booking = db.get(Booking, booking_id)
                if booking:
                    db.query(Notification).filter(
                        Notification.message.contains(booking.code)
                    ).delete(synchronize_session=False)
                    db.query(Payment).filter_by(booking_id=booking_id).delete(synchronize_session=False)
                    db.execute(
                        booking_addons.delete().where(booking_addons.c.booking_id == booking_id)
                    )
                    db.delete(booking)
            db.query(MembershipPlan).filter_by(name="Phase 5 Temp").delete(synchronize_session=False)
            db.query(MembershipPlan).filter_by(name="Phase 5 Updated").delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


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
