"""Human-approved refund workflow with simulated payments only."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from .payments import PaymentRecord, PaymentStatus, SimulatedPaymentProvider


class Outcome(str, Enum):
    COMPLETED = "completed"
    AWAITING_APPROVAL = "awaiting approval"
    PAUSED_FOR_INVESTIGATION = "paused for investigation"
    FAILED = "failed"


@dataclass(frozen=True)
class RefundTicket:
    ticket_id: str
    shopper_id: str
    order_id: str
    order_total: Decimal
    requested_amount: Decimal
    reason: str


@dataclass(frozen=True)
class OrderSnapshot:
    order_id: str
    total: Decimal
    status: str


@dataclass(frozen=True)
class ReviewSummary:
    ticket: RefundTicket
    reason_category: str
    proposed_amount: Decimal
    recommendation: str
    manual_review_required: bool


@dataclass(frozen=True)
class Approval:
    reviewer_id: str
    approved: bool
    timestamp: datetime


@dataclass(frozen=True)
class RefundResult:
    ticket_id: str
    outcome: Outcome
    reviewer_id: str | None
    decision: str | None
    decision_timestamp: datetime | None
    payment_reference: str | None
    payment_status: str
    notification_status: str
    note: str


def _validate_money(value: Decimal, field_name: str) -> None:
    if not value.is_finite() or value < Decimal("0"):
        raise ValueError(f"{field_name} must be a finite, non-negative amount")


def classify_reason(reason: str) -> str:
    text = reason.casefold()
    categories = {
        "damaged_or_defective": ("damaged", "defective", "broken"),
        "not_received": ("not received", "never arrived", "missing delivery"),
        "wrong_item": ("wrong item", "incorrect item"),
        "changed_mind": ("changed my mind", "no longer want", "ordered by mistake"),
    }
    for category, phrases in categories.items():
        if any(phrase in text for phrase in phrases):
            return category
    return "other_or_uncategorized"


def prepare_review(ticket: RefundTicket, order: OrderSnapshot) -> ReviewSummary:
    """Validate the supplied order snapshot and prepare a human review summary."""
    required = {
        "ticket_id": ticket.ticket_id,
        "shopper_id": ticket.shopper_id,
        "order_id": ticket.order_id,
        "reason": ticket.reason,
    }
    missing = [name for name, value in required.items() if not value.strip()]
    if missing:
        raise ValueError("Missing required ticket field(s): " + ", ".join(missing))

    _validate_money(ticket.order_total, "ticket order_total")
    _validate_money(ticket.requested_amount, "requested_amount")
    _validate_money(order.total, "order total")

    if order.order_id != ticket.order_id:
        raise ValueError("Order snapshot ID does not match ticket order_id")
    if order.total != ticket.order_total:
        raise ValueError("Order snapshot total does not match ticket order_total")
    if order.status.casefold() not in {"paid", "fulfilled", "partially_refunded"}:
        raise ValueError(f"Order status is not refundable: {order.status}")

    over_total = ticket.requested_amount > ticket.order_total
    proposed = min(ticket.requested_amount, ticket.order_total)
    if over_total:
        recommendation = (
            "Manual review required: requested amount exceeds order total; "
            "proposed amount is capped at the order total."
        )
    else:
        recommendation = (
            "For reviewer consideration only; confirm eligibility and policy before approval."
        )

    return ReviewSummary(
        ticket=ticket,
        reason_category=classify_reason(ticket.reason),
        proposed_amount=proposed,
        recommendation=recommendation,
        manual_review_required=over_total,
    )


def finalize_ticket(
    review: ReviewSummary,
    approval: Approval | None,
    provider: SimulatedPaymentProvider,
) -> RefundResult:
    """Finalize only after explicit approval; provider behavior is simulation-only."""
    ticket = review.ticket
    key = f"refund:{ticket.ticket_id}"

    if approval is None:
        return RefundResult(
            ticket.ticket_id, Outcome.AWAITING_APPROVAL, None, None, None,
            None, "not issued", "not sent (simulation)",
            "Waiting for an explicit human decision.",
        )
    if not approval.reviewer_id.strip():
        raise ValueError("An explicit approval must identify the reviewer")
    if approval.timestamp.tzinfo is None or approval.timestamp.utcoffset() is None:
        raise ValueError("Approval timestamp must include a timezone")

    decision = "approved" if approval.approved else "rejected"
    if not approval.approved:
        return RefundResult(
            ticket.ticket_id, Outcome.FAILED, approval.reviewer_id, decision,
            approval.timestamp, None, "not issued", "not sent (simulation)",
            "Reviewer rejected the refund; no payment was issued.",
        )

    # Approval is not evidence of payment: check the ledger before issuing.
    previous = provider.lookup(key)
    if previous is not None:
        return _result_for_existing(ticket.ticket_id, approval, previous)

    payment = provider.issue_simulated(key, review.proposed_amount)
    # Verify the recorded result after the simulated provider call.
    recorded = provider.lookup(key)
    if recorded is None:
        return RefundResult(
            ticket.ticket_id, Outcome.PAUSED_FOR_INVESTIGATION, approval.reviewer_id,
            decision, approval.timestamp, None, "unknown", "not sent (simulation)",
            "No payment record found after simulated issue; investigate before retrying.",
        )
    if recorded != payment:
        return _result_for_existing(ticket.ticket_id, approval, recorded)
    return _result_for_existing(ticket.ticket_id, approval, recorded)


def _result_for_existing(
    ticket_id: str, approval: Approval, payment: PaymentRecord
) -> RefundResult:
    if payment.status is PaymentStatus.SUCCEEDED:
        return RefundResult(
            ticket_id, Outcome.COMPLETED, approval.reviewer_id, "approved",
            approval.timestamp, payment.reference, payment.status.value,
            "recorded (simulation only)",
            "Simulated payment succeeded; no real money moved.",
        )
    if payment.status is PaymentStatus.UNKNOWN:
        return RefundResult(
            ticket_id, Outcome.PAUSED_FOR_INVESTIGATION, approval.reviewer_id,
            "approved", approval.timestamp, payment.reference, payment.status.value,
            "not sent (simulation)",
            "Payment status is unknown; do not retry until investigated.",
        )
    return RefundResult(
        ticket_id, Outcome.FAILED, approval.reviewer_id, "approved",
        approval.timestamp, payment.reference, payment.status.value,
        "not sent (simulation)",
        "A prior payment attempt is recorded as failed; manual review is required.",
    )
