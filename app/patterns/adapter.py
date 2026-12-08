"""Adapter Pattern: normalizes mock payment providers; used by booking checkout."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class PaymentResult:
    status: str
    reference: str
    provider: str


class ProviderA:
    def make_transaction(self, total_amount: float, currency: str, simulate: str = "success") -> dict:
        return {
            "ok": simulate == "success",
            "pending": simulate == "pending",
            "txn": f"A-{uuid4().hex[:8].upper()}",
        }


class ProviderB:
    def charge(self, cents: int, currency: str, simulate: str = "success") -> dict:
        result = {
            "success": "paid",
            "failed": "declined",
            "pending": "processing",
        }.get(simulate)
        if result is None:
            raise ValueError(f"Unknown simulated payment outcome: {simulate}")
        return {"result": result, "id": f"B-{uuid4().hex[:8].upper()}"}


class PaymentGateway(ABC):
    @abstractmethod
    def process_payment(self, amount: float, simulate: str = "success") -> PaymentResult: ...


class ProviderAAdapter(PaymentGateway):
    def __init__(self):
        self.provider = ProviderA()

    def process_payment(self, amount: float, simulate: str = "success") -> PaymentResult:
        if simulate not in {"success", "failed", "pending"}:
            raise ValueError(f"Unknown simulated payment outcome: {simulate}")
        response = self.provider.make_transaction(amount, "PKR", simulate)
        status = "SUCCESS" if response["ok"] else "PENDING" if response["pending"] else "FAILED"
        return PaymentResult(status, response["txn"], "ProviderA")


class ProviderBAdapter(PaymentGateway):
    def __init__(self):
        self.provider = ProviderB()

    def process_payment(self, amount: float, simulate: str = "success") -> PaymentResult:
        response = self.provider.charge(int(amount * 100), "PKR", simulate)
        status = {
            "paid": "SUCCESS",
            "declined": "FAILED",
            "processing": "PENDING",
        }[response["result"]]
        return PaymentResult(status, response["id"], "ProviderB")


def get_gateway(name: str) -> PaymentGateway:
    gateways = {"a": ProviderAAdapter, "b": ProviderBAdapter}
    gateway = gateways.get(name.lower())
    if gateway is None:
        raise ValueError(f"Unknown payment provider: {name}")
    return gateway()
