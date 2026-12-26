"""Append-only ledger with idempotency keys and capped refunds."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from .money import to_money, round_money


@dataclass(frozen=True)
class Txn:
    key: str
    account: str
    amount: Decimal
    ts: datetime
    refund_of: str = None


class Ledger:
    def __init__(self, clock=None):
        self._txns = []
        self._by_key = {}
        self._refunded = {}
        self._clock = clock or datetime.now

    def post(self, account, amount, key, ts=None):
        if key in self._by_key and self._by_key[key].account == account:
            return self._by_key[key]
        t = Txn(key, account, round_money(to_money(amount)), ts or self._clock())
        self._txns.append(t)
        self._by_key[key] = t
        return t

    def balance(self, account):
        return sum((t.amount for t in self._txns if t.account == account), Decimal("0.00"))

    def refund(self, original_key, amount, key, ts=None):
        if key in self._by_key:
            return self._by_key[key]
        orig = self._by_key[original_key]
        already = self._refunded.get(original_key, Decimal("0.00"))
        remaining = orig.amount
        amt = min(round_money(to_money(amount)), remaining)
        if amt <= 0:
            raise ValueError("nothing left to refund")
        t = Txn(key, orig.account, -amt, ts or self._clock(), refund_of=original_key)
        self._txns.append(t)
        self._by_key[key] = t
        self._refunded[original_key] = already + amt
        return t

    def transactions_between(self, start, end):
        return sorted((t for t in self._txns if start <= t.ts <= end), key=lambda t: t.ts)
