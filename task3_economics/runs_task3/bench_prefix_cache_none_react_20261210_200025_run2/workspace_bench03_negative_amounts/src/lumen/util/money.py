"""Money helpers. All amounts are integer cents."""

from __future__ import annotations

from lumen.util.deprecation import deprecated


def to_cents(value: str) -> int:
    """Parses '12,50', '12.50', '1.234,56' or '-12,50 EUR' into cents.

    The last separator is the decimal separator; earlier ones separate thousands.
    """
    cleaned = value.replace("EUR", "").replace(" ", "")
    sign = -1 if cleaned.startswith("-") else 1
    if cleaned[:1] in {"-", "+"}:
        cleaned = cleaned[1:]
    decimal = max(cleaned.rfind(","), cleaned.rfind("."))
    euros, cents = (cleaned[:decimal], cleaned[decimal + 1:]) if decimal >= 0 else (cleaned, "")
    euros = euros.replace(".", "").replace(",", "")
    amount = int(euros or 0) * 100 + int((cents + "00")[:2])
    return sign * amount


def format_cents(cents: int) -> str:
    """Formats cents as '12,50' (negative amounts as '-12,50')."""
    sign = "-" if cents < 0 else ""
    absolute_cents = abs(cents)
    return f"{sign}{absolute_cents // 100},{absolute_cents % 100:02d}"


@deprecated(removed_in="4.0")
def to_cents_float(value: float) -> int:
    """Rounds a float amount to cents. Use to_cents() with a string instead."""
    return int(round(value * 100))
