"""Product catalogue and tiered pricing."""
from dataclasses import dataclass, field
from .money import to_money, round_money


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    unit_price: object
    category: str = "general"
    tiers: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "unit_price", to_money(self.unit_price))
        object.__setattr__(self, "tiers", tuple(sorted((int(q), to_money(p)) for q, p in self.tiers)))


def unit_price_for(product, qty):
    """Price of the tier with the largest min_qty <= qty (inclusive); else the base unit price."""
    price = product.unit_price
    for min_qty, p in product.tiers:
        if qty >= min_qty:
            price = p
        else:
            break
    return price


def line_total(product, qty):
    if qty < 0:
        raise ValueError("negative quantity")
    return round_money(unit_price_for(product, qty) * qty)


class Catalog:
    def __init__(self, products=None):
        self._by_sku = {}
        for p in products or []:
            self.add(p)

    def add(self, product):
        if product.sku in self._by_sku:
            raise ValueError(f"duplicate sku {product.sku}")
        self._by_sku[product.sku] = product

    def get(self, sku):
        try:
            return self._by_sku[sku]
        except KeyError:
            raise KeyError(f"unknown sku {sku}") from None

    def by_category(self, category):
        return [p for p in self._by_sku.values() if p.category == category]

    def __len__(self):
        return len(self._by_sku)
