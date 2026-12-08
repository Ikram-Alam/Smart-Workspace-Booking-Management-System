"""Strategy Pattern: applies plan-specific discounts; used by booking price previews."""
from abc import ABC, abstractmethod


class PricingStrategy(ABC):
    name = "Base"

    @abstractmethod
    def discount(self, amount: float) -> float: ...


class BasicStrategy(PricingStrategy):
    name = "Basic"

    def discount(self, amount: float) -> float:
        return 0.0


class PremiumStrategy(PricingStrategy):
    name = "Premium"

    def discount(self, amount: float) -> float:
        return amount * 0.10


class BusinessStrategy(PricingStrategy):
    name = "Business"

    def discount(self, amount: float) -> float:
        return amount * 0.20


class StudentStrategy(PricingStrategy):
    name = "Student"

    def discount(self, amount: float) -> float:
        return amount * 0.15


STRATEGIES = {
    "basic": BasicStrategy,
    "premium": PremiumStrategy,
    "business": BusinessStrategy,
    "student": StudentStrategy,
}


class PricingContext:
    def __init__(self, strategy: PricingStrategy):
        self.strategy = strategy

    def set_strategy(self, strategy: PricingStrategy) -> None:
        self.strategy = strategy

    def apply(self, subtotal: float) -> tuple[float, float]:
        discount = round(self.strategy.discount(subtotal), 2)
        return discount, round(subtotal - discount, 2)


def strategy_for(plan) -> PricingStrategy:
    key = plan.strategy_key if plan else "basic"
    strategy = STRATEGIES.get(key)
    if strategy is None:
        raise ValueError(f"Unknown membership strategy: {key}")
    return strategy()
