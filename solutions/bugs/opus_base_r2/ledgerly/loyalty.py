"""Loyalty points: earning, FIFO redemption with expiry, and tier status."""
from datetime import date, timedelta
from .money import floor_units

EXPIRY_DAYS = 365
TIERS = [(1000, "gold"), (300, "silver")]


def one_year_before(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year - 1, month=2, day=28)


class Wallet:
    def __init__(self):
        self.awards = []      # list of [award_date, original_points]
        self.lots = []        # list of [award_date, remaining_points]

    def earn(self, net_amount, on):
        pts = floor_units(net_amount)
        if pts > 0:
            self.awards.append([on, pts])
            self.lots.append([on, pts])
        return pts

    def _valid(self, lot, today):
        return (today - lot[0]).days < EXPIRY_DAYS

    def available(self, today):
        return sum(l[1] for l in self.lots if self._valid(l, today))

    def redeem(self, points, today):
        if points > self.available(today):
            raise ValueError("insufficient points")
        for lot in sorted((l for l in self.lots if self._valid(l, today)), key=lambda l: l[0]):
            take = min(lot[1], points)
            lot[1] -= take
            points -= take
            if points == 0:
                break
        if points > 0:
            raise ValueError("insufficient points")

    def tier(self, today):
        start = one_year_before(today)
        total = sum(p for d, p in self.awards if start < d <= today)
        for threshold, name in TIERS:
            if total >= threshold:
                return name
        return "basic"
