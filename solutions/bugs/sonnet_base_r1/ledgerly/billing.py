"""Subscription proration."""
import calendar
from .money import to_money, round_money


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def prorate(monthly_price, start_date):
    """Charge for start_date .. end of month, both inclusive, using the real month length."""
    dim = days_in_month(start_date.year, start_date.month)
    days_used = dim - start_date.day + 1
    return round_money(to_money(monthly_price) * days_used / dim)
