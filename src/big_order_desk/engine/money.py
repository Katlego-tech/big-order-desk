"""Decimal helpers. Every amount in the engine is a Decimal, never a float."""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

Number = Decimal | int | str

CENT = Decimal("0.01")


def to_decimal(value: Number) -> Decimal:
    """Convert an int or a numeric string to Decimal. Floats are rejected.

    A float such as 0.1 carries binary rounding error into every later sum, so callers
    must pass "0.1" or Decimal("0.1") instead.
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise TypeError(
            f"expected Decimal, int or str, got {type(value).__name__}; "
            "pass amounts as strings or Decimal, not float"
        )
    return Decimal(value)


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def round_up_money(value: Decimal) -> Decimal:
    """Round up to the next cent, for a floor price that must cover its cost."""
    return value.quantize(CENT, rounding=ROUND_CEILING)


def round_to(value: Decimal, places: str = "0.01") -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def safe_div(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    """Divide, returning None when the denominator is zero."""
    if denominator == 0:
        return None
    return numerator / denominator


def weeks_from_days(days: int) -> int:
    """Whole weeks needed to cover a number of days, rounded up."""
    if days < 0:
        raise ValueError("days cannot be negative")
    return -(-days // 7)


def fmt(value: Decimal) -> str:
    """Format an amount with thousands separators and two decimals."""
    return f"{value:,.2f}"
