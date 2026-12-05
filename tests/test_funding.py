from dataclasses import replace
from decimal import Decimal

from big_order_desk.engine import Delivery, Status, funding_check, order_cash_flows, price_floor


def test_order_cash_flows(order, costs):
    # Week 0: one-off costs. Week 2: variable costs, two weeks before delivery.
    # Week 4: contribution lost on 200 displaced units. Week 9: paid, 5 weeks after delivery.
    assert order_cash_flows(order, costs) == {0: -8000, 2: -70000, 4: -8000, 9: 120000}


def test_worked_example_curve(order, costs, cash):
    result = funding_check(order, costs, cash)
    closing = [row.closing_with_order for row in result.weeks]
    assert closing == [
        23000, 24000, -45000, -44000, -51000, -50000, -49000, -48000, -47000, 74000,
    ]  # fmt: skip
    assert result.lowest_cash == Decimal("-51000")
    assert result.lowest_cash_week == 4
    assert result.lowest_cash_without_order == Decimal("31000")
    assert result.peak_order_draw == Decimal("86000")
    assert result.shortfall_vs_buffer == Decimal("61000")
    assert result.weeks_below_buffer == 7  # weeks 2 to 8
    assert result.status is Status.CONCERN


def test_order_adds_exactly_its_contribution_by_the_end(order, costs, cash):
    last = funding_check(order, costs, cash).weeks[-1]
    contribution = price_floor(order, costs).contribution
    assert last.closing_with_order - last.closing_without_order == contribution


def test_deposit_lifts_the_low_point(order, costs, cash):
    result = funding_check(replace(order, deposit_pct=Decimal("0.5")), costs, cash)
    assert result.lowest_cash == Decimal("9000")
    assert result.lowest_cash_week == 4
    assert result.shortfall_vs_buffer == Decimal("1000")
    assert result.weeks_below_buffer == 1
    assert "for 1 week." in result.explanation
    assert result.status is Status.WATCH
    assert result.weeks[-1].closing_with_order == Decimal("74000")


def test_facility_turns_an_unfundable_order_into_a_watch(order, costs, cash):
    result = funding_check(order, costs, replace(cash, facility=Decimal("60000")))
    assert result.status is Status.WATCH
    assert "51,000.00" in result.explanation


def test_comfortable_order_is_ok(order, costs, cash):
    result = funding_check(order, costs, replace(cash, opening_cash=Decimal("150000")))
    assert result.status is Status.OK
    assert result.shortfall_vs_buffer == 0
    assert result.weeks_below_buffer == 0


def test_late_payment_extends_the_trough(order, costs, cash):
    # 30 + 45 days is 11 weeks after delivery: paid in week 15 instead of week 9.
    result = funding_check(order, costs, cash, extra_payment_delay_days=45)
    assert result.weeks[-1].week == 15
    assert result.weeks[14].closing_with_order == Decimal("-41000")
    assert result.weeks[15].closing_with_order == Decimal("80000")
    assert result.payment_delay_days == 45
    assert result.weeks_below_buffer == 13  # weeks 2 to 14, against 7 if paid on time
    assert "45 days late" in result.explanation


def test_supplier_terms_delay_the_cost(order, costs):
    flows = order_cash_flows(order, replace(costs, supplier_terms_days=30))
    assert flows[7] == -70000  # week 2 plus 5 weeks of supplier credit
    assert 2 not in flows


def test_spare_capacity_goes_to_the_earliest_deliveries(order, costs):
    staged = replace(order, deliveries=(Delivery(4, 500), Delivery(10, 500)))
    flows = order_cash_flows(staged, costs)
    # Spare capacity of 800 covers the first 500 and 300 of the second; 200 are displaced.
    assert flows[4] == 0
    assert flows[10] == -8000
    assert sum(flows.values()) == 34000


def test_horizon_covers_the_whole_baseline_forecast(order, costs, cash):
    long_forecast = replace(cash, weekly_net_cash_flow=tuple(Decimal(1000) for _ in range(20)))
    assert len(funding_check(order, costs, long_forecast).weeks) == 20
