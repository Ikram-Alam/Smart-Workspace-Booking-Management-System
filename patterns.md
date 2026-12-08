# patterns.md – The Six Design Patterns (code skeletons)

Put each in `app/patterns/<name>.py`. Keep the class names, they are what gets graded. Add a short docstring at the top of each file stating: **Pattern name, Problem it solves, Where it is used.**

---

## 1. Factory – `factory.py`

**Problem:** Each workspace type has different booking rules. Creating them with `if/else` everywhere is messy.

```python
"""Factory Pattern: creates the right Booking object for a workspace type."""
from abc import ABC, abstractmethod
from datetime import datetime

class BaseBooking(ABC):
    booking_type: str
    requires_approval = False
    min_hours = 1

    def __init__(self, user_id, workspace, start: datetime, end: datetime):
        self.user_id, self.workspace, self.start, self.end = user_id, workspace, start, end

    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600

    def validate(self):
        if self.end <= self.start:
            raise ValueError("End time must be after start time")
        if self.hours() < self.min_hours:
            raise ValueError(f"Minimum booking is {self.min_hours} hour(s)")

    @abstractmethod
    def base_cost(self) -> float: ...

    @property
    def initial_status(self):
        return "PENDING_APPROVAL" if self.requires_approval else "CONFIRMED"

class DeskBooking(BaseBooking):
    booking_type = "desk"
    def base_cost(self): return self.hours() * self.workspace.price

class RoomBooking(BaseBooking):
    booking_type = "meeting_room"
    def base_cost(self): return self.hours() * self.workspace.price

class OfficeBooking(BaseBooking):
    booking_type = "private_office"
    min_hours = 8                       # daily-priced
    def base_cost(self):
        days = max(1, round(self.hours() / 24))
        return days * self.workspace.price

class HallBooking(BaseBooking):
    booking_type = "conference_hall"
    requires_approval = True            # admin must approve
    min_hours = 2
    def base_cost(self): return self.hours() * self.workspace.price

class BookingFactory:
    _registry = {
        "desk": DeskBooking,
        "meeting_room": RoomBooking,
        "private_office": OfficeBooking,
        "conference_hall": HallBooking,
    }

    @classmethod
    def create(cls, booking_type, user_id, workspace, start, end) -> BaseBooking:
        try:
            booking = cls._registry[booking_type](user_id, workspace, start, end)
        except KeyError:
            raise ValueError(f"Unknown booking type: {booking_type}")
        booking.validate()
        return booking
```

---

## 2. Adapter – `adapter.py`

**Problem:** Payment providers have different method names and formats; the app wants one interface.

```python
"""Adapter Pattern: gives different payment providers one common interface."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
import uuid, random

@dataclass
class PaymentResult:
    status: str          # SUCCESS | FAILED | PENDING
    reference: str
    provider: str

# ---- Incompatible "external" services (mocked) ----
class ProviderA:                       # JazzCash-like
    def make_transaction(self, total_amount, currency, simulate="success"):
        return {"ok": simulate == "success", "txn": f"A-{uuid.uuid4().hex[:8]}"}

class ProviderB:                       # Stripe-like
    def charge(self, cents, cur, simulate="success"):
        return {"result": {"success": "paid", "failed": "declined", "pending": "processing"}[simulate],
                "id": f"B-{uuid.uuid4().hex[:8]}"}

# ---- Target interface the app uses ----
class PaymentGateway(ABC):
    @abstractmethod
    def process_payment(self, amount: float, simulate: str = "success") -> PaymentResult: ...

# ---- Adapters ----
class ProviderAAdapter(PaymentGateway):
    def __init__(self): self.provider = ProviderA()
    def process_payment(self, amount, simulate="success"):
        r = self.provider.make_transaction(amount, "PKR", simulate)
        return PaymentResult("SUCCESS" if r["ok"] else "FAILED", r["txn"], "ProviderA")

class ProviderBAdapter(PaymentGateway):
    def __init__(self): self.provider = ProviderB()
    def process_payment(self, amount, simulate="success"):
        r = self.provider.charge(int(amount * 100), "PKR", simulate)
        status = {"paid": "SUCCESS", "declined": "FAILED", "processing": "PENDING"}[r["result"]]
        return PaymentResult(status, r["id"], "ProviderB")

def get_gateway(name: str) -> PaymentGateway:
    return {"a": ProviderAAdapter, "b": ProviderBAdapter}[name]()
```

---

## 3. Composite – `composite.py`

**Problem:** Treat one desk, a floor, or a whole building the same way (price, capacity, list).

