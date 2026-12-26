"""Hidden tests for EXT_SPEC (v2). usage: python ext_tests.py <dir with engine.py>"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from hidden_tests import load, same, run_with_timeout

T = []
def t(cat, tid, cells, checks, names=()):
    T.append((cat, tid, cells, checks, names))

# percent
t("pct", "basic", [("A1", "=50%")], [("A1", 0.5)])
t("pct", "neg", [("A1", "=-50%")], [("A1", -0.5)])
t("pct", "pow", [("A1", "=2^200%")], [("A1", 4)])
t("pct", "paren", [("A1", "=(1+1)%")], [("A1", 0.02)])
t("pct", "ref", [("A1", "25"), ("B1", "=A1%*4")], [("B1", 1)])
t("pct", "repeat", [("A1", "=5%%")], [("A1", 0.0005)])
t("pct", "func", [("A1", "=SUM(10,40)%")], [("A1", 0.5)])
t("pct", "err", [("A1", "=(1/0)%"), ("A2", "=\"a\"%")], [("A1", "#DIV/0!"), ("A2", "#VALUE!")])
t("pct", "mul_prec", [("A1", "=200*10%")], [("A1", 20)])
t("pct", "bad_parse", [("A1", "=%5")], [("A1", "#PARSE!")])
# names
t("name", "cell", [("B2", "7"), ("C1", "=Rate*2")], [("C1", 14)], names=[("Rate", "B2")])
t("name", "range", [("A1", "1"), ("A2", "2"), ("A3", "3"), ("C1", "=SUM(Sales)")], [("C1", 6)], names=[("Sales", "A1:A3")])
t("name", "case", [("A1", "4"), ("C1", "=sales*1")], [("C1", 4)], names=[("SALES", "$A$1")])
t("name", "range_outside_func", [("A1", "1"), ("C1", "=Sales+1")], [("C1", "#VALUE!")], names=[("Sales", "A1:A2")])
t("name", "undefined", [("C1", "=Nope+1")], [("C1", "#NAME?")])
t("name", "cycle", [("A1", "=Me+1")], [("A1", "#CYCLE!")], names=[("Me", "A1")])
t("name", "underscore_digits", [("A1", "3"), ("C1", "=q1_total*2")], [("C1", 6)], names=[("Q1_total", "A1")])

def seq_redefine(m):
    S = m.Sheet(); S.set("A1", "1"); S.set("B1", "10"); S.define_name("X", "A1"); S.set("C1", "=X*2")
    v = S.get("C1"); S.define_name("X", "B1")
    return [(v, 2), (S.get("C1"), 20)]
def seq_define_later(m):
    S = m.Sheet(); S.set("A1", "5"); S.set("C1", "=Later+1"); v = S.get("C1"); S.define_name("Later", "A1")
    return [(v, "#NAME?"), (S.get("C1"), 6)]
def seq_name_target_changes(m):
    S = m.Sheet(); S.set("A1", "1"); S.set("A2", "2"); S.define_name("R", "A1:A2"); S.set("C1", "=SUM(R)")
    v = S.get("C1"); S.set("A2", "40")
    return [(v, 3), (S.get("C1"), 41)]
def seq_bad_names(m):
    S = m.Sheet(); res = []
    for bad in ("AB12", "TRUE", "1abc", "a b"):
        try:
            S.define_name(bad, "A1"); res.append((False, True))
        except ValueError:
            res.append((True, True))
        except Exception:
            res.append((False, True))
    return res
# IFERROR
t("iferror", "catch", [("A1", "=IFERROR(1/0,\"oops\")")], [("A1", "oops")])
t("iferror", "pass", [("A1", "=IFERROR(5,1/0)")], [("A1", 5)])
t("iferror", "lazy", [("A1", "=IFERROR(2,NOPE())")], [("A1", 2)])
t("iferror", "ref_err", [("A1", "=FOO()"), ("B1", "=IFERROR(A1,0)+1")], [("B1", 1)])
t("iferror", "cycle_stays", [("A1", "=B1"), ("B1", "=A1"), ("C1", "=IFERROR(A1,0)")], [("C1", "#CYCLE!")])
t("iferror", "arity", [("A1", "=IFERROR(1)")], [("A1", "#VALUE!")])
# SUMIF / COUNTIF
D = [("A1", "5"), ("A2", "10"), ("A3", "x"), ("A4", "X"), ("A5", "=TRUE"), ("A6", "15"),
     ("B1", "1"), ("B2", "2"), ("B3", "3"), ("B4", "4"), ("B5", "5"), ("B6", "6")]
t("crit", "gt", D + [("C1", "=SUMIF(A1:A6,\">5\")")], [("C1", 25)])
t("crit", "eq_num", D + [("C1", "=COUNTIF(A1:A6,10)")], [("C1", 1)])
t("crit", "text_ci", D + [("C1", "=COUNTIF(A1:A6,\"x\")")], [("C1", 2)])
t("crit", "sum_range", D + [("C1", "=SUMIF(A1:A6,\"x\",B1:B6)")], [("C1", 7)])
t("crit", "ne_num_matches_text", D + [("C1", "=COUNTIF(A1:A6,\"<>5\")")], [("C1", 4)])
t("crit", "ne_text_matches_num", D + [("C1", "=COUNTIF(A1:A6,\"<>x\")")], [("C1", 3)])
t("crit", "le", D + [("C1", "=SUMIF(A1:A6,\"<=10\",B1:B6)")], [("C1", 3)])
t("crit", "empty_bool_never", [("A1", "=TRUE"), ("C1", "=COUNTIF(A1:A3,\"<>z\")")], [("C1", 0)])
t("crit", "shape_mismatch", D + [("C1", "=SUMIF(A1:A6,\">0\",B1:B5)")], [("C1", "#VALUE!")])
t("crit", "not_range", [("C1", "=COUNTIF(5,5)")], [("C1", "#VALUE!")])
t("crit", "err_in_range_ignored", [("A1", "=1/0"), ("A2", "3"), ("C1", "=COUNTIF(A1:A2,\">0\")")], [("C1", 1)])
t("crit", "err_in_sum_range", [("A1", "1"), ("A2", "2"), ("B1", "=1/0"), ("B2", "7"),
                               ("C1", "=SUMIF(A1:A2,\">1\",B1:B2)"), ("C2", "=SUMIF(A1:A2,\">0\",B1:B2)")],
  [("C1", 7), ("C2", "#DIV/0!")])
t("crit", "with_name", D + [("C1", "=SUMIF(Vals,\">=10\")")], [("C1", 25)], names=[("Vals", "A1:A6")])
t("crit", "recalc", [], [])
T.pop()

SEQS = [("name", "redefine", seq_redefine), ("name", "define_later", seq_define_later),
        ("name", "target_changes", seq_name_target_changes), ("name", "bad_names_raise", seq_bad_names)]


def main(d):
    out = {"categories": {}, "failed": []}
    def rec(cat, tid, ok, why=""):
        c = out["categories"].setdefault(cat, [0, 0]); c[1] += 1
        if ok: c[0] += 1
        else: out["failed"].append(f"{cat}/{tid} {why}"[:160])
    try:
        m = load(d)
    except BaseException as e:
        out["load_error"] = repr(e)[:300]; print(json.dumps(out)); return
    for cat, tid, cells, checks, names in T:
        def go(cells=cells, checks=checks, names=names):
            S = m.Sheet()
            for n, tg in names: S.define_name(n, tg)
            for r, raw in cells: S.set(r, raw)
            return [(S.get(r), e) for r, e in checks]
        v, e = run_with_timeout(go, 5)
        ok = e is None and all(same(g, x) for g, x in v)
        rec(cat, tid, ok, e or ("" if ok else str([(g, x) for g, x in v if not same(g, x)])))
    for cat, tid, fn in SEQS:
        v, e = run_with_timeout(lambda fn=fn: fn(m), 5)
        ok = e is None and all(g == x if isinstance(x, bool) else same(g, x) for g, x in v)
        rec(cat, tid, ok, e or str(v))
    out["total"] = [sum(c[0] for c in out["categories"].values()), sum(c[1] for c in out["categories"].values())]
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
