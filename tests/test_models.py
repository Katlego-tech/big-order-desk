from dataclasses import replace
from decimal import Decimal

import pytest

from big_order_desk.engine import CashPosition, CostProfile, Delivery, Order, Status
from big_order_desk.engine.models import worst
from big_order_desk.engine.money import to_decimal, weeks_from_days


def test_floats_are_rejected():
    with pytest.raises(TypeError):
        to_decimal(0.1)  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError):
        CostProfile(variable_cost_per_unit=70.5)  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError):
        CostProfile(variable_cost_per_unit="70")  # pyright: ignore[reportArgumentType]


def test_text_and_whole_numbers_parse_to_decimals(order):
    assert to_decimal("120.50") == Decimal("120.50")
    assert to_decimal(120) == Decimal("120")
    assert order.value == Decimal("120000")


def test_weeks_round_up():
    assert [weeks_from_days(d) for d in (0, 1, 7, 8, 30)] == [0, 1, 1, 2, 5]


def test_deliveries_must_add_up_to_the_order():
    with pytest.raises(ValueError, match="add up"):
        Order("X", 1000, Decimal("10"), (Delivery(1, 400), Delivery(2, 500)), 30)


@pytest.mark.parametrize("deposit", ["-0.1", "1.5"])
def test_deposit_must_be_a_fraction(deposit):
    with pytest.raises(ValueError, match="deposit_pct"):
        Order("X", 10, Decimal("10"), (Delivery(1, 10),), 30, deposit_pct=Decimal(deposit))


def test_deliveries_are_sorted_by_week():
    order = Order("X", 10, Decimal("10"), (Delivery(5, 4), Delivery(2, 6)), 30)
    assert [d.week for d in order.deliveries] == [2, 5]


def test_peak_exposure_single_delivery(order):
    assert order.peak_credit_exposure() == Decimal("120000")
    assert replace(order, deposit_pct=Decimal("0.5")).peak_credit_exposure() == Decimal("60000")


def test_peak_exposure_is_lower_when_invoices_do_not_overlap(order):
    # 30 days is 5 weeks: the week-4 invoice is paid in week 9, before the week-10 delivery.
    staged = replace(order, deliveries=(Delivery(4, 500), Delivery(10, 500)))
    assert staged.peak_credit_exposure() == Decimal("60000")
    overlapping = replace(order, deliveries=(Delivery(4, 500), Delivery(8, 500)))
    assert overlapping.peak_credit_exposure() == Decimal("120000")


def test_cash_on_delivery_has_no_exposure(order):
    assert replace(order, payment_terms_days=0).peak_credit_exposure() == 0


def test_baseline_carries_the_last_week_forward():
    cash = CashPosition(Decimal("0"), weekly_net_cash_flow=(Decimal("100"), Decimal("200")))
    assert [cash.baseline_flow(w) for w in (0, 1, 2, 9)] == [100, 200, 200, 200]
    assert CashPosition(Decimal("0")).baseline_flow(3) == 0


def test_worst_ignores_unknown():
    assert worst([Status.OK, Status.UNKNOWN, Status.WATCH]) is Status.WATCH
    assert worst([Status.OK, Status.CONCERN, Status.WATCH]) is Status.CONCERN
    assert worst([Status.UNKNOWN]) is Status.UNKNOWN
