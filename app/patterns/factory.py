"""Factory Pattern: creates the right Booking object for a workspace type.

Problem: Each workspace type has different minimum durations and cost rules.
Used by booking validation and the Phase 2 availability flow.
"""
from abc import ABC, abstractmethod
from datetime import datetime


class BaseBooking(ABC):
    booking_type: str
    requires_approval = False
    min_hours = 1

    def __init__(self, user_id, workspace, start: datetime, end: datetime):
        self.user_id = user_id
        self.workspace = workspace
        self.start = start
        self.end = end

    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600

    def validate(self) -> None:
        if self.end <= self.start:
            raise ValueError("End time must be after start time")
        if self.hours() < self.min_hours:
            raise ValueError(f"Minimum booking is {self.min_hours} hour(s)")

    @abstractmethod
    def base_cost(self) -> float:
        ...

    @property
    def initial_status(self) -> str:
        return "PENDING_APPROVAL" if self.requires_approval else "CONFIRMED"


class DeskBooking(BaseBooking):
    booking_type = "desk"

    def base_cost(self) -> float:
        return round(self.hours() * self.workspace.price, 2)


class RoomBooking(BaseBooking):
    booking_type = "meeting_room"

    def base_cost(self) -> float:
        return round(self.hours() * self.workspace.price, 2)


class OfficeBooking(BaseBooking):
    booking_type = "private_office"
    min_hours = 8

    def base_cost(self) -> float:
        days = max(1, round(self.hours() / 24))
        return round(days * self.workspace.price, 2)


class HallBooking(BaseBooking):
    booking_type = "conference_hall"
    requires_approval = True
    min_hours = 2

    def base_cost(self) -> float:
        return round(self.hours() * self.workspace.price, 2)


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
