"""Money handling for AI Lead Qualifier.

All money is kept in integer minor units (cents / paisa) so budgets and
comparisons never drift on floating point. A budget is a small immutable
value: an amount in minor units plus an ISO currency code.

Supported currencies: USD, PKR, GBP, EUR, INR, AED — the currencies
freelancers in Hasnaat's audience actually quote in.
"""

from __future__ import annotations

import re

# Minor units per major unit, e.g. 100 cents in a dollar, 100 paisa in a rupee.
MINOR_PER_MAJOR = {
    "USD": 100,
    "PKR": 100,
    "GBP": 100,
    "EUR": 100,
    "INR": 100,
    "AED": 100,
}

# Symbol / code spellings that map to a currency. Checked in order, so the
# longer multi-word spellings are matched before the short ones.
CURRENCY_MARKERS = [
    (r"\$", "USD"),
    (r"Rs\.?", "PKR"),
    (r"PKR", "PKR"),
    (r"£", "GBP"),
    (r"GBP", "GBP"),
    (r"€", "EUR"),
    (r"EUR", "EUR"),
    (r"₹", "INR"),
    (r"INR", "INR"),
    (r"AED", "AED"),
    (r"USD", "USD"),
]

# Currency symbols used when formatting an amount for display.
SYMBOLS = {
    "USD": "$",
    "PKR": "Rs. ",
    "GBP": "£",
    "EUR": "€",
    "INR": "₹",
    "AED": "AED ",
}

# Rough conversion to USD, only used to compare budgets quoted in different
# currencies against a profile minimum. Approximate, documented as such.
TO_USD = {
    "USD": 1.0,
    "PKR": 0.0036,
    "GBP": 1.27,
    "EUR": 1.08,
    "INR": 0.012,
    "AED": 0.27,
}


class Money:
    """An amount of money in integer minor units plus a currency code."""

    __slots__ = ("minor", "currency")

    def __init__(self, minor: int, currency: str = "USD"):
        if minor < 0:
            raise ValueError("Money cannot be negative")
        currency = currency.upper()
        if currency not in MINOR_PER_MAJOR:
            raise ValueError("Unsupported currency: %s" % currency)
        self.minor = int(minor)
        self.currency = currency

    @classmethod
    def from_major(cls, major, currency: str = "USD") -> "Money":
        """Build from a whole-unit amount, e.g. 500 -> $500.00."""
        minor_per = MINOR_PER_MAJOR[currency.upper()]
        return cls(int(round(float(major) * minor_per)), currency)

    @property
    def major(self) -> float:
        return self.minor / MINOR_PER_MAJOR[self.currency]

    def to_usd_minor(self) -> int:
        """Approximate value in US cents, for cross-currency comparison."""
        rate = TO_USD[self.currency]
        return int(round(self.major * rate * 100))

    def __eq__(self, other):
        return (
            isinstance(other, Money)
            and self.minor == other.minor
            and self.currency == other.currency
        )

    def __repr__(self):  # pragma: no cover - debugging helper
        return "Money(%d, %r)" % (self.minor, self.currency)

    def __str__(self):
        return format_money(self)


def format_money(money: Money) -> str:
    """Format for display, e.g. $500.00 or Rs. 50,000.00."""
    symbol = SYMBOLS.get(money.currency, money.currency + " ")
    major = money.minor / MINOR_PER_MAJOR[money.currency]
    return "%s%s" % (symbol, format(major, ",.2f"))


# A currency marker followed (or preceded) by an amount. Two shapes:
#   "$500", "Rs. 50,000", "£1,200", "500 USD", "2k AED"
# The k/m suffix must sit directly on the number ("$2k"), never across a
# space — otherwise a sentence like "$100. My email..." would read the
# "M" of "My" as "millions".
_MONEY_RE = re.compile(
    r"(?:(?P<sym>\$|Rs\.?|£|€|₹|AED|USD|GBP|EUR|INR|PKR)\s*"
    r"(?P<amt1>\d[\d,]*\.?\d*)(?P<suf1>[kKmM])?\b)"
    r"|(?:(?P<amt2>\d[\d,]*\.?\d*)(?P<suf2>[kKmM])?\s*"
    r"(?P<code>USD|GBP|EUR|INR|PKR|AED))",
    re.IGNORECASE,
)


def _amount_to_minor(amount_text: str, suffix: str | None, currency: str) -> int:
    """Convert a matched amount string to minor units."""
    value = float(amount_text.replace(",", ""))
    if suffix:
        value *= 1000 if suffix.lower() == "k" else 1_000_000
    return int(round(value * MINOR_PER_MAJOR[currency]))


def parse_money(text: str):
    """Find the first money amount in *text*.

    Returns a Money object, or None when no amount is present. Amounts that
    look like years (e.g. 2026) or bare small numbers with no currency marker
    are ignored — a budget must carry a currency sign or code.
    """
    if not text:
        return None
    match = _MONEY_RE.search(text)
    if not match:
        return None
    if match.group("sym"):
        symbol = match.group("sym")
        currency = next(
            code for pattern, code in CURRENCY_MARKERS
            if re.fullmatch(pattern, symbol, re.IGNORECASE)
        )
        minor = _amount_to_minor(match.group("amt1"), match.group("suf1"), currency)
    else:
        currency = match.group("code").upper()
        minor = _amount_to_minor(match.group("amt2"), match.group("suf2"), currency)
    return Money(minor, currency)


def parse_money_range(text: str):
    """Find a budget range in *text*, e.g. "$500-1000" or "between $500 and $1000".

    Returns (low, high) as Money objects, or None when no range is present.
    The range is only accepted when both ends share one currency.
    """
    if not text:
        return None
    range_re = re.compile(
        r"(?P<sym>\$|Rs\.?|£|€|₹|AED|USD|GBP|EUR|INR|PKR)\s*"
        r"(?P<lo>\d[\d,]*\.?\d*)(?P<suflo>[kKmM])?\s*"
        r"(?:-|–|—|to|and)\s*"
        r"(?:(?P<sym2>\$|Rs\.?|£|€|₹|AED|USD|GBP|EUR|INR|PKR)\s*)?"
        r"(?P<hi>\d[\d,]*\.?\d*)(?P<sufhi>[kKmM])?",
        re.IGNORECASE,
    )
    match = range_re.search(text)
    if not match:
        return None
    symbol = match.group("sym")
    currency = next(
        code for pattern, code in CURRENCY_MARKERS
        if re.fullmatch(pattern, symbol, re.IGNORECASE)
    )
    low = Money(_amount_to_minor(match.group("lo"), match.group("suflo"), currency), currency)
    high = Money(_amount_to_minor(match.group("hi"), match.group("sufhi"), currency), currency)
    if high.minor < low.minor:
        low, high = high, low
    return low, high


def parse_all_money(text: str):
    """Return every money amount found in *text*, in order."""
    found = []
    for match in _MONEY_RE.finditer(text or ""):
        money = parse_money(match.group(0))
        if money is not None:
            found.append(money)
    return found
