"""Observer Pattern: publishes booking events; used for customer and admin notifications."""
from abc import ABC, abstractmethod
from collections import defaultdict

from sqlalchemy.orm import Session


class Observer(ABC):
    @abstractmethod
    def update(self, event: str, data: dict, db: Session) -> None: ...


class CustomerNotifier(Observer):
    def update(self, event: str, data: dict, db: Session) -> None:
        from app.models import Notification

        code = data["code"]
        messages = {
            "booking.confirmed": f"Booking {code} confirmed.",
            "booking.pending": f"Booking {code} is awaiting admin approval.",
            "payment.success": f"Payment for {code}: PKR {data['amount']:,.0f} received.",
            "payment.pending": f"Payment for {code} is pending confirmation.",
            "payment.failed": f"Payment for {code} failed.",
        }
        if event == "booking.cancelled":
            refund_amount = data["refund_amount"]
            message = (
                f"Booking {code} cancelled. PKR {refund_amount:,.0f} refund initiated."
                if refund_amount
                else f"Booking {code} cancelled."
            )
        else:
            message = messages.get(event)
        if message:
            db.add(Notification(user_id=data["user_id"], message=message, kind=event))


class AdminNotifier(Observer):
    def update(self, event: str, data: dict, db: Session) -> None:
        from app.models import Notification, User

        if event in {"booking.confirmed", "booking.pending", "booking.cancelled"}:
            admins = db.query(User).filter_by(role="admin").all()
            for admin in admins:
                db.add(Notification(
                    user_id=admin.id,
                    message=f"[Admin] {event} - {data['code']}",
                    kind=event,
                ))


class AuditLogger(Observer):
    log: list[str] = []

    def update(self, event: str, data: dict, db: Session) -> None:
        self.log.append(f"{event}: {data.get('code')}")


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[Observer]] = defaultdict(list)

    def subscribe(self, event: str, observer: Observer) -> None:
        self._subscribers[event].append(observer)

    def publish(self, event: str, data: dict, db: Session) -> None:
        for observer in self._subscribers[event]:
            observer.update(event, data, db)


def default_bus() -> EventBus:
    bus = EventBus()
    customer_events = (
        "booking.confirmed",
        "booking.pending",
        "booking.cancelled",
        "payment.success",
        "payment.pending",
        "payment.failed",
    )
    for event in customer_events:
        bus.subscribe(event, CustomerNotifier())
        bus.subscribe(event, AuditLogger())
    for event in ("booking.confirmed", "booking.pending", "booking.cancelled"):
        bus.subscribe(event, AdminNotifier())
    return bus
