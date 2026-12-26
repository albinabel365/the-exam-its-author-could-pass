"""Money helpers. All amounts are Decimal."""
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN

CENT = Decimal("0.01")


def to_money(x):
    """Coerce int/str/Decimal to Decimal (floats are rejected to avoid binary noise)."""
    if isinstance(x, float):
        raise TypeError("use str or Decimal, not float")
    return x if isinstance(x, Decimal) else Decimal(str(x))


def round_money(x):
    """Round to cents, half away from zero."""
    return to_money(x).quantize(CENT, rounding=ROUND_HALF_UP)


def split_evenly(total, n):
    """Split total into n whole-cent parts summing exactly to total; extra cents go to the first parts."""
    if n <= 0:
        raise ValueError("n must be positive")
    total = round_money(total)
    cents = int((total / CENT).to_integral_value())
    sign = -1 if cents < 0 else 1
    base, extra = divmod(abs(cents), n)
    parts = []
    for i in range(n):
        c = sign * (base + (1 if i < extra else 0))
        parts.append((Decimal(c) * CENT).quantize(CENT))
    return parts


def floor_units(x):
    """Whole currency units, rounded down (used for loyalty points)."""
    return int(to_money(x).quantize(Decimal(1), rounding=ROUND_DOWN))
