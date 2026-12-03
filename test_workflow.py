from datetime import datetime, timezone
from decimal import Decimal
import unittest

from refund_agent.payments import PaymentRecord, PaymentStatus, SimulatedPaymentProvider
from refund_agent.workflow import (
    Approval,
    OrderSnapshot,
    Outcome,
    RefundTicket,
    finalize_ticket,
    prepare_review,
)


class RefundWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.ticket = RefundTicket(
            ticket_id="T-1",
            shopper_id="S-1",
            order_id="O-1",
            order_total=Decimal("50.00"),
            requested_amount=Decimal("20.00"),
            reason="item arrived damaged",
        )
        self.order = OrderSnapshot("O-1", Decimal("50.00"), "paid")
        self.review = prepare_review(self.ticket, self.order)
        self.approval = Approval("reviewer@example.com", True, datetime.now(timezone.utc))
        self.provider = SimulatedPaymentProvider()

    def test_missing_approval_does_not_pay(self):
        result = finalize_ticket(self.review, None, self.provider)
        self.assertEqual(result.outcome, Outcome.AWAITING_APPROVAL)
        self.assertIsNone(self.provider.lookup("refund:T-1"))

    def test_approved_refund_is_simulated(self):
        result = finalize_ticket(self.review, self.approval, self.provider)
        self.assertEqual(result.outcome, Outcome.COMPLETED)
        self.assertEqual(result.payment_status, "succeeded")
        self.assertEqual(self.provider.lookup("refund:T-1").amount, Decimal("20.00"))

    def test_repeat_ticket_does_not_create_second_payment(self):
        first = finalize_ticket(self.review, self.approval, self.provider)
        second = finalize_ticket(self.review, self.approval, self.provider)
        self.assertEqual(first.payment_reference, second.payment_reference)
        self.assertEqual(self.provider.lookup("refund:T-1").reference, first.payment_reference)

    def test_unknown_prior_payment_pauses(self):
        self.provider.seed_record(PaymentRecord(
            "refund:T-1", "SIM-UNKNOWN", Decimal("20.00"), PaymentStatus.UNKNOWN
        ))
        result = finalize_ticket(self.review, self.approval, self.provider)
        self.assertEqual(result.outcome, Outcome.PAUSED_FOR_INVESTIGATION)

    def test_requested_amount_is_capped_and_flagged(self):
        oversized = RefundTicket(
            "T-2", "S-1", "O-1", Decimal("50.00"), Decimal("70.00"), "other"
        )
        review = prepare_review(oversized, self.order)
        self.assertEqual(review.proposed_amount, Decimal("50.00"))
        self.assertTrue(review.manual_review_required)

    def test_order_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            prepare_review(self.ticket, OrderSnapshot("O-other", Decimal("50.00"), "paid"))

    def test_rejection_does_not_pay(self):
        rejected = Approval("reviewer@example.com", False, datetime.now(timezone.utc))
        result = finalize_ticket(self.review, rejected, self.provider)
        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIsNone(self.provider.lookup("refund:T-1"))


if __name__ == "__main__":
    unittest.main()
