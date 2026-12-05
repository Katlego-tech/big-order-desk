"""Inputs to the three checks, and the shared result types.

Every amount is a Decimal, and anything else (a float above all) is refused when the
object is built. Use `money.to_decimal` to parse text or whole numbers first.
All amounts are assumed to be in one currency.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from .money import weeks_from_days


class Status(StrEnum):
    OK = "ok"
    WATCH = "watch"
    CONCERN = "concern"
    UNKNOWN = "unknown"


_SEVERITY = {Status.OK: 0, Status.WATCH: 1, Status.CONCERN: 2}


def worst(statuses: Iterable[Status]) -> Status:
    """The most severe status, ignoring UNKNOWN. UNKNOWN if nothing could be graded."""
    graded = [s for s in statuses if s is not Status.UNKNOWN]
    if not graded:
        return Status.UNKNOWN
    return max(graded, key=_SEVERITY.__getitem__)


def _require_decimals(obj: object, *names: str) -> None:
    for name in names:
        value = getattr(obj, name)
        if not isinstance(value, Decimal):
            raise TypeError(
                f"{type(obj).__name__}.{name} must be a Decimal, got {type(value).__name__}"
            )


@dataclass(frozen=True)
class Finding:
    """One piece of evidence: a figure, how it was graded, and why."""

    key: str
    label: str
    value: Decimal | None
    unit: str
    status: Status
    explanation: str
    source: str = ""


@dataclass(frozen=True)
class Delivery:
    week: int
    units: int

    def __post_init__(self) -> None:
        if self.week < 0:
            raise ValueError("delivery week cannot be negative")
        if self.units <= 0:
            raise ValueError("delivery units must be positive")


@dataclass(frozen=True)
class Order:
    """The order on the table. Week 0 is the week the order is accepted."""

    customer: str
    units: int
    unit_price: Decimal
    deliveries: tuple[Delivery, ...]
    payment_terms_days: int
    deposit_pct: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        _require_decimals(self, "unit_price", "deposit_pct")
        object.__setattr__(self, "deliveries", tuple(sorted(self.deliveries, key=lambda d: d.week)))
        if self.units <= 0:
            raise ValueError("order units must be positive")
        if self.unit_price < 0:
            raise ValueError("unit price cannot be negative")
        if not 0 <= self.deposit_pct <= 1:
            raise ValueError("deposit_pct is a fraction between 0 and 1")
        if self.payment_terms_days < 0:
            raise ValueError("payment terms cannot be negative")
        if not self.deliveries:
            raise ValueError("an order needs at least one delivery")
        if sum(d.units for d in self.deliveries) != self.units:
            raise ValueError("delivery units must add up to the order units")

    @property
    def value(self) -> Decimal:
        return self.units * self.unit_price

    @property
    def deposit(self) -> Decimal:
        return self.value * self.deposit_pct

    @property
    def terms_weeks(self) -> int:
        return weeks_from_days(self.payment_terms_days)

    def invoice_amount(self, delivery: Delivery) -> Decimal:
        """What is billed on a delivery, net of the deposit already paid."""
        return delivery.units * self.unit_price * (1 - self.deposit_pct)

    def peak_credit_exposure(self) -> Decimal:
        """The most the customer owes us at any one time, if they pay on terms.

        An invoice is outstanding from its delivery week until it is paid
        `terms_weeks` later. Cash on delivery means no exposure.
        """
        terms = self.terms_weeks
        if terms == 0:
            return Decimal(0)
        last_week = self.deliveries[-1].week + terms

        def outstanding(week: int) -> Decimal:
            open_invoices = (d for d in self.deliveries if d.week <= week < d.week + terms)
            return sum((self.invoice_amount(d) for d in open_invoices), Decimal(0))

        return max(outstanding(week) for week in range(last_week + 1))


@dataclass(frozen=True)
class CostProfile:
    """What the order costs us, in relevant-costing terms.

    Only costs that change because of the order belong here. Costs already
    committed (rent, salaried staff, allocated overhead) are left out on purpose.
    """

    variable_cost_per_unit: Decimal
    incremental_fixed_costs: Decimal = Decimal(0)
    """One-off costs the order causes, such as tooling or an extra shift. Paid in week 0."""
    spare_capacity_units: int = 0
    """Units we can make without giving up existing sales."""
    displaced_contribution_per_unit: Decimal = Decimal(0)
    """Contribution lost on each regular sale the order pushes out."""
    production_lead_weeks: int = 0
    """Variable costs are incurred this many weeks before each delivery."""
    supplier_terms_days: int = 0
    """Credit our own suppliers give us, which delays the variable-cost payments."""

    def __post_init__(self) -> None:
        _require_decimals(
            self,
            "variable_cost_per_unit",
            "incremental_fixed_costs",
            "displaced_contribution_per_unit",
        )
        if (
            min(
                self.variable_cost_per_unit,
                self.incremental_fixed_costs,
                self.displaced_contribution_per_unit,
            )
            < 0
        ):
            raise ValueError("costs cannot be negative")
        if min(self.spare_capacity_units, self.production_lead_weeks, self.supplier_terms_days) < 0:
            raise ValueError("capacity, lead time and supplier terms cannot be negative")

    def displaced_units(self, order_units: int) -> int:
        return max(0, order_units - self.spare_capacity_units)


@dataclass(frozen=True)
class CashPosition:
    """Our cash before the order, and the forecast for the existing business."""

    opening_cash: Decimal
    weekly_net_cash_flow: tuple[Decimal, ...] = ()
    """Net cash flow of the existing business per week, from week 0. Beyond the
    last entry the last value is assumed to continue; empty means zero."""
    minimum_cash_buffer: Decimal = Decimal(0)
    """The cash level we do not want to go below."""
    facility: Decimal = Decimal(0)
    """Unused overdraft or credit line we could draw on."""

    def __post_init__(self) -> None:
        _require_decimals(self, "opening_cash", "minimum_cash_buffer", "facility")
        object.__setattr__(self, "weekly_net_cash_flow", tuple(self.weekly_net_cash_flow))
        if not all(isinstance(v, Decimal) for v in self.weekly_net_cash_flow):
            raise TypeError("CashPosition.weekly_net_cash_flow must hold Decimals")
        if self.minimum_cash_buffer < 0 or self.facility < 0:
            raise ValueError("buffer and facility cannot be negative")

    def baseline_flow(self, week: int) -> Decimal:
        if not self.weekly_net_cash_flow:
            return Decimal(0)
        return self.weekly_net_cash_flow[min(week, len(self.weekly_net_cash_flow) - 1)]


_CUSTOMER_AMOUNTS = (
    "current_assets",
    "inventory",
    "cash",
    "current_liabilities",
    "total_assets",
    "total_liabilities",
    "equity",
    "cost_of_sales",
    "operating_profit",
    "interest_expense",
    "profit_after_tax",
    "cash_from_operations",
    "trade_payables",
    "contingent_liabilities",
    "units_multiplier",
)


@dataclass(frozen=True)
class CustomerFinancials:
    """Figures taken from the customer's latest published annual accounts."""

    name: str
    period: str
    current_assets: Decimal
    inventory: Decimal
    cash: Decimal
    current_liabilities: Decimal
    total_assets: Decimal
    total_liabilities: Decimal
    equity: Decimal
    cost_of_sales: Decimal
    operating_profit: Decimal
    interest_expense: Decimal
    profit_after_tax: Decimal
    cash_from_operations: Decimal
    trade_payables: Decimal
    contingent_liabilities: Decimal = Decimal(0)
    going_concern_doubt: bool = False
    """The notes or audit report flag material uncertainty about going concern."""
    modified_audit_opinion: bool = False
    """The auditor's opinion is qualified, adverse or disclaimed."""
    units_multiplier: Decimal = Decimal(1)
    """What one unit in the accounts is worth, e.g. 1000 if reported in thousands."""
    sources: Mapping[str, str] = field(default_factory=dict)
    """Where each figure came from, keyed by field name, e.g. {"cash": "p. 41"}."""

    def __post_init__(self) -> None:
        _require_decimals(self, *_CUSTOMER_AMOUNTS)
        if self.units_multiplier <= 0:
            raise ValueError("units_multiplier must be positive")

    def source_for(self, *fields: str) -> str:
        refs = [self.sources[f] for f in fields if f in self.sources]
        return "; ".join(dict.fromkeys(refs))