```python
"""Composite Pattern: workspace tree (Building > Floor > Desk/Room/...)."""
from abc import ABC, abstractmethod

class WorkspaceComponent(ABC):
    def __init__(self, node): self.node = node
    @property
    def name(self): return self.node.name
    @abstractmethod
    def total_capacity(self) -> int: ...
    @abstractmethod
    def count_units(self) -> int: ...
    @abstractmethod
    def describe(self, indent=0) -> list[str]: ...
    def is_bookable(self) -> bool: return False

class WorkspaceLeaf(WorkspaceComponent):          # Desk, Room, Office, Hall
    def total_capacity(self): return self.node.capacity
    def count_units(self): return 1
    def is_bookable(self): return True
    def describe(self, indent=0):
        return [f"{'  '*indent}- {self.name} (cap {self.node.capacity}, PKR {self.node.price}/{self.node.price_unit})"]

class WorkspaceGroup(WorkspaceComponent):         # Floor, Building
    def __init__(self, node):
        super().__init__(node); self.children: list[WorkspaceComponent] = []
    def add(self, c): self.children.append(c)
    def total_capacity(self): return sum(c.total_capacity() for c in self.children)
    def count_units(self): return sum(c.count_units() for c in self.children)
    def describe(self, indent=0):
        lines = [f"{'  '*indent}+ {self.name} [{self.count_units()} units, cap {self.total_capacity()}]"]
        for c in self.children: lines += c.describe(indent + 1)
        return lines

def build_tree(nodes) -> WorkspaceComponent:
    """nodes: flat list of workspace_nodes rows. Returns root component."""
    comps = {n.id: (WorkspaceGroup(n) if n.node_type in ("building", "floor") else WorkspaceLeaf(n)) for n in nodes}
    root = None
    for n in nodes:
        if n.parent_id: comps[n.parent_id].add(comps[n.id])
        else: root = comps[n.id]
    return root

def path_of(node, by_id) -> str:
    parts = []
    while node: parts.append(node.name); node = by_id.get(node.parent_id)
    return " > ".join(reversed(parts))
```

---

## 4. Strategy – `strategy.py`

**Problem:** Discount rules differ per membership plan and must be swappable.

```python
"""Strategy Pattern: interchangeable discount algorithms per membership plan."""
from abc import ABC, abstractmethod

class PricingStrategy(ABC):
    name = "base"
    @abstractmethod
    def discount(self, amount: float) -> float: ...

class BasicStrategy(PricingStrategy):
    name = "Basic";    discount = lambda self, a: 0.0
class PremiumStrategy(PricingStrategy):
    name = "Premium";  discount = lambda self, a: a * 0.10
class BusinessStrategy(PricingStrategy):
    name = "Business"; discount = lambda self, a: a * 0.20
class StudentStrategy(PricingStrategy):
    name = "Student";  discount = lambda self, a: a * 0.15

STRATEGIES = {"basic": BasicStrategy, "premium": PremiumStrategy,
              "business": BusinessStrategy, "student": StudentStrategy}

class PricingContext:
    def __init__(self, strategy: PricingStrategy): self.strategy = strategy
    def set_strategy(self, s): self.strategy = s
    def apply(self, subtotal: float) -> tuple[float, float]:
        d = round(self.strategy.discount(subtotal), 2)
        return d, round(subtotal - d, 2)           # (discount, total)

def strategy_for(plan) -> PricingStrategy:
    key = plan.strategy_key if plan else "basic"
    return STRATEGIES[key]()
```

---

## 5. Observer – `observer.py`

**Problem:** When a booking changes, several parties must react without the booking code knowing them.

