"""Reporting helpers."""
from collections import defaultdict
from decimal import Decimal


def top_customers(rows, n):
    totals = defaultdict(lambda: Decimal("0"))
    for customer, amount in rows:
        totals[customer] += Decimal(str(amount))
    ranked = sorted(totals.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    return ranked[:n]


def _field(v):
    s = str(v)
    if any(c in s for c in ',"'):
        return '"' + s.replace('"', '""') + '"'
    return s


def to_csv(rows):
    return "".join(",".join(_field(v) for v in row) + "\r\n" for row in rows)
