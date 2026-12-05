"""Run the three checks together, with optional levers applied to the order.

The assessment reports a status per check. It never returns an accept or
decline verdict: that decision belongs to the founder.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from .credit import CreditResult, CreditThresholds, credit_check
from .funding import FundingResult, funding_check
from .models import CashPosition, CostProfile, CustomerFinancials, Delivery, Order, Status
from .money import to_decimal
from .price_floor import PriceFloorResult, price_floor


@dataclass(frozen=True)
class Levers:
    """Changes the founder could negotiate. None leaves that term as offered."""

    unit_price: Decimal | None = None
    deposit_pct: Decimal | None = None
    payment_terms_days: int | None = None
    deliveries: tuple[Delivery, ...] | None = None


def apply_levers(order: Order, levers: Levers) -> Order:
    changes: dict[str, object] = {}
    if levers.unit_price is not None:
        changes["unit_price"] = to_decimal(levers.unit_price)
    if levers.deposit_pct is not None:
        changes["deposit_pct"] = to_decimal(levers.deposit_pct)
    if levers.payment_terms_days is not None:
        changes["payment_terms_days"] = levers.payment_terms_days
    if levers.deliveries is not None:
        changes["deliveries"] = tuple(levers.deliveries)
    return replace(order, **changes)


@dataclass(frozen=True)
class Assessment:
    order: Order
    """The order as assessed, after any levers."""
    price: PriceFloorResult
    credit: CreditResult
    funding: FundingResult
    """Funding if the customer pays on the agreed terms."""
    funding_if_paid_late: FundingResult | None
    """Funding if they pay us as slowly as they pay their own suppliers.
    None when their record suggests no delay beyond our terms."""

    @property
    def statuses(self) -> dict[str, Status]:
        statuses = {
            "price": self.price.status,
            "credit": self.credit.status,
            "funding": self.funding.status,
        }
        if self.funding_if_paid_late is not None:
            statuses["funding_if_paid_late"] = self.funding_if_paid_late.status
        return statuses


def assess(
    order: Order,
    costs: CostProfile,
    cash: CashPosition,
    customer: CustomerFinancials,
    levers: Levers | None = None,
    thresholds: CreditThresholds | None = None,
) -> Assessment:
    if levers is not None:
        order = apply_levers(order, levers)
    credit = credit_check(customer, order, thresholds)
    late = None
    if credit.figures_tie_out and credit.expected_delay_days > 0:
        late = funding_check(order, costs, cash, credit.expected_delay_days)
    return Assessment(
        order=order,
        price=price_floor(order, costs),
        credit=credit,
        funding=funding_check(order, costs, cash),
        funding_if_paid_late=late,
    )