```python
"""Observer Pattern: EventBus notifies all subscribed observers."""
from abc import ABC, abstractmethod
from collections import defaultdict

class Observer(ABC):
    @abstractmethod
    def update(self, event: str, data: dict, db) -> None: ...

class CustomerNotifier(Observer):
    def update(self, event, data, db):
        from app.models import Notification
        msgs = {"booking.confirmed": f"Booking {data['code']} confirmed ✅",
                "booking.pending":   f"Booking {data['code']} awaiting admin approval ⏳",
                "booking.cancelled": f"Booking {data['code']} cancelled, refund initiated",
                "payment.success":   f"Payment of PKR {data['amount']:,.0f} received 💳",
                "payment.failed":    f"Payment for {data['code']} failed ❌"}
        if event in msgs:
            db.add(Notification(user_id=data["user_id"], message=msgs[event], kind=event))

class AdminNotifier(Observer):
    def update(self, event, data, db):
        from app.models import Notification, User
        if event in ("booking.confirmed", "booking.pending", "booking.cancelled"):
            for admin in db.query(User).filter_by(role="admin"):
                db.add(Notification(user_id=admin.id, message=f"[Admin] {event} – {data['code']}", kind=event))

class AuditLogger(Observer):
    log: list[str] = []
    def update(self, event, data, db):
        AuditLogger.log.append(f"{event}: {data.get('code')}")

class EventBus:
    def __init__(self): self._subs = defaultdict(list)
    def subscribe(self, event: str, obs: Observer): self._subs[event].append(obs)
    def publish(self, event: str, data: dict, db):
        for obs in self._subs[event]: obs.update(event, data, db)

def default_bus() -> EventBus:
    bus = EventBus()
    for ev in ("booking.confirmed", "booking.pending", "booking.cancelled", "payment.success", "payment.failed"):
        bus.subscribe(ev, CustomerNotifier()); bus.subscribe(ev, AuditLogger())
    for ev in ("booking.confirmed", "booking.pending", "booking.cancelled"):
        bus.subscribe(ev, AdminNotifier())
    return bus
```

---

## 6. Decorator – `decorator.py`

**Problem:** Optional add-ons in any combination without a class per combination.

```python
"""Decorator Pattern: stack add-ons on a booking's cost."""
from abc import ABC, abstractmethod

class Costed(ABC):
    @abstractmethod
    def cost(self) -> float: ...
    @abstractmethod
    def items(self) -> list[tuple[str, float]]: ...

class BaseCost(Costed):
    def __init__(self, label: str, amount: float): self.label, self.amount = label, amount
    def cost(self): return self.amount
    def items(self): return [(self.label, self.amount)]

class AddOnDecorator(Costed):
    label = "Add-on"; price = 0.0
    def __init__(self, inner: Costed, price: float | None = None):
        self.inner = inner
        if price is not None: self.price = price
    def cost(self): return self.inner.cost() + self.price
    def items(self): return self.inner.items() + [(self.label, self.price)]

class Projector(AddOnDecorator):       label = "Projector";            price = 500
class Refreshments(AddOnDecorator):    label = "Refreshments";         price = 800
class Whiteboard(AddOnDecorator):      label = "Whiteboard";           price = 300
class VideoConferencing(AddOnDecorator): label = "Video conferencing"; price = 1000

ADDON_CLASSES = {"projector": Projector, "refreshments": Refreshments,
                 "whiteboard": Whiteboard, "video_conf": VideoConferencing}

def decorate(base: Costed, addon_keys: list[str], price_overrides: dict | None = None) -> Costed:
    for k in addon_keys:
        base = ADDON_CLASSES[k](base, (price_overrides or {}).get(k))
    return base
```

---

## Orchestration – `services/booking_service.py`

```python
def preview(db, user, workspace_id, start, end, addon_keys):
    node = db.get(WorkspaceNode, workspace_id)
    assert_bookable(node)                                   # COMPOSITE (leaf only)
    path = path_of(node, nodes_by_id(db))
    booking = BookingFactory.create(node.node_type, user.id, node, start, end)   # FACTORY
    priced = decorate(BaseCost(node.name, booking.base_cost()), addon_keys)      # DECORATOR
    subtotal = priced.cost()
    discount, total = PricingContext(strategy_for(user.plan)).apply(subtotal)    # STRATEGY
    return dict(path=path, items=priced.items(), subtotal=subtotal,
                discount=discount, total=total, plan=user.plan.name if user.plan else "Basic",
                status=booking.initial_status)

def create_booking(db, user, workspace_id, start, end, addon_keys, provider, simulate="success"):
    p = preview(db, user, workspace_id, start, end, addon_keys)
    check_overlap(db, workspace_id, start, end)             # raises 409 on conflict
    row = save_booking(db, user, workspace_id, start, end, p)
    bus = default_bus()                                     # OBSERVER
    if row.status == "PENDING_APPROVAL":
        bus.publish("booking.pending", ev(row), db)
    else:
        result = get_gateway(provider).process_payment(row.total, simulate)      # ADAPTER
        save_payment(db, row, result)
        if result.status == "SUCCESS":
            bus.publish("payment.success", ev(row), db); bus.publish("booking.confirmed", ev(row), db)
        else:
            row.status = "CANCELLED" if result.status == "FAILED" else row.status
            bus.publish("payment.failed", ev(row), db)
    db.commit()
    return row
```
