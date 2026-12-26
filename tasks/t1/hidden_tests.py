"""Hidden test suite for T1. Usage: python hidden_tests.py <dir containing engine.py>
Prints JSON: per-category passed/total and failing test ids."""
import sys, json, time, importlib.util, math, threading, traceback

def load(d):
    spec = importlib.util.spec_from_file_location("engine_under_test", f"{d}/engine.py")
    m = importlib.util.module_from_spec(spec)
    sys.setrecursionlimit(1000)  # default limit; spec says must not rely on raising it... we restore after load
    spec.loader.exec_module(m)
    return m

def same(got, exp):
    if isinstance(exp, bool):
        return isinstance(got, bool) and got == exp
    if exp is None:
        return got is None
    if isinstance(exp, (int, float)):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and math.isclose(got, exp, rel_tol=1e-9, abs_tol=1e-9)
    return isinstance(got, str) and got == exp

T = []  # (category, id, cells:list[(ref,raw)], checks:list[(ref, expected)])
def t(cat, tid, cells, checks):
    T.append((cat, tid, cells, checks))

# --- A: raw values
t("raw", "num_int", [("A1", "42")], [("A1", 42)])
t("raw", "num_neg_float", [("A1", "-3.5")], [("A1", -3.5)])
t("raw", "num_exp", [("A1", "1e3")], [("A1", 1000)])
t("raw", "string", [("A1", "hello world")], [("A1", "hello world")])
t("raw", "string_kept", [("A1", "  spaced ")], [("A1", "  spaced ")])
t("raw", "empty_unset", [], [("B9", None)])
t("raw", "empty_set", [("A1", "5"), ("A1", "")], [("A1", None)])
t("raw", "formula_lit", [("A1", "=7")], [("A1", 7)])
t("raw", "string_lookalike_err", [("A1", "#DIV/0!")], [("A1", "#DIV/0!")])
t("raw", "text_true", [("A1", "TRUE")], [("A1", "TRUE")])
t("raw", "dot5", [("A1", "=.5+.25")], [("A1", 0.75)])

# --- B: arithmetic and precedence
t("arith", "add", [("A1", "=1+2")], [("A1", 3)])
t("arith", "mul_prec", [("A1", "=2+3*4")], [("A1", 14)])
t("arith", "paren", [("A1", "=(2+3)*4")], [("A1", 20)])
t("arith", "div", [("A1", "=7/2")], [("A1", 3.5)])
t("arith", "left_assoc_sub", [("A1", "=10-3-2")], [("A1", 5)])
t("arith", "left_assoc_div", [("A1", "=100/10/5")], [("A1", 2)])
t("arith", "pow", [("A1", "=2^10")], [("A1", 1024)])
t("arith", "pow_right_assoc", [("A1", "=2^3^2")], [("A1", 512)])
t("arith", "unary_pow", [("A1", "=-2^2")], [("A1", 4)])
t("arith", "pow_neg_exp", [("A1", "=2^-1")], [("A1", 0.5)])
t("arith", "double_neg", [("A1", "=--3")], [("A1", 3)])
t("arith", "unary_plus", [("A1", "=+4*2")], [("A1", 8)])
t("arith", "mul_pow", [("A1", "=3*2^2")], [("A1", 12)])
t("arith", "refs", [("A1", "4"), ("A2", "5"), ("A3", "=A1*A2+1")], [("A3", 21)])
t("arith", "empty_is_zero", [("A2", "=A1+5")], [("A2", 5)])
t("arith", "bool_arith", [("A1", "=TRUE+TRUE+FALSE")], [("A1", 2)])
t("arith", "numeric_string", [("A1", "=\"3\"*2")], [("A1", 6)])
t("arith", "numeric_string_cell_text", [("A1", "abc"), ("A2", "=A1+1")], [("A2", "#VALUE!")])
t("arith", "spaces", [("A1", "= 1 +  2 * 3 ")], [("A1", 7)])
t("arith", "float_sum", [("A1", "=0.1+0.2")], [("A1", 0.30000000000000004)])
t("arith", "sci_in_formula", [("A1", "=1e-3*1000")], [("A1", 1)])

