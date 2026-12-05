from decimal import Decimal

from big_order_desk.engine import Delivery, Levers, Status, apply_levers, assess
from conftest import make_customer


def test_assessment_as_offered(order, costs, cash, customer):
    result = assess(order, costs, cash, customer)
    assert result.statuses == {
        "price": Status.OK,
        "credit": Status.WATCH,
        "funding": Status.CONCERN,
        "funding_if_paid_late": Status.CONCERN,
    }
    # They pay suppliers in 75 days against our 30, so the late case assumes 45 more.
    assert result.funding_if_paid_late is not None
    assert result.funding_if_paid_late.payment_delay_days == 45


def test_levers_change_the_order_and_the_outcome(order, costs, cash, customer):
    levers = Levers(deposit_pct=Decimal("0.5"), payment_terms_days=75)
    result = assess(order, costs, cash, customer, levers)
    assert result.order.deposit_pct == Decimal("0.5")
    assert result.order.payment_terms_days == 75
    assert result.funding.status is Status.WATCH
    assert result.funding.lowest_cash == Decimal("9000")
    # Terms now match how they actually pay, so there is no separate late case.
    assert result.funding_if_paid_late is None
    assert "funding_if_paid_late" not in result.statuses


def test_apply_levers_leaves_untouched_terms_alone(order):
    changed = apply_levers(order, Levers(unit_price=Decimal("130")))
    assert changed.unit_price == Decimal("130")
    assert changed.payment_terms_days == order.payment_terms_days
    assert changed.deliveries == order.deliveries
    assert order.unit_price == Decimal("120")


def test_staged_delivery_lever_is_validated(order):
    staged = apply_levers(order, Levers(deliveries=(Delivery(4, 500), Delivery(10, 500))))
    assert len(staged.deliveries) == 2


def test_no_late_case_when_the_figures_do_not_tie_out(order, costs, cash):
    result = assess(order, costs, cash, make_customer(total_assets=1300))
    assert result.credit.status is Status.UNKNOWN
    assert result.funding_if_paid_late is None
