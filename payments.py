"""In-memory simulated payment provider. This module never moves real money."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class PaymentStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PaymentRecord:
    idempotency_key: str
    reference: str
    amount: Decimal
    status: PaymentStatus


class SimulatedPaymentProvider:
    """A tiny in-memory ledger suitable only for demos and tests."""

    def __init__(self) -> None:
        self._payments: dict[str, PaymentRecord] = {}
        self._counter = 0

    def lookup(self, idempotency_key: str) -> PaymentRecord | None:
        return self._payments.get(idempotency_key)

    def seed_record(self, record: PaymentRecord) -> None:
        """Seed a prior payment result, e.g. to test replay/unknown-state handling."""
        self._payments[record.idempotency_key] = record

    def issue_simulated(self, idempotency_key: str, amount: Decimal) -> PaymentRecord:
        """Return the existing result for a key, or create a simulated success."""
        previous = self.lookup(idempotency_key)
        if previous is not None:
            return previous

        self._counter += 1
        record = PaymentRecord(
            idempotency_key=idempotency_key,
            reference=f"SIM-{self._counter:06d}",
            amount=amount,
            status=PaymentStatus.SUCCEEDED,
        )
        self._payments[idempotency_key] = record
        return record