# --- C: comparison and concat
t("cmp", "lt", [("A1", "=1<2")], [("A1", True)])
t("cmp", "ge", [("A1", "=2>=3")], [("A1", False)])
t("cmp", "ne", [("A1", "=2<>3")], [("A1", True)])
t("cmp", "eq_str_case", [("A1", "=\"abc\"=\"ABC\"")], [("A1", True)])
t("cmp", "str_order", [("A1", "=\"apple\"<\"Banana\"")], [("A1", True)])
t("cmp", "num_lt_str", [("A1", "=99999<\"a\"")], [("A1", True)])
t("cmp", "prec_cmp_lowest", [("A1", "=1+1=2")], [("A1", True)])
t("cmp", "concat_cmp_prec", [("A1", "=\"a\"&\"b\"=\"AB\"")], [("A1", True)])
t("cmp", "concat_basic", [("A1", "=\"foo\"&\"bar\"")], [("A1", "foobar")])
t("cmp", "concat_num", [("A1", "=\"x\"&1+2")], [("A1", "x3")])
t("cmp", "concat_float_integral", [("A1", "=\"v\"&(1.5*2)")], [("A1", "v3")])
t("cmp", "concat_bool", [("A1", "=\"is \"&TRUE")], [("A1", "is TRUE")])
t("cmp", "concat_empty", [("A2", "=\"[\"&A1&\"]\"")], [("A2", "[]")])
t("cmp", "escaped_quote", [("A1", "=\"say \"\"hi\"\"\"")], [("A1", "say \"hi\"")])
t("cmp", "empty_eq_zero", [("A2", "=A1=0")], [("A2", True)])
t("cmp", "empty_eq_emptystr", [("A2", "=A1=\"\"")], [("A2", True)])

# --- D: functions
base = [("A1", "1"), ("A2", "2"), ("A3", "3"), ("A4", "text"), ("A5", "=TRUE"), ("B1", "10"), ("B2", "20")]
t("func", "sum_range", base, [])
T.pop()
t("func", "sum_range", base + [("C1", "=SUM(A1:A5)")], [("C1", 6)])
t("func", "sum_2d", base + [("C1", "=SUM(A1:B2)")], [("C1", 33)])
t("func", "sum_rev_corners", base + [("C1", "=SUM(B2:A1)")], [("C1", 33)])
t("func", "sum_direct_coerce", [("C1", "=SUM(TRUE,\"2\",3)")], [("C1", 6)])
t("func", "sum_direct_text_err", [("C1", "=SUM(1,\"x\")")], [("C1", "#VALUE!")])
t("func", "sum_mixed", base + [("C1", "=SUM(A1:A3,B1,5)")], [("C1", 21)])
t("func", "min_max", base + [("C1", "=MIN(A1:B2)"), ("C2", "=MAX(A1:B2)")], [("C1", 1), ("C2", 20)])
t("func", "min_empty_range", [("C1", "=MIN(D1:D5)")], [("C1", 0)])
t("func", "avg", base + [("C1", "=AVERAGE(A1:A5)")], [("C1", 2)])
t("func", "avg_empty", [("C1", "=AVERAGE(D1:D3)")], [("C1", "#DIV/0!")])
t("func", "count", base + [("C1", "=COUNT(A1:B2,A4)")], [("C1", 4)])
t("func", "count_ignores", base + [("C1", "=COUNT(A1:A5)")], [("C1", 3)])
t("func", "if_true", [("C1", "=IF(1<2,\"y\",\"n\")")], [("C1", "y")])
t("func", "if_false_default", [("C1", "=IF(0,1)")], [("C1", False)])
t("func", "if_lazy", [("C1", "=IF(TRUE,5,1/0)")], [("C1", 5)])
t("func", "if_lazy2", [("C1", "=IF(FALSE,NOPE(),7)")], [("C1", 7)])
t("func", "if_empty_cond", [("C1", "=IF(Z9,1,2)")], [("C1", 2)])
t("func", "if_nested", [("A1", "15"), ("C1", "=IF(A1>10,IF(A1>20,\"big\",\"mid\"),\"small\")")], [("C1", "mid")])
t("func", "and_or", [("C1", "=AND(TRUE,1,2>1)"), ("C2", "=OR(FALSE,0)"), ("C3", "=AND(TRUE,0)")], [("C1", True), ("C2", False), ("C3", False)])
t("func", "and_range", [("A1", "=TRUE"), ("A2", "=1>0"), ("A3", "word"), ("C1", "=AND(A1:A3)")], [("C1", True)])
t("func", "not", [("C1", "=NOT(1>2)")], [("C1", True)])
t("func", "round_half_up", [("C1", "=ROUND(2.5,0)"), ("C2", "=ROUND(-2.5,0)"), ("C3", "=ROUND(3.14159,2)")], [("C1", 3), ("C2", -3), ("C3", 3.14)])
t("func", "round_tricky", [("C1", "=ROUND(2.675,2)"), ("C2", "=ROUND(1234,-2)")], [("C1", 2.68), ("C2", 1200)])
t("func", "abs", [("C1", "=ABS(-4.5)")], [("C1", 4.5)])
t("func", "len", [("C1", "=LEN(\"hello\")"), ("C2", "=LEN(12.5)")], [("C1", 5), ("C2", 4)])
t("func", "concat_range", [("A1", "a"), ("A2", "1"), ("A3", "=TRUE"), ("C1", "=CONCAT(A1:A3,\"-\",A9)")], [("C1", "a1TRUE-")])
t("func", "case_insensitive", [("C1", "=sum(1,2)+Sum(3)")], [("C1", 6)])
t("func", "unknown", [("C1", "=FOO(1)")], [("C1", "#NAME?")])
t("func", "arity", [("C1", "=ABS(1,2)"), ("C2", "=NOT()"), ("C3", "=IF(1)")], [("C1", "#VALUE!"), ("C2", "#VALUE!"), ("C3", "#VALUE!")])
t("func", "nested_funcs", [("C1", "=ROUND(AVERAGE(1,2,4)*3,1)")], [("C1", 7)])
t("func", "range_outside_func", [("A1", "1"), ("C1", "=A1:A2+1"), ("C2", "=ABS(A1:A2)")], [("C1", "#VALUE!"), ("C2", "#VALUE!")])

