"""Check 3: can we fund the work until the customer pays?

Lays the order's cash flows week by week on top of the existing business and
finds the lowest point. Week 0 is the week the order is accepted.

Timing assumptions:
- The deposit arrives and one-off costs are paid in week 0.
- Variable costs for a delivery are incurred `production_lead_weeks` before it,
  and paid after our own supplier terms.
- Each delivery is invoiced on delivery and paid after the payment terms.
- Spare capacity is used by the earliest deliveries. Contribution lost on
  displaced regular sales is counted in the week of the delivery that displaces them.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .models import CashPosition, CostProfile, Order, Status
from .money import fmt, weeks_from_days


@dataclass(frozen=True)
class WeekRow:
    week: int
    baseline_flow: Decimal
    order_flow: Decimal
    closing_without_order: Decimal
    closing_with_order: Decimal


@dataclass(frozen=True)
class FundingResult:
    weeks: tuple[WeekRow, ...]
    lowest_cash: Decimal
    lowest_cash_week: int
    lowest_cash_without_order: Decimal
    peak_order_draw: Decimal
    """The most cash the order itself ties up before it starts paying back."""
    shortfall_vs_buffer: Decimal
    """How far the lowest point falls below the minimum cash buffer. Zero if it does not."""
    weeks_below_buffer: int
    """How many weeks close below the minimum cash buffer."""
    payment_delay_days: int
    status: Status
    explanation: str


def order_cash_flows(
    order: Order, costs: CostProfile, extra_payment_delay_days: int = 0
) -> dict[int, Decimal]:
    """Net cash flow caused by the order, by week."""
    if extra_payment_delay_days < 0:
        raise ValueError("payment delay cannot be negative")
    flows: defaultdict[int, Decimal] = defaultdict(Decimal)
    flows[0] += order.deposit - costs.incremental_fixed_costs

    supplier_weeks = weeks_from_days(costs.supplier_terms_days)
    receipt_weeks = weeks_from_days(order.payment_terms_days + extra_payment_delay_days)
    spare = costs.spare_capacity_units
    for delivery in order.deliveries:
        cost_week = max(0, delivery.week - costs.production_lead_weeks) + supplier_weeks
        flows[cost_week] -= delivery.units * costs.variable_cost_per_unit

        from_spare = min(spare, delivery.units)
        spare -= from_spare
        displaced = delivery.units - from_spare
        flows[delivery.week] -= displaced * costs.displaced_contribution_per_unit

        flows[delivery.week + receipt_weeks] += order.invoice_amount(delivery)
    return dict(flows)


def funding_check(
    order: Order,
    costs: CostProfile,
    cash: CashPosition,
    extra_payment_delay_days: int = 0,
) -> FundingResult:
    flows = order_cash_flows(order, costs, extra_payment_delay_days)
    horizon = max(max(flows), len(cash.weekly_net_cash_flow) - 1)

    rows = []
    without = with_order = cash.opening_cash
    cumulative_order = peak_draw = Decimal(0)
    for week in range(horizon + 1):
        baseline = cash.baseline_flow(week)
        order_flow = flows.get(week, Decimal(0))
        without += baseline
        with_order += baseline + order_flow
        cumulative_order += order_flow
        peak_draw = max(peak_draw, -cumulative_order)
        rows.append(WeekRow(week, baseline, order_flow, without, with_order))

    low = min(rows, key=lambda r: r.closing_with_order)
    lowest = low.closing_with_order
    lowest_without = min(r.closing_without_order for r in rows)
    shortfall = max(Decimal(0), cash.minimum_cash_buffer - lowest)
    weeks_below = sum(r.closing_with_order < cash.minimum_cash_buffer for r in rows)
    duration = f"{weeks_below} week" + ("" if weeks_below == 1 else "s")

    late = (
        f" if they pay {extra_payment_delay_days} days late" if extra_payment_delay_days else ""
    )
    if lowest >= cash.minimum_cash_buffer:
        status = Status.OK
        explanation = (
            f"Cash never drops below {fmt(lowest)} (week {low.week}){late}, which stays "
            f"above your buffer of {fmt(cash.minimum_cash_buffer)}."
        )
    elif lowest >= -cash.facility:
        status = Status.WATCH
        explanation = (
            f"Cash dips to {fmt(lowest)} in week {low.week}{late}, which is "
            f"{fmt(shortfall)} below your buffer of {fmt(cash.minimum_cash_buffer)}. "
            f"It stays below the buffer for {duration}."
        )
        if lowest < 0:
            explanation += f" You would draw {fmt(-lowest)} of your {fmt(cash.facility)} facility."
    else:
        status = Status.CONCERN
        gap = -cash.facility - lowest
        explanation = (
            f"Cash falls to {fmt(lowest)} in week {low.week}{late}. That is {fmt(gap)} more "
            "than your cash and facility can cover, so the order cannot be funded as it stands. "
            f"Cash stays below your buffer for {duration}."
        )

    return FundingResult(
        weeks=tuple(rows),
        lowest_cash=lowest,
        lowest_cash_week=low.week,
        lowest_cash_without_order=lowest_without,
        peak_order_draw=peak_draw,
        shortfall_vs_buffer=shortfall,
        weeks_below_buffer=weeks_below,
        payment_delay_days=extra_payment_delay_days,
        status=status,
        explanation=explanation,
    )
