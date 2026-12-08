from sqlalchemy.orm import Session

from app.auth import hash_password
from app.models import Addon, MembershipPlan, User, WorkspaceNode


def seed_database(db: Session) -> None:
    if db.query(MembershipPlan).count() == 0:
        db.add_all([
            MembershipPlan(name="Basic", monthly_price=0, discount_percent=0, strategy_key="basic"),
            MembershipPlan(name="Premium", monthly_price=2500, discount_percent=10, strategy_key="premium"),
            MembershipPlan(name="Business", monthly_price=5000, discount_percent=20, strategy_key="business"),
        ])

    if db.query(Addon).count() == 0:
        db.add_all([
            Addon(name="Projector", price=500, key="projector"),
            Addon(name="Refreshments", price=800, key="refreshments"),
            Addon(name="Whiteboard", price=300, key="whiteboard"),
            Addon(name="Video Conferencing", price=1200, key="video_conf"),
        ])

    db.flush()
    plans = {plan.name: plan for plan in db.query(MembershipPlan).all()}

    if db.query(User).count() == 0:
        db.add_all([
            User(name="Workspace Admin", email="admin@workspace.com", password_hash=hash_password("admin123"), role="admin", plan_id=plans["Business"].id),
            User(name="Sara Khan", email="sara@example.com", password_hash=hash_password("member123"), role="member", plan_id=plans["Premium"].id),
            User(name="Ali Hassan", email="ali@example.com", password_hash=hash_password("member123"), role="member", plan_id=plans["Basic"].id),
        ])

    if db.query(WorkspaceNode).count() == 0:
        building = WorkspaceNode(name="WorkSpace HQ", node_type="building", capacity=0, description="Main workspace building")
        db.add(building)
        db.flush()

        floor_specs = [
            ("Floor 1", "Ground floor", [
                ("Desk A1", "desk", 1, 500), ("Desk A2", "desk", 1, 500),
                ("Meeting Room A", "meeting_room", 6, 2000),
            ]),
            ("Floor 2", "Product and collaboration floor", [
                ("Desk B1", "desk", 1, 600), ("Private Office B", "private_office", 4, 3500),
                ("Meeting Room B", "meeting_room", 8, 2500),
            ]),
            ("Floor 3", "Events and executive floor", [
                ("Conference Hall", "conference_hall", 40, 5000),
                ("Desk C1", "desk", 1, 700), ("Private Office C", "private_office", 6, 4000),
            ]),
        ]
        for floor_name, floor_description, spaces in floor_specs:
            floor = WorkspaceNode(name=floor_name, node_type="floor", parent_id=building.id, capacity=sum(s[2] for s in spaces), description=floor_description)
            db.add(floor)
            db.flush()
            for name, node_type, capacity, price in spaces:
                db.add(WorkspaceNode(
                    name=name,
                    node_type=node_type,
                    parent_id=floor.id,
                    capacity=capacity,
                    price=price,
                    price_unit="day" if node_type == "private_office" else "hour",
                    description=f"{name} in {floor_name}",
                ))

    db.commit()