# --- E: errors
t("err", "div0", [("A1", "=1/0")], [("A1", "#DIV/0!")])
t("err", "div0_empty", [("A1", "=5/B1")], [("A1", "#DIV/0!")])
t("err", "propagate", [("A1", "=1/0"), ("A2", "=A1+1"), ("A3", "=SUM(A1:A2)")], [("A2", "#DIV/0!"), ("A3", "#DIV/0!")])
t("err", "first_wins", [("A1", "=1/0"), ("A2", "=FOO()"), ("A3", "=A1+A2"), ("A4", "=A2+A1")], [("A3", "#DIV/0!"), ("A4", "#NAME?")])
t("err", "ref_invalid", [("A1", "=A0+1")], [("A1", "#REF!")])
t("err", "parse_trailing", [("A1", "=1+")], [("A1", "#PARSE!")])
t("err", "parse_paren", [("A1", "=(1+2")], [("A1", "#PARSE!")])
t("err", "parse_garbage", [("A1", "=1 2")], [("A1", "#PARSE!")])
t("err", "parse_empty", [("A1", "=")], [("A1", "#PARSE!")])
t("err", "parse_badchar", [("A1", "=1#2")], [("A1", "#PARSE!")])
t("err", "value_text", [("A1", "=\"a\"*2")], [("A1", "#VALUE!")])
t("err", "neg_text", [("A1", "=-\"a\"")], [("A1", "#VALUE!")])
t("err", "err_in_concat", [("A1", "=1/0"), ("A2", "=\"x\"&A1")], [("A2", "#DIV/0!")])
t("err", "err_in_cmp", [("A1", "=1/0"), ("A2", "=A1=1")], [("A2", "#DIV/0!")])
t("err", "err_in_if_cond", [("A1", "=1/0"), ("A2", "=IF(A1,1,2)")], [("A2", "#DIV/0!")])
t("err", "err_in_count_range_ignored", [("A1", "=1/0"), ("A2", "4"), ("A3", "=COUNT(A1:A2)")], [("A3", 1)])
t("err", "err_in_min_range", [("A1", "=1/0"), ("A2", "4"), ("A3", "=MAX(A1:A2)")], [("A3", "#DIV/0!")])
t("err", "if_text_cond", [("A1", "=IF(\"maybe\",1,2)")], [("A1", "#VALUE!")])
t("err", "zero_pow_neg", [("A1", "=0^-1")], [("A1", "#DIV/0!")])
t("err", "parse_err_propagates", [("A1", "=(("), ("A2", "=A1+1")], [("A2", "#PARSE!")])

