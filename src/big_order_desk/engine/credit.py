"""Check 2: can this customer pay?

Reads the customer's published accounts for liquidity, debt load, cash generation,
how slowly they pay their own suppliers, and warning signs from the notes.

The thresholds are common rules of thumb, not standards. They vary by industry.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from .models import CustomerFinancials, Finding, Order, Status, worst
from .money import fmt, round_to, safe_div


@dataclass(frozen=True)
class CreditThresholds:
    tie_out_tolerance: Decimal = Decimal(2)
    """Largest gap allowed between assets and liabilities plus equity, in report units."""
    current_ratio_watch: Decimal = Decimal("1.2")
    current_ratio_concern: Decimal = Decimal("1.0")
    quick_ratio_watch: Decimal = Decimal("0.8")
    quick_ratio_concern: Decimal = Decimal("0.5")
    debt_to_equity_watch: Decimal = Decimal("2.0")
    debt_to_equity_concern: Decimal = Decimal("4.0")
    interest_cover_watch: Decimal = Decimal("3.0")
    interest_cover_concern: Decimal = Decimal("1.5")
    cash_conversion_watch: Decimal = Decimal("0.8")
    cash_conversion_concern: Decimal = Decimal("0.5")
    days_over_terms_watch: Decimal = Decimal(15)
    days_over_terms_concern: Decimal = Decimal(45)
    exposure_to_cash_watch: Decimal = Decimal("0.25")
    exposure_to_cash_concern: Decimal = Decimal("0.50")
    contingent_to_equity_watch: Decimal = Decimal("0.10")
    contingent_to_equity_concern: Decimal = Decimal("0.25")


@dataclass(frozen=True)
class CreditResult:
    findings: tuple[Finding, ...]
    figures_tie_out: bool
    creditor_days: Decimal | None
    """How long the customer takes to pay its own suppliers."""
    expected_delay_days: int
    """Days beyond our terms we should expect to wait, judged by their creditor days."""
    peak_exposure: Decimal
    status: Status
    explanation: str

    def finding(self, key: str) -> Finding:
        return next(f for f in self.findings if f.key == key)


def _higher_is_better(value: Decimal, watch: Decimal, concern: Decimal) -> Status:
    if value < concern:
        return Status.CONCERN
    if value < watch:
        return Status.WATCH
    return Status.OK


def _lower_is_better(value: Decimal, watch: Decimal, concern: Decimal) -> Status:
    if value > concern:
        return Status.CONCERN
    if value > watch:
        return Status.WATCH
    return Status.OK


def _tie_out(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    gap = c.total_assets - (c.total_liabilities + c.equity)
    ok = abs(gap) <= t.tie_out_tolerance
    return Finding(
        key="tie_out",
        label="Balance sheet balances",
        value=gap,
        unit="report units",
        status=Status.OK if ok else Status.CONCERN,
        explanation=(
            "Total assets equal liabilities plus equity."
            if ok
            else f"Total assets differ from liabilities plus equity by {fmt(gap)}. "
            "The figures were probably read wrongly, so the other findings cannot be relied on."
        ),
        source=c.source_for("total_assets", "total_liabilities", "equity"),
    )


def _current_ratio(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    raw = safe_div(c.current_assets, c.current_liabilities)
    source = c.source_for("current_assets", "current_liabilities")
    if raw is None:
        return Finding(
            "current_ratio",
            "Current ratio",
            None,
            "x",
            Status.UNKNOWN,
            "No current liabilities reported, so the ratio cannot be computed.",
            source,
        )
    value = round_to(raw)
    return Finding(
        "current_ratio",
        "Current ratio",
        value,
        "x",
        _higher_is_better(value, t.current_ratio_watch, t.current_ratio_concern),
        f"They hold {value} of short-term assets for every 1 of short-term debts.",
        source,
    )


def _quick_ratio(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    raw = safe_div(c.current_assets - c.inventory, c.current_liabilities)
    source = c.source_for("current_assets", "inventory", "current_liabilities")
    if raw is None:
        return Finding(
            "quick_ratio",
            "Quick ratio",
            None,
            "x",
            Status.UNKNOWN,
            "No current liabilities reported, so the ratio cannot be computed.",
            source,
        )
    value = round_to(raw)
    return Finding(
        "quick_ratio",
        "Quick ratio",
        value,
        "x",
        _higher_is_better(value, t.quick_ratio_watch, t.quick_ratio_concern),
        f"Leaving out stock, they hold {value} of short-term assets for every 1 of "
        "short-term debts.",
        source,
    )


def _debt_to_equity(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    source = c.source_for("total_liabilities", "equity")
    if c.equity <= 0:
        return Finding(
            "debt_to_equity",
            "Debt to equity",
            None,
            "x",
            Status.CONCERN,
            "Equity is zero or negative: they owe more than they own.",
            source,
        )
    value = round_to(c.total_liabilities / c.equity)
    return Finding(
        "debt_to_equity",
        "Debt to equity",
        value,
        "x",
        _lower_is_better(value, t.debt_to_equity_watch, t.debt_to_equity_concern),
        f"They owe {value} for every 1 of owners' funds.",
        source,
    )


def _interest_cover(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    source = c.source_for("operating_profit", "interest_expense")
    if c.interest_expense <= 0:
        return Finding(
            "interest_cover",
            "Interest cover",
            None,
            "x",
            Status.OK,
            "No interest expense reported.",
            source,
        )
    if c.operating_profit <= 0:
        return Finding(
            "interest_cover",
            "Interest cover",
            None,
            "x",
            Status.CONCERN,
            "They made no operating profit, so nothing covers their interest bill.",
            source,
        )
    value = round_to(c.operating_profit / c.interest_expense)
    return Finding(
        "interest_cover",
        "Interest cover",
        value,
        "x",
        _higher_is_better(value, t.interest_cover_watch, t.interest_cover_concern),
        f"Operating profit covers their interest bill {value} times.",
        source,
    )


def _cash_conversion(c: CustomerFinancials, t: CreditThresholds) -> Finding:
    source = c.source_for("cash_from_operations", "profit_after_tax")
    if c.profit_after_tax <= 0:
        generating = c.cash_from_operations > 0
        return Finding(
            "cash_conversion",
            "Cash generated against profit",
            None,
            "x",
            Status.WATCH if generating else Status.CONCERN,
            "They made a loss but still generated cash from operations."
            if generating
            else "They made a loss and operations consumed cash.",
            source,
        )
    value = round_to(c.cash_from_operations / c.profit_after_tax)
    return Finding(
        "cash_conversion",
        "Cash generated against profit",
        value,
        "x",
        _higher_is_better(value, t.cash_conversion_watch, t.cash_conversion_concern),
        f"For every 1 of reported profit, operations produced {value} of cash.",
        source,
    )


def _creditor_days(
    c: CustomerFinancials, order: Order, t: CreditThresholds
) -> tuple[Finding, Decimal | None, int]:
    source = c.source_for("trade_payables", "cost_of_sales")
    if c.cost_of_sales <= 0:
        finding = Finding(
            "creditor_days",
            "Days they take to pay suppliers",
            None,
            "days",
            Status.UNKNOWN,
            "No cost of sales reported, so creditor days cannot be computed.",
            source,
        )
        return finding, None, 0
    days = round_to(c.trade_payables * 365 / c.cost_of_sales, "0.1")
    over = days - order.payment_terms_days
    finding = Finding(
        "creditor_days",
        "Days they take to pay suppliers",
        days,
        "days",
        _lower_is_better(over, t.days_over_terms_watch, t.days_over_terms_concern),
        f"They take about {days} days to pay their own suppliers. "
        f"You are offering {order.payment_terms_days}.",
        source,
    )
    return finding, days, max(0, math.ceil(over))


def _exposure(c: CustomerFinancials, exposure: Decimal, t: CreditThresholds) -> Finding:
    source = c.source_for("cash")
    label = "Amount owed to you against their cash"
    if exposure == 0:
        return Finding(
            "exposure_to_cash",
            label,
            Decimal(0),
            "x",
            Status.OK,
            "Nothing is ever owed to you on credit under these terms.",
            source,
        )
    their_cash = c.cash * c.units_multiplier
    if their_cash <= 0:
        return Finding(
            "exposure_to_cash",
            label,
            None,
            "x",
            Status.CONCERN,
            f"They report no cash, and would owe you up to {fmt(exposure)}.",
            source,
        )
    value = round_to(exposure / their_cash)
    return Finding(
        "exposure_to_cash",
        label,
        value,
        "x",
        _lower_is_better(value, t.exposure_to_cash_watch, t.exposure_to_cash_concern),
        f"At the peak they would owe you {fmt(exposure)}, which is {value:.0%} of the "
        f"{fmt(their_cash)} cash they hold.",
        source,
    )


def _notes(c: CustomerFinancials, t: CreditThresholds) -> list[Finding]:
    findings = []
    if c.going_concern_doubt:
        findings.append(
            Finding(
                "going_concern",
                "Going-concern doubt",
                None,
                "",
                Status.CONCERN,
                "Their accounts flag material uncertainty about whether they can keep trading.",
                c.source_for("going_concern_doubt"),
            )
        )
    if c.modified_audit_opinion:
        findings.append(
            Finding(
                "audit_opinion",
                "Audit opinion",
                None,
                "",
                Status.CONCERN,
                "Their auditor did not give a clean opinion on these accounts.",
                c.source_for("modified_audit_opinion"),
            )
        )
    if c.contingent_liabilities > 0:
        source = c.source_for("contingent_liabilities", "equity")
        if c.equity <= 0:
            findings.append(
                Finding(
                    "contingent_liabilities",
                    "Contingent liabilities",
                    None,
                    "x",
                    Status.CONCERN,
                    f"They disclose {fmt(c.contingent_liabilities)} of possible liabilities "
                    "and have no equity to absorb them.",
                    source,
                )
            )
        else:
            value = round_to(c.contingent_liabilities / c.equity)
            findings.append(
                Finding(
                    "contingent_liabilities",
                    "Contingent liabilities",
                    value,
                    "x",
                    _lower_is_better(
                        value, t.contingent_to_equity_watch, t.contingent_to_equity_concern
                    ),
                    f"They disclose possible liabilities worth {value:.0%} of their equity "
                    "that are not on the balance sheet.",
                    source,
                )
            )
    return findings


def credit_check(
    customer: CustomerFinancials,
    order: Order,
    thresholds: CreditThresholds | None = None,
) -> CreditResult:
    t = thresholds or CreditThresholds()
    exposure = order.peak_credit_exposure()
    tie_out = _tie_out(customer, t)
    creditor_finding, creditor_days, delay = _creditor_days(customer, order, t)
    findings = (
        tie_out,
        _current_ratio(customer, t),
        _quick_ratio(customer, t),
        _debt_to_equity(customer, t),
        _interest_cover(customer, t),
        _cash_conversion(customer, t),
        creditor_finding,
        _exposure(customer, exposure, t),
        *_notes(customer, t),
    )

    ties = tie_out.status is Status.OK
    if not ties:
        status = Status.UNKNOWN
        explanation = (
            "The balance sheet figures do not add up, so this check cannot be trusted. "
            "Re-read the figures from the report before relying on it."
        )
    else:
        status = worst(f.status for f in findings)
        concerns = [f.label for f in findings if f.status is Status.CONCERN]
        watches = [f.label for f in findings if f.status is Status.WATCH]
        if concerns:
            explanation = "Serious warning signs: " + ", ".join(concerns) + "."
        elif watches:
            explanation = "Worth a closer look: " + ", ".join(watches) + "."
        else:
            explanation = "No warning signs in the figures checked."

    return CreditResult(
        findings=findings,
        figures_tie_out=ties,
        creditor_days=creditor_days,
        expected_delay_days=delay,
        peak_exposure=exposure,
        status=status,
        explanation=explanation,
    )
