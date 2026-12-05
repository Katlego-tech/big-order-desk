from dataclasses import replace
from decimal import Decimal

from big_order_desk.engine import Delivery, Status, credit_check
from conftest import make_customer


def test_worked_example_ratios(order, customer):
    result = credit_check(customer, order)
    values = {f.key: f.value for f in result.findings}
    assert values["current_ratio"] == Decimal("1.25")  # 500 / 400
    assert values["quick_ratio"] == Decimal("0.75")  # (500 - 200) / 400
    assert values["debt_to_equity"] == Decimal("2.00")  # 800 / 400
    assert values["interest_cover"] == Decimal("3.00")  # 120 / 40
    assert values["cash_conversion"] == Decimal("0.90")  # 45 / 50
    assert values["creditor_days"] == Decimal("75.0")  # 300 x 365 / 1,460
    assert values["exposure_to_cash"] == Decimal("0.15")  # 120,000 / 800,000


def test_worked_example_statuses(order, customer):
    result = credit_check(customer, order)
    statuses = {f.key: f.status for f in result.findings}
    assert statuses == {
        "tie_out": Status.OK,
        "current_ratio": Status.OK,
        "quick_ratio": Status.WATCH,
        "debt_to_equity": Status.OK,
        "interest_cover": Status.OK,
        "cash_conversion": Status.OK,
        "creditor_days": Status.WATCH,  # 45 days over terms, not more than 45
        "exposure_to_cash": Status.OK,
    }
    assert result.status is Status.WATCH
    assert result.figures_tie_out


def test_slow_payer_sets_the_expected_delay(order, customer):
    result = credit_check(customer, order)
    assert result.creditor_days == Decimal("75.0")
    assert result.expected_delay_days == 45
    # Offering 90 days is longer than they take, so no delay is expected.
    assert credit_check(customer, replace(order, payment_terms_days=90)).expected_delay_days == 0


def test_unbalanced_figures_make_the_check_unknown(order):
    result = credit_check(make_customer(total_assets=1300), order)
    assert not result.figures_tie_out
    assert result.finding("tie_out").status is Status.CONCERN
    assert result.status is Status.UNKNOWN


def test_rounding_differences_still_tie_out(order):
    assert credit_check(make_customer(total_assets=1201), order).figures_tie_out


def test_negative_equity_is_a_concern(order):
    customer = make_customer(total_liabilities=1300, equity=-100)
    result = credit_check(customer, order)
    assert result.finding("debt_to_equity").status is Status.CONCERN
    assert result.status is Status.CONCERN


def test_loss_makers(order):
    burning = make_customer(profit_after_tax=-20, cash_from_operations=-5)
    assert credit_check(burning, order).finding("cash_conversion").status is Status.CONCERN
    generating = make_customer(profit_after_tax=-20, cash_from_operations=10)
    assert credit_check(generating, order).finding("cash_conversion").status is Status.WATCH


def test_no_operating_profit_cannot_cover_interest(order):
    result = credit_check(make_customer(operating_profit=-10), order)
    assert result.finding("interest_cover").status is Status.CONCERN


def test_no_debt_means_no_interest_problem(order):
    result = credit_check(make_customer(interest_expense=0), order)
    assert result.finding("interest_cover").status is Status.OK


def test_exposure_uses_the_reporting_multiple(order):
    # Cash of 80 thousand against 120,000 owed: 1.5 times their cash.
    result = credit_check(make_customer(cash=80), order)
    assert result.finding("exposure_to_cash").value == Decimal("1.50")
    assert result.finding("exposure_to_cash").status is Status.CONCERN


def test_deposit_and_staging_reduce_exposure(order):
    customer = make_customer(cash=300)
    assert credit_check(customer, order).finding("exposure_to_cash").value == Decimal("0.40")
    staged = replace(
        order,
        deposit_pct=Decimal("0.5"),
        deliveries=(Delivery(4, 500), Delivery(10, 500)),
    )
    result = credit_check(customer, staged)
    assert result.peak_exposure == Decimal("30000")
    assert result.finding("exposure_to_cash").value == Decimal("0.10")


def test_note_warning_signs(order):
    customer = make_customer(
        going_concern_doubt=True,
        modified_audit_opinion=True,
        contingent_liabilities=60,
        sources={"going_concern_doubt": "Note 2, p. 34", "contingent_liabilities": "Note 27"},
    )
    result = credit_check(customer, order)
    assert result.finding("going_concern").status is Status.CONCERN
    assert result.finding("going_concern").source == "Note 2, p. 34"
    assert result.finding("audit_opinion").status is Status.CONCERN
    contingent = result.finding("contingent_liabilities")
    assert contingent.value == Decimal("0.15")  # 60 / 400
    assert contingent.status is Status.WATCH
    assert result.status is Status.CONCERN


def test_clean_notes_add_no_findings(order, customer):
    keys = {f.key for f in credit_check(customer, order).findings}
    assert not keys & {"going_concern", "audit_opinion", "contingent_liabilities"}
