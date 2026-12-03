# Simulated Refund Agent

A small, local Python starter project demonstrating a refund-review workflow. This is **not the internal source code of Fleet or its agent**, and it does not connect to a payment processor, order system, or notification service. All payment and notification behavior is simulated in memory.

## Safety behavior

- A ticket is not paid until an explicit reviewer approval is supplied.
- The proposed refund is capped at the order total. Requests above the total are flagged for manual review.
- Order details must match a supplied order snapshot with a refundable status.
- A stable `refund:{ticket_id}` idempotency key is used.
- Existing successful payments are not issued again; unknown payment states pause the ticket.
- No real money movement or shopper communication occurs.

The example leaves business eligibility and policy decisions to the human reviewer. Adapt and test the policy before using this as anything beyond a demo.

## Run the tests

Requires Python 3.11+. The project has no runtime third-party dependencies. From the project root, install it in editable mode and run the tests:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Tiny usage example

```python
from decimal import Decimal
from datetime import datetime, timezone

from refund_agent.payments import SimulatedPaymentProvider
from refund_agent.workflow import (
    Approval, OrderSnapshot, RefundTicket, finalize_ticket, prepare_review,
)

ticket = RefundTicket(
    ticket_id="T-100", shopper_id="S-20", order_id="O-30",
    order_total=Decimal("49.99"), requested_amount=Decimal("20.00"),
    reason="item arrived damaged",
)
order = OrderSnapshot(order_id="O-30", total=Decimal("49.99"), status="paid")
review = prepare_review(ticket, order)
print(review)  # Present this information to a human reviewer.

# Only construct/pass an approval after receiving it explicitly.
approval = Approval(
    reviewer_id="reviewer@example.com", approved=True,
    timestamp=datetime.now(timezone.utc),
)
result = finalize_ticket(review, approval, SimulatedPaymentProvider())
print(result)
```

## Publish to GitHub

From this folder, create an empty GitHub repository, then run:

```bash
git init
git add README.md pyproject.toml src tests
git commit -m "Add simulated refund agent starter"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/refund-agent.git
git push -u origin main
```

Never commit credentials, access tokens, or customer data.