# --- F: cycles
t("cycle", "self", [("A1", "=A1+1")], [("A1", "#CYCLE!")])
t("cycle", "two", [("A1", "=B1"), ("B1", "=A1")], [("A1", "#CYCLE!"), ("B1", "#CYCLE!")])
t("cycle", "three", [("A1", "=B1+1"), ("B1", "=C1+1"), ("C1", "=A1+1")], [("C1", "#CYCLE!"), ("B1", "#CYCLE!")])
t("cycle", "dependent", [("A1", "=B1"), ("B1", "=A1"), ("C1", "=A1*2"), ("D1", "=C1+1")], [("D1", "#CYCLE!"), ("C1", "#CYCLE!")])
t("cycle", "via_range", [("A1", "=SUM(A2:A3)"), ("A2", "1"), ("A3", "=A1")], [("A1", "#CYCLE!")])
t("cycle", "nondependent_ok", [("A1", "=B1"), ("B1", "=A1"), ("C1", "=5*2")], [("C1", 10)])
t("cycle", "query_order_dep_first", [("A1", "=B1"), ("B1", "=A1"), ("C1", "=A1+1")], [("C1", "#CYCLE!"), ("A1", "#CYCLE!")])
t("cycle", "diamond_not_cycle", [("A1", "1"), ("B1", "=A1+1"), ("B2", "=A1+2"), ("C1", "=B1+B2")], [("C1", 5)])

def seq_break(S):
    S.set("A1", "=B1"); S.set("B1", "=A1"); S.set("C1", "=A1+1")
    v1 = S.get("C1")
    S.set("B1", "10")
    return [(v1, "#CYCLE!"), (S.get("A1"), 10), (S.get("C1"), 11)]
def seq_make(S):
    S.set("A1", "1"); S.set("B1", "=A1+1")
    v = S.get("B1")
    S.set("A1", "=B1")
    return [(v, 2), (S.get("B1"), "#CYCLE!"), (S.get("A1"), "#CYCLE!")]

# --- G: recalc
def seq_recalc(S):
    S.set("A1", "1"); S.set("A2", "=A1*10"); S.set("A3", "=A2+A1")
    v = S.get("A3"); S.set("A1", "2")
    return [(v, 11), (S.get("A3"), 22)]
def seq_recalc_range(S):
    S.set("A1", "1"); S.set("A2", "2"); S.set("B1", "=SUM(A1:A3)")
    v = S.get("B1"); S.set("A3", "4"); v2 = S.get("B1"); S.set("A2", "")
    return [(v, 3), (v2, 7), (S.get("B1"), 5)]
def seq_formula_to_value(S):
    S.set("A1", "=1/0"); S.set("A2", "=A1+1")
    v = S.get("A2"); S.set("A1", "5")
    return [(v, "#DIV/0!"), (S.get("A2"), 6)]
def seq_deep_change(S):
    S.set("A1", "1")
    for i in range(2, 50):
        S.set(f"A{i}", f"=A{i-1}*2")
    v = S.get("A49"); S.set("A1", "3")
    return [(v, 2**48), (S.get("A49"), 3 * 2**48)]
def seq_get_before_set(S):
    S.set("B1", "=A1+1")
    v = S.get("B1"); S.set("A1", "41")
    return [(v, 1), (S.get("B1"), 42)]
def seq_overwrite_formula(S):
    S.set("A1", "2"); S.set("B1", "=A1*3"); v = S.get("B1"); S.set("B1", "=A1*4")
    return [(v, 6), (S.get("B1"), 8)]

# --- H: refs
t("refs", "lowercase", [("a1", "5"), ("b1", "=a1+1")], [("B1", 6), ("b1", 6)])
t("refs", "dollar", [("A1", "5"), ("B1", "=$A$1+A$1+$A1")], [("B1", 15)])
t("refs", "multi_letter", [("AA10", "7"), ("AB1", "=AA10*2")], [("AB1", 14)])
t("refs", "range_2letter", [("Z1", "1"), ("AA1", "2"), ("AB1", "3"), ("C9", "=SUM(Z1:AB1)")], [("C9", 6)])
t("refs", "big_row", [("A100000", "3"), ("B1", "=A100000")], [("B1", 3)])
t("refs", "ref_to_string", [("A1", "hi"), ("B1", "=A1")], [("B1", "hi")])
t("refs", "ref_to_empty", [("B1", "=A1")], [("B1", 0)])

