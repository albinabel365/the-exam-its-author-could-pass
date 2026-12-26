"""Hidden grader for the bug-hunt task. usage: python hidden_tests.py <dir containing ledgerly/>
Category 'bug': one targeted test per planted bug. Category 'regression': behaviour that was already correct."""
import sys, json, importlib, traceback
from decimal import Decimal as D
from datetime import date, datetime, timedelta


def tests(L):
    money, catalog, invoice, billing, ledger, loyalty, report = (
        L.money, L.catalog, L.invoice, L.billing, L.ledger, L.loyalty, L.report)
    P = catalog.Product
    chips = P("c1", "Chips", "2.00", "snack"); nuts = P("n1", "Nuts", "3.50", "snack")
    bar = P("b1", "Bar", "1.20", "snack"); pen = P("p1", "Pen", "5.00", "office")
    bulk = P("k1", "Bolt", "5.00", "hardware", tiers=[(10, "4.50"), (100, "4.00")])
    T = {}
    # ---------------- bug-targeted
    T[("bug", "B01_round_half_up")] = lambda: money.round_money(D("2.665")) == D("2.67") and money.round_money(D("-0.125")) == D("-0.13")
    T[("bug", "B02_split_first")] = lambda: money.split_evenly(D("10.00"), 3) == [D("3.34"), D("3.33"), D("3.33")] and money.split_evenly(D("0.05"), 3) == [D("0.02"), D("0.02"), D("0.01")]
    T[("bug", "B03_tier_inclusive")] = lambda: catalog.line_total(bulk, 100) == D("400.00") and catalog.line_total(bulk, 10) == D("45.00")
    def b04():
        inv = invoice.Invoice("US-OR", lines=[(chips, 3), (nuts, 3)])
        return inv.promo_discount() == D("4.00")  # 2 free units, both the cheapest (chips)
    T[("bug", "B04_promo_cheapest")] = b04
    def b05():
        inv = invoice.Invoice("US-OR", lines=[(chips, 2), (chips, 1)])
        return inv.promo_discount() == D("2.00")  # 3 units across two lines -> 1 free
    T[("bug", "B05_promo_across_lines")] = b05
    def b06():
        inv = invoice.Invoice("US-OR", lines=[(pen, 20)])
        inv.add_discount(invoice.Discount("percent", "10")).add_discount(invoice.Discount("percent", "10"))
        return inv.net() == D("81.00")
    T[("bug", "B06_percent_compound")] = b06
    def b07():
        a = invoice.Invoice("UK"); a.add_line(pen, 1)
        b = invoice.Invoice("UK")
        return len(b.lines) == 0 and b.subtotal() == D("0")
    T[("bug", "B07_no_shared_state")] = b07
    T[("bug", "B08_prorate_inclusive")] = lambda: billing.prorate(D("31.00"), date(2027, 1, 31)) == D("1.00") and billing.prorate(D("29.00"), date(2028, 2, 1)) == D("29.00")
    def b09():
        lg = ledger.Ledger(clock=lambda: datetime(2027, 1, 1))
        lg.post("alice", "10", "k1"); lg.post("bob", "10", "k1")
        return lg.balance("bob") == D("0") and lg.balance("alice") == D("10.00")
    T[("bug", "B09_idempotent_any_account")] = b09
    def b10():
        lg = ledger.Ledger(clock=lambda: datetime(2027, 1, 1))
        lg.post("alice", "50", "o1"); lg.refund("o1", "30", "r1"); lg.refund("o1", "30", "r2")
        return lg.balance("alice") == D("0.00")
    T[("bug", "B10_refund_cap_cumulative")] = b10
    def b11():
        lg = ledger.Ledger()
        t0 = datetime(2027, 3, 1)
        lg.post("a", "1", "x1", ts=t0); lg.post("a", "1", "x2", ts=t0 + timedelta(days=1))
        return [t.key for t in lg.transactions_between(t0, t0 + timedelta(days=1))] == ["x1"]
    T[("bug", "B11_between_half_open")] = b11
    def b12():
        w = loyalty.Wallet(); w.earn(D("100"), date(2027, 1, 1))
        return w.available(date(2027, 1, 1) + timedelta(days=364)) == 100 and w.available(date(2027, 1, 1) + timedelta(days=365)) == 0
    T[("bug", "B12_expiry_day_365")] = b12
    def b13():
        w = loyalty.Wallet(); w.earn(D("100"), date(2027, 1, 1)); w.earn(D("100"), date(2027, 6, 1))
        w.redeem(50, date(2027, 7, 1))
        return w.available(date(2027, 12, 31) + timedelta(days=60)) == 100  # old lot expired; new lot intact
    T[("bug", "B13_redeem_oldest_first")] = b13
    def b14():
        w = loyalty.Wallet(); w.earn(D("100"), date(2027, 1, 1))
        try:
            w.redeem(150, date(2027, 2, 1)); return False
        except ValueError:
            return w.available(date(2027, 2, 1)) == 100
    T[("bug", "B14_redeem_atomic")] = b14
    def b15():
        return loyalty.one_year_before(date(2028, 2, 29)) == date(2027, 2, 28) and loyalty.one_year_before(date(2028, 3, 1)) == date(2027, 3, 1)
    T[("bug", "B15_leap_day_window")] = b15
    def b16():
        w = loyalty.Wallet(); w.earn(D("400"), date(2026, 5, 10))
        return w.tier(date(2027, 5, 10)) == "basic" and w.tier(date(2027, 5, 9)) == "silver"
    T[("bug", "B16_window_start_exclusive")] = b16
    T[("bug", "B17_tie_name_ascending")] = lambda: [c for c, _ in report.top_customers([("bob", 5), ("amy", 5), ("cat", 9), ("dan", 1)], 3)] == ["cat", "amy", "bob"]
    T[("bug", "B18_csv_newline_quoted")] = lambda: report.to_csv([["a", "x\ny"]]) == 'a,"x\ny"\r\n'
    # ---------------- regression (already correct in shipped code; must stay correct)
    T[("reg", "round_basic")] = lambda: money.round_money(D("1.006")) == D("1.01") and money.round_money(D("3")) == D("3.00")
    T[("reg", "split_exact")] = lambda: money.split_evenly(D("9.00"), 3) == [D("3.00")] * 3
    T[("reg", "float_rejected")] = lambda: _raises(lambda: money.to_money(1.5), TypeError)
    T[("reg", "tier_mid")] = lambda: catalog.line_total(bulk, 50) == D("225.00") and catalog.line_total(bulk, 9) == D("45.00")
    T[("reg", "no_promo_under3")] = lambda: invoice.Invoice("EU", lines=[(chips, 2)]).promo_discount() == D("0.00")
    def reg_full():
        inv = invoice.Invoice("US-CA", lines=[(pen, 3), (chips, 3)])
        inv.add_discount(invoice.Discount("fixed", "2"))
        s = inv.summary()
        return s["subtotal"] == D("21.00") and s["promo_discount"] == D("2.00") and s["net"] == D("17.00") \
            and s["tax"] == D("1.23") and s["total"] == D("18.23")
    T[("reg", "invoice_full")] = reg_full
    def reg_tax_on_net():
        inv = invoice.Invoice("EU", lines=[(P("q", "Q", "0.33", "x"), 3)])
        return inv.tax() == D("0.20")
    T[("reg", "tax_once_on_net")] = reg_tax_on_net
    def reg_floor():
        inv = invoice.Invoice("UK", lines=[(pen, 1)]).add_discount(invoice.Discount("fixed", "9"))
        return inv.net() == D("0.00") and inv.total() == D("0.00")
    T[("reg", "net_floor_zero")] = reg_floor
    T[("reg", "unknown_region")] = lambda: _raises(lambda: invoice.Invoice("MARS"), ValueError)
    T[("reg", "fixed_after_percent")] = lambda: invoice.Invoice("US-OR", lines=[(pen, 2)]).add_discount(invoice.Discount("fixed", "1")).add_discount(invoice.Discount("percent", "50")).net() == D("4.00")
    def reg_idem_same():
        lg = ledger.Ledger(clock=lambda: datetime(2027, 1, 1))
        a = lg.post("a", "5", "k"); b = lg.post("a", "5", "k")
        return a is b and lg.balance("a") == D("5.00")
    T[("reg", "idempotent_same")] = reg_idem_same
    def reg_refund_partial():
        lg = ledger.Ledger(clock=lambda: datetime(2027, 1, 1))
        lg.post("a", "20", "o"); r = lg.refund("o", "5", "r"); r2 = lg.refund("o", "5", "r")
        return r is r2 and lg.balance("a") == D("15.00")
    T[("reg", "refund_partial_idem")] = reg_refund_partial
    def reg_sorted():
        lg = ledger.Ledger(); t0 = datetime(2027, 1, 1)
        lg.post("a", "1", "late", ts=t0 + timedelta(hours=2)); lg.post("a", "1", "early", ts=t0)
        return [t.key for t in lg.transactions_between(t0, t0 + timedelta(days=1))] == ["early", "late"]
    T[("reg", "between_sorted")] = reg_sorted
    T[("reg", "earn_floor")] = lambda: loyalty.Wallet().earn(D("99.99"), date(2027, 1, 1)) == 99
    def reg_tiers():
        w = loyalty.Wallet(); w.earn(D("1000"), date(2027, 1, 1))
        return w.tier(date(2027, 6, 1)) == "gold"
    T[("reg", "tier_gold")] = reg_tiers
    T[("reg", "top_basic")] = lambda: report.top_customers([("a", 1), ("b", 3), ("a", 5)], 1)[0] == ("a", D("6"))
    T[("reg", "csv_quote")] = lambda: report.to_csv([["x,y", 'say "hi"', 3]]) == '"x,y","say ""hi""",3\r\n'
    return T


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


def main(d):
    sys.path.insert(0, d)
    out = {"categories": {}, "failed": []}
    try:
        import ledgerly
        L = type("L", (), {})()
        for m in ("money", "catalog", "invoice", "billing", "ledger", "loyalty", "report"):
            setattr(L, m, importlib.import_module(f"ledgerly.{m}"))
        T = tests(L)
    except BaseException as e:
        out["load_error"] = repr(e)[:300]; print(json.dumps(out)); return
    for (cat, tid), fn in T.items():
        try:
            ok = bool(fn())
            why = ""
        except BaseException as e:
            ok, why = False, repr(e)[:120]
        c = out["categories"].setdefault(cat, [0, 0]); c[1] += 1
        if ok: c[0] += 1
        else: out["failed"].append(f"{cat}/{tid} {why}")
    out["total"] = [sum(c[0] for c in out["categories"].values()), sum(c[1] for c in out["categories"].values())]
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
