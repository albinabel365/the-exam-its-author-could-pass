"""Copies ref/ledgerly -> public/ledgerly and plants the bugs (exact textual edits)."""
import pathlib, shutil

HERE = pathlib.Path(__file__).parent
SRC, DST = HERE / "ref" / "ledgerly", HERE / "public" / "ledgerly"

BUGS = [
 ("B01_round_half_even", "money.py",
  "    return to_money(x).quantize(CENT, rounding=ROUND_HALF_UP)",
  "    return to_money(x).quantize(CENT, rounding=ROUND_HALF_EVEN)"),
 ("B01b_import", "money.py", "from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN",
  "from decimal import Decimal, ROUND_HALF_EVEN, ROUND_DOWN"),
 ("B02_split_last", "money.py", "        c = base + (1 if i < extra else 0)", "        c = base + (1 if i >= n - extra else 0)"),
 ("B03_tier_exclusive", "catalog.py", "        if qty >= min_qty:", "        if qty > min_qty:"),
 ("B04_promo_most_expensive", "invoice.py", "        units.sort()\n", "        units.sort(reverse=True)\n"),
 ("B05_promo_per_line", "invoice.py",
  "        units = []\n        for p, q in self.lines:\n            if p.category == PROMO_CATEGORY:\n                units += [unit_price_for(p, q)] * q\n        free = len(units) // 3\n",
  "        units = []\n        free = 0\n        for p, q in self.lines:\n            if p.category == PROMO_CATEGORY:\n                units += [unit_price_for(p, q)] * q\n                free += q // 3\n"),
 ("B06_percent_additive", "invoice.py",
  "        for d in self.discounts:\n            if d.kind == \"percent\":\n                amount = amount * (Decimal(1) - d.value / Decimal(100))\n",
  "        pct = sum((d.value for d in self.discounts if d.kind == \"percent\"), Decimal(0))\n        amount = amount * (Decimal(1) - pct / Decimal(100))\n"),
 ("B07_shared_default", "invoice.py",
  "    def __init__(self, region=\"EU\", lines=None, discounts=None):",
  "    def __init__(self, region=\"EU\", lines=[], discounts=None):"),
 ("B07b", "invoice.py", "        self.lines = list(lines) if lines else []", "        self.lines = lines"),
 ("B08_prorate_exclusive", "billing.py", "    days_used = dim - start_date.day + 1", "    days_used = dim - start_date.day"),
 ("B09_idem_account", "ledger.py",
  "    def post(self, account, amount, key, ts=None):\n        if key in self._by_key:",
  "    def post(self, account, amount, key, ts=None):\n        if key in self._by_key and self._by_key[key].account == account:"),
 ("B10_refund_cap", "ledger.py", "        remaining = orig.amount - already", "        remaining = orig.amount"),
 ("B11_between_inclusive", "ledger.py", "if start <= t.ts < end)", "if start <= t.ts <= end)"),
 ("B12_expiry_off_by_one", "loyalty.py", "        return (today - lot[0]).days < EXPIRY_DAYS", "        return (today - lot[0]).days <= EXPIRY_DAYS"),
 ("B13_redeem_newest", "loyalty.py", "key=lambda l: l[0]):", "key=lambda l: l[0], reverse=True):"),
 ("B14_partial_consume", "loyalty.py",
  "        if points > self.available(today):\n            raise ValueError(\"insufficient points\")\n        for lot",
  "        for lot"),
 ("B14b", "loyalty.py",
  "            if points == 0:\n                break\n",
  "            if points == 0:\n                break\n        if points > 0:\n            raise ValueError(\"insufficient points\")\n"),
 ("B15_leap_march", "loyalty.py", "        return d.replace(year=d.year - 1, day=28)", "        return d.replace(year=d.year - 1, month=3, day=1)"),
 ("B16_tier_window_inclusive", "loyalty.py", "if start < d <= today)", "if start <= d <= today)"),
 ("B17_tie_order", "report.py", "    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))",
  "    ranked = sorted(totals.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)"),
 ("B18_csv_newline", "report.py", "    if any(c in s for c in ',\"\\n\\r'):", "    if any(c in s for c in ',\"'):"),
]

if __name__ == "__main__":
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns("__pycache__"))
    for bid, f, old, new in BUGS:
        p = DST / f
        s = p.read_text()
        assert s.count(old) == 1, (bid, s.count(old))
        p.write_text(s.replace(old, new))
    print("planted", len({b[0].split('_')[0].rstrip('b') for b in BUGS}), "bugs")