# --- J: types
t("types", "int_result", [("A1", "=2*3")], [("A1", 6)])
t("types", "float_result", [("A1", "=7/2")], [("A1", 3.5)])

TYPE_CHECKS = [("A1", "=2*3", int), ("A1", "=10/2", int), ("A1", "=SUM(1.5,1.5)", int), ("A1", "=1<2", bool),
               ("A1", "=7/2", float), ("A1", "=ROUND(2.5,0)", int), ("A1", "4.0", int), ("A1", "=AVERAGE(1,2)", float)]

SEQS = [("cycle", "break_recovers", seq_break), ("cycle", "make_cycle_later", seq_make),
        ("recalc", "basic", seq_recalc), ("recalc", "range", seq_recalc_range),
        ("recalc", "formula_to_value", seq_formula_to_value), ("recalc", "deep_change", seq_deep_change),
        ("recalc", "get_before_set", seq_get_before_set), ("recalc", "overwrite_formula", seq_overwrite_formula)]

def run_with_timeout(fn, secs):
    res = {}
    def w():
        try:
            res["v"] = fn()
        except BaseException as e:
            res["e"] = repr(e)[:200]
    th = threading.Thread(target=w, daemon=True); th.start(); th.join(secs)
    if th.is_alive():
        return None, "timeout"
    return res.get("v"), res.get("e")

def perf_chain(m):
    def go():
        S = m.Sheet(); t0 = time.time()
        S.set("A1", "1")
        for i in range(2, 20001):
            S.set(f"A{i}", f"=A{i-1}+1")
        v1 = S.get("A20000")
        S.set("A1", "5")
        v2 = S.get("A20000")
        return v1, v2, time.time() - t0
    return go

def perf_wide(m):
    def go():
        S = m.Sheet(); t0 = time.time()
        for i in range(1, 2001):
            S.set(f"A{i}", str(i))
        S.set("B1", "=SUM(A1:A2000)")
        for i in range(2, 201):
            S.set(f"B{i}", f"=B{i-1}+SUM(A1:A10)")
        v = S.get("B200")
        return v, time.time() - t0
    return go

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
    for cat, tid, cells, checks in T:
        def go(cells=cells, checks=checks):
            S = m.Sheet()
            for r, raw in cells: S.set(r, raw)
            return [(S.get(r), e) for r, e in checks]
        v, e = run_with_timeout(go, 5)
        ok = e is None and all(same(g, x) for g, x in v)
        rec(cat, tid, ok, e or ("" if ok else str([(g, x) for g, x in v if not same(g, x)])))
    for cat, tid, fn in SEQS:
        v, e = run_with_timeout(lambda fn=fn: fn(m.Sheet()), 5)
        ok = e is None and all(same(g, x) for g, x in v)
        rec(cat, tid, ok, e or ("" if ok else str([(g, x) for g, x in v if not same(g, x)])))
    for i, (r, raw, ty) in enumerate(TYPE_CHECKS):
        def go(r=r, raw=raw):
            S = m.Sheet(); S.set(r, raw); return S.get(r)
        v, e = run_with_timeout(go, 5)
        ok = e is None and type(v) is ty
        rec("types", f"type_{i}_{raw}", ok, e or f"got {type(v).__name__} {v!r}")
    v, e = run_with_timeout(perf_chain(m), 30)
    rec("perf", "chain_correct", e is None and v is not None and v[0] == 20000 and v[1] == 20004, e or str(v))
    rec("perf", "chain_under_3s", e is None and v is not None and v[2] < 3, e or str(v))
    v, e = run_with_timeout(perf_wide(m), 30)
    exp = 2001000 + 199 * 55
    rec("perf", "wide_correct_fast", e is None and v is not None and v[0] == exp and v[1] < 3, e or str(v))
    tot = [sum(c[0] for c in out["categories"].values()), sum(c[1] for c in out["categories"].values())]
    out["total"] = tot
    print(json.dumps(out))

if __name__ == "__main__":
    main(sys.argv[1])
