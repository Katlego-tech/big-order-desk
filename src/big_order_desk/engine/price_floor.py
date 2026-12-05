"""Check 1: is the price above what the order really costs us?

Relevant costing. The order is worth taking on price only if it brings in more
than the costs it adds, plus the contribution from any regular sales it displaces.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .models import CostProfile, Order, Status
from .money import fmt, round_to, round_up_money, safe_div

THIN_HEADROOM = Decimal("0.10")


@dataclass(frozen=True)
class CostLine:
    label: str
    amount: Decimal
    note: str


@dataclass(frozen=True)
class PriceFloorResult:
    lines: tuple[CostLine, ...]
    relevant_cost: Decimal
    floor_price: Decimal
    """Lowest price per unit that covers the relevant cost, rounded up to the cent."""
    revenue: Decimal
    contribution: Decimal
    headroom_pct: Decimal | None
    """How far the offered price sits above the floor, as a fraction of the floor."""
    displaced_units: int
    status: Status
    explanation: str


def price_floor(
    order: Order, costs: CostProfile, thin_headroom: Decimal = THIN_HEADROOM
) -> PriceFloorResult:
    displaced = costs.displaced_units(order.units)
    lines = [
        CostLine(
            "Variable costs",
            order.units * costs.variable_cost_per_unit,
            f"{order.units:,} units at {fmt(costs.variable_cost_per_unit)} each",
        )
    ]
    if costs.incremental_fixed_costs:
        lines.append(
            CostLine(
                "One-off costs caused by the order",
                costs.incremental_fixed_costs,
                "Costs we only incur if we accept",
            )
        )
    if displaced:
        lines.append(
            CostLine(
                "Contribution lost on displaced sales",
                displaced * costs.displaced_contribution_per_unit,
                f"{displaced:,} units beyond spare capacity of "
                f"{costs.spare_capacity_units:,}, at "
                f"{fmt(costs.displaced_contribution_per_unit)} lost each",
            )
        )

    relevant_cost = sum((line.amount for line in lines), Decimal(0))
    exact_floor = relevant_cost / order.units
    floor = round_up_money(exact_floor)
    contribution = order.value - relevant_cost
    headroom = safe_div(order.unit_price - exact_floor, exact_floor)
    if headroom is not None:
        headroom = round_to(headroom, "0.0001")

    if contribution < 0:
        status = Status.CONCERN
        explanation = (
            f"At {fmt(order.unit_price)} a unit the order loses {fmt(-contribution)}. "
            f"It needs at least {fmt(floor)} a unit to cover the costs it causes."
        )
    elif headroom is not None and headroom < thin_headroom:
        status = Status.WATCH
        explanation = (
            f"The price is only {headroom:.1%} above the floor of {fmt(floor)} a unit. "
            f"A small cost overrun would wipe out the {fmt(contribution)} contribution."
        )
    else:
        status = Status.OK
        above = f"{headroom:.1%} above" if headroom is not None else "above"
        explanation = (
            f"The price is {above} the floor of {fmt(floor)} a unit and the order "
            f"adds {fmt(contribution)} of contribution."
        )

    return PriceFloorResult(
        lines=tuple(lines),
        relevant_cost=relevant_cost,
        floor_price=floor,
        revenue=order.value,
        contribution=contribution,
        headroom_pct=headroom,
        displaced_units=displaced,
        status=status,
        explanation=explanation,
    )
