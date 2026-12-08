"""Decorator Pattern: adds optional booking costs; used by the pricing preview."""
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence


class Costed(ABC):
    @abstractmethod
    def cost(self) -> float: ...

    @abstractmethod
    def items(self) -> list[tuple[str, float]]: ...


class BaseCost(Costed):
    def __init__(self, label: str, amount: float):
        self.label = label
        self.amount = amount

    def cost(self) -> float:
        return self.amount

    def items(self) -> list[tuple[str, float]]:
        return [(self.label, self.amount)]


class AddOnDecorator(Costed):
    label = "Add-on"
    price = 0.0

    def __init__(self, inner: Costed, price: float | None = None):
        self.inner = inner
        self.addon_price = self.price if price is None else price

    def cost(self) -> float:
        return self.inner.cost() + self.addon_price

    def items(self) -> list[tuple[str, float]]:
        return self.inner.items() + [(self.label, self.addon_price)]


class Projector(AddOnDecorator):
    label = "Projector"
    price = 500


class Refreshments(AddOnDecorator):
    label = "Refreshments"
    price = 800


class Whiteboard(AddOnDecorator):
    label = "Whiteboard"
    price = 300


class VideoConferencing(AddOnDecorator):
    label = "Video conferencing"
    price = 1000


ADDON_CLASSES = {
    "projector": Projector,
    "refreshments": Refreshments,
    "whiteboard": Whiteboard,
    "video_conf": VideoConferencing,
}


def decorate(
    base: Costed,
    addon_keys: Sequence[str],
    price_overrides: Mapping[str, float] | None = None,
) -> Costed:
    for key in addon_keys:
        decorator = ADDON_CLASSES.get(key)
        if decorator is None:
            raise ValueError(f"Unknown add-on: {key}")
        price = price_overrides.get(key) if price_overrides else None
        base = decorator(base, price)
    return base
