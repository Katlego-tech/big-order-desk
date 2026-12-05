"""One worked example shared by the tests. The expected figures are computed by hand.

The order: 1,000 units at 120 each, all delivered in week 4, paid 30 days later.
"""

from decimal import Decimal as D
from typing import Any

import pytest

from big_order_desk.engine import (
    CashPosition,
    CostProfile,
    CustomerFinancials,
    Delivery,
    Order,
)


@pytest.fixture
def order():
    return Order(
        customer="Acme Retail",
        units=1000,
        unit_price=D("120"),
        deliveries=(Delivery(week=4, units=1000),),
        payment_terms_days=30,
    )


@pytest.fixture
def costs():
    return CostProfile(
        variable_cost_per_unit=D("70"),
        incremental_fixed_costs=D("8000"),
        spare_capacity_units=800,
        displaced_contribution_per_unit=D("40"),
        production_lead_weeks=2,
    )


@pytest.fixture
def cash():
    return CashPosition(
        opening_cash=D("30000"),
        weekly_net_cash_flow=(D("1000"),),
        minimum_cash_buffer=D("10000"),
    )


def make_customer(**overrides: Any) -> CustomerFinancials:
    """A customer reporting in thousands. Balanced: 1,200 = 800 + 400."""
    figures: dict[str, Any] = dict(
        name="Acme Retail",
        period="FY2025",
        current_assets=500,
        inventory=200,
        cash=800,
        current_liabilities=400,
        total_assets=1200,
        total_liabilities=800,
        equity=400,
        cost_of_sales=1460,
        operating_profit=120,
        interest_expense=40,
        profit_after_tax=50,
        cash_from_operations=45,
        trade_payables=300,
        units_multiplier=1000,
    )
    figures.update(overrides)
    # Whole numbers are written plainly above and turned into Decimals here.
    amounts: dict[str, Any] = {
        key: D(value) if isinstance(value, int) and not isinstance(value, bool) else value
        for key, value in figures.items()
    }
    return CustomerFinancials(**amounts)


@pytest.fixture
def customer():
    return make_customer()
