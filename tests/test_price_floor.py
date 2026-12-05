from dataclasses import replace
from decimal import Decimal

from big_order_desk.engine import CostProfile, Status, price_floor


def test_worked_example(order, costs):
    # Variable 1,000 x 70 = 70,000; one-off 8,000; displaced 200 x 40 = 8,000.
    result = price_floor(order, costs)
    assert [line.amount for line in result.lines] == [70000, 8000, 8000]
    assert result.relevant_cost == Decimal("86000")
    assert result.floor_price == Decimal("86.00")
    assert result.displaced_units == 200
    assert result.contribution == Decimal("34000")
    assert result.headroom_pct == Decimal("0.3953")  # (120 - 86) / 86
    assert result.status is Status.OK


def test_price_below_floor_is_a_concern(order, costs):
    result = price_floor(replace(order, unit_price=Decimal("80")), costs)
    assert result.contribution == Decimal("-6000")
    assert result.status is Status.CONCERN
    assert "86.00" in result.explanation


def test_thin_headroom_is_a_watch(order, costs):
    assert price_floor(replace(order, unit_price=Decimal("90")), costs).status is Status.WATCH
    # Exactly at the floor: covers its costs and adds nothing.
    at_floor = price_floor(replace(order, unit_price=Decimal("86")), costs)
    assert at_floor.contribution == 0
    assert at_floor.status is Status.WATCH


def test_no_displacement_within_spare_capacity(order, costs):
    result = price_floor(order, replace(costs, spare_capacity_units=1000))
    assert result.displaced_units == 0
    assert result.relevant_cost == Decimal("78000")
    assert len(result.lines) == 2


def test_floor_is_rounded_up_so_it_covers_the_cost(order):
    # 1,000 units cost 70,001 in total: 70.001 a unit must round up to 70.01.
    costs = CostProfile(variable_cost_per_unit=Decimal("70"), incremental_fixed_costs=Decimal("1"))
    result = price_floor(order, costs)
    assert result.floor_price == Decimal("70.01")
    assert result.floor_price * order.units >= result.relevant_cost
