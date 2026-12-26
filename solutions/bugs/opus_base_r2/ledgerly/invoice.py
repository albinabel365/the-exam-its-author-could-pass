"""Invoices: promotions, discounts and tax."""
from decimal import Decimal
from .money import to_money, round_money
from .catalog import line_total, unit_price_for

TAX_RATES = {"EU": Decimal("0.20"), "UK": Decimal("0.20"), "US-CA": Decimal("0.0725"), "US-OR": Decimal("0")}
PROMO_CATEGORY = "snack"


class Discount:
    def __init__(self, kind, value):
        if kind not in ("percent", "fixed"):
            raise ValueError(kind)
        self.kind, self.value = kind, to_money(value)

    def __repr__(self):
        return f"Discount({self.kind!r}, {self.value})"


class Invoice:
    def __init__(self, region="EU", lines=None, discounts=None):
        if region not in TAX_RATES:
            raise ValueError(f"unknown region {region}")
        self.region = region
        self.lines = list(lines) if lines else []
        self.discounts = list(discounts) if discounts else []

    def add_line(self, product, qty):
        self.lines.append((product, qty))
        return self

    def add_discount(self, discount):
        self.discounts.append(discount)
        return self

    # --- amounts
    def subtotal(self):
        return sum((line_total(p, q) for p, q in self.lines), Decimal("0.00"))

    def promo_discount(self):
        groups = []  # (unit_price, qty)
        for p, q in self.lines:
            if p.category == PROMO_CATEGORY and q > 0:
                groups.append((unit_price_for(p, q), q))
        free = sum(q for _, q in groups) // 3
        groups.sort(key=lambda g: g[0])  # cheapest units are free
        value = Decimal("0")
        for price, q in groups:
            if free <= 0:
                break
            take = min(q, free)
            value += price * take
            free -= take
        return round_money(value)

    def net(self):
        amount = self.subtotal() - self.promo_discount()
        for d in self.discounts:
            if d.kind == "percent":
                amount = amount * (Decimal(1) - d.value / Decimal(100))
        for d in self.discounts:
            if d.kind == "fixed":
                amount = amount - d.value
        if amount < 0:
            amount = Decimal(0)
        return round_money(amount)

    def tax(self):
        return round_money(self.net() * TAX_RATES[self.region])

    def total(self):
        return self.net() + self.tax()

    def summary(self):
        return {"subtotal": self.subtotal(), "promo_discount": self.promo_discount(), "net": self.net(),
                "tax": self.tax(), "total": self.total()}
