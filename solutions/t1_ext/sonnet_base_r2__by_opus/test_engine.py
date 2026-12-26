import random
import time
import unittest

from engine import Sheet


def calc(formula, **cells):
    sheet = Sheet()
    for ref, raw in cells.items():
        sheet.set(ref, raw)
    sheet.set("Z99", formula)
    return sheet.get("Z99")


class EngineTest(unittest.TestCase):
    def check(self, cases, **cells):
        for formula, expected in cases:
            with self.subTest(formula=formula):
                actual = calc(formula, **cells)
                self.assertEqual(actual, expected)
                self.assertIs(type(actual), type(expected))

    def test_values(self):
        sheet = Sheet()
        for raw, expected in [("42", 42), ("-3.5", -3.5), ("1e3", 1000), ("", None),
                              (" hi ", " hi "), ("inf", "inf"), ("1_000", "1_000"),
                              ("#REF!", "#REF!")]:
            sheet.set("$a$1", raw)
            self.assertEqual(sheet.get("A1"), expected)
        self.assertIsNone(sheet.get("B1"))
        self.assertEqual(sheet.get("A0"), "#REF!")

    def test_operators(self):
        self.check([
            ("=2*3", 6), ("=7/2", 3.5), ("=2^3^2", 512), ("=-2^2", 4), ("=2^-1", 0.5),
            ("=1+2*3", 7), ("=10-3-2", 5), ('="a""b"', 'a"b'), ('="A"="a"', True),
            ('=999<"1"', True), ('=1&2.5&TRUE&Q1', "12.5TRUE"), ("=Q1", 0),
            ('="3"+TRUE+Q1', 4), ('="x"+1', "#VALUE!"), ("=1/0", "#DIV/0!"),
            ("=0^-1", "#DIV/0!"), ("=(-8)^0.5", "#VALUE!"), ("=10^400", "#VALUE!"),
            ('=1/0+"x"', "#DIV/0!"), ("=A0+1/0", "#REF!"), ("=NOPE(1)", "#NAME?"),
            ("=A1:B2", "#VALUE!"), ("=1+", "#PARSE!"), ("=", "#PARSE!"),
            ("=(1", "#PARSE!"), ("=1 2", "#PARSE!"), ('="a', "#PARSE!"),
            ("=SUM(1,)", "#PARSE!"), ("=A1:", "#PARSE!"), ("=.5+1e-3", 0.501),
        ])

    def test_functions(self):
        self.check([
            ("=SUM(A1:B3)", 3), ("=sum(B3:A1)", 3), ("=COUNT(A1:B3)", 2),
            ("=MIN(C1:C9)", 0), ("=MAX(C1:C9)", 0), ("=AVERAGE(C1:C9)", "#DIV/0!"),
            ('=SUM("2",TRUE)', 3), ("=SUM(A3)", "#VALUE!"),
            ('=COUNT(1,"x",1/0)', 1), ("=IF(1,2,1/0)", 2), ("=IF(0,1)", False),
            ("=IF(Q1,1,2)", 2), ("=AND(A1:B3)", True), ("=OR(0,FALSE)", False),
            ("=NOT(0)", True), ("=ROUND(2.5,0)", 3), ("=ROUND(-2.5,0)", -3),
            ("=ROUND(2.675,2)", 2.68), ("=ROUND(1234,-2)", 1200),
            ("=ROUND(5,-1)", 10), ("=ROUND(4,-5)", 0), ("=ROUND(1.5,999999999)", 1.5),
            ("=ABS(-2)", 2), ('=CONCAT(A1:B3,"!")', "1TRUEx2!"), ("=LEN(123)", 3),
            ("=LEN(A1:B2)", "#VALUE!"), ("=ABS(1,2)", "#VALUE!"), ("=SUM()", "#VALUE!"),
        ], A1="1", A3="x", B1="=1=1", B3="2")

    def test_updates_and_cycles(self):
        sheet = Sheet()
        sheet.set("A1", "=B1+1")
        sheet.set("B1", "=C1")
        sheet.set("D1", "=COUNT(A1)")
        sheet.set("E1", "=SUM(F1:G5)")
        self.assertEqual([sheet.get(r) for r in ("A1", "D1", "E1")], [1, 1, 0])
        sheet.set("C1", "=A1")
        for ref in ("A1", "B1", "C1", "D1"):
            self.assertEqual(sheet.get(ref), "#CYCLE!")
        sheet.set("C1", "5")
        self.assertEqual([sheet.get(r) for r in ("A1", "B1", "D1")], [6, 5, 1])
        sheet.set("G3", "4")
        self.assertEqual(sheet.get("E1"), 4)
        sheet.set("G3", "=E1")
        self.assertEqual(sheet.get("E1"), "#CYCLE!")
        sheet.set("G3", "")
        self.assertEqual(sheet.get("E1"), 0)

    def test_incremental_matches_fresh(self):
        rng = random.Random(1)
        refs = [c + str(r) for c in "ABC" for r in range(1, 5)]
        for _ in range(100):
            sheet, raws = Sheet(), {}
            for _ in range(60):
                a, b = rng.choice(refs), rng.choice(refs)
                ref = rng.choice(refs)
                raws[ref] = rng.choice(["", "1", "x", f"={a}+1", f"=SUM({a}:{b})",
                                        f"=COUNT({a},{b})", f"=IF({a},1,{b})"])
                sheet.set(ref, raws[ref])
                probe = rng.choice(refs)
                fresh = Sheet()
                for r, raw in raws.items():
                    fresh.set(r, raw)
                self.assertEqual(sheet.get(probe), fresh.get(probe), (raws, probe))

    def test_deep(self):
        for interleave in (False, True):
            start = time.perf_counter()
            sheet = Sheet()
            sheet.set("A1", "1")
            for i in range(2, 20001):
                sheet.set(f"A{i}", f"=A{i - 1}+1")
                if interleave:
                    sheet.get(f"A{i}")
            self.assertEqual(sheet.get("A20000"), 20000)
            sheet.set("A1", "11")
            self.assertEqual(sheet.get("A20000"), 20010)
            sheet.set("A1", "=A20000")
            self.assertEqual(sheet.get("A10000"), "#CYCLE!")
            elapsed = time.perf_counter() - start
            print(f"chain interleave={interleave}: {elapsed:.2f}s")
            self.assertLess(elapsed, 3)

    def test_deep_single_formula(self):
        self.check([
            ("=" + "(" * 5000 + "1" + ")" * 5000, 1), ("=" + "-" * 5001 + "1", -1),
            ("=" + "+".join("1" * 5000), 5000), ("=" + "^".join("1" * 5000), 1),
            ("=" + "ABS(" * 5000 + "1" + ")" * 5000, 1),
        ])

    # v2 extensions (EXT_SPEC.md)

    def test_percent(self):
        self.check([
            ("=50%", 0.5), ("=-50%", -0.5), ("=2^200%", 4), ("=(1+1)%", 0.02),
            ("=5%%", 0.0005), ("=A1%", 0.1), ('=A2%', "#VALUE!"), ("=Q1%", 0),
            ("=(1/0)%", "#DIV/0!"), ("=ABS(-20)%", 0.2), ("=10*50%", 5),
            ("=%5", "#PARSE!"), ("=A1:A2%", "#VALUE!"), ("=SUM(A1:A2%)", "#VALUE!"),
        ], A1="10", A2="x")

    def test_names(self):
        sheet = Sheet()
        for bad in ("AB12", "true", "False", "1abc", "a-b", "", "a.b", "$A1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sheet.define_name(bad, "A1")
        for bad_target in ("A0", "foo", "A1:B2:C3", "A1:"):
            with self.assertRaises(ValueError):
                sheet.define_name("ok", bad_target)
        sheet.set("A1", "1")
        sheet.set("A2", "2")
        sheet.set("A3", "3")
        sheet.set("B1", "=rate*2")
        sheet.set("B2", "=SUM(Data)")
        sheet.set("B3", "=data")
        sheet.set("B4", "=COUNTIF(data, \">1\")")
        self.assertEqual(sheet.get("B1"), "#NAME?")
        self.assertEqual(sheet.get("B2"), "#NAME?")
        sheet.define_name("Rate", "$A$2")
        sheet.define_name("_data", "A3")
        sheet.define_name("DATA", "A3:A1")
        self.assertEqual([sheet.get(r) for r in ("B1", "B2", "B3", "B4")],
                         [4, 6, "#VALUE!", 2])
        sheet.set("A2", "10")
        self.assertEqual([sheet.get(r) for r in ("B1", "B2", "B4")], [20, 14, 2])
        sheet.define_name("rate", "A3")
        sheet.define_name("data", "A1:A2")
        self.assertEqual([sheet.get(r) for r in ("B1", "B2", "B4")], [6, 11, 1])
        sheet.set("A3", "7")
        self.assertEqual(sheet.get("B1"), 14)
        sheet.set("A2", "100")  # no longer read by B1
        self.assertEqual(sheet.get("B1"), 14)
        # cycles through names
        sheet.define_name("loop", "C1")
        sheet.set("C1", "=loop+1")
        self.assertEqual(sheet.get("C1"), "#CYCLE!")
        sheet.define_name("loop", "C2")
        self.assertEqual(sheet.get("C1"), 1)
        sheet.set("C2", "=SUM(rng)")
        sheet.define_name("rng", "C1:C1")
        self.assertEqual(sheet.get("C2"), "#CYCLE!")
        sheet.define_name("rng", "A1:A1")
        self.assertEqual([sheet.get("C2"), sheet.get("C1")], [1, 2])
        sheet.set("C3", "=SUM(1)")  # function names unaffected
        self.assertEqual(sheet.get("C3"), 1)

    def test_iferror(self):
        self.check([
            ("=IFERROR(1/0, 5)", 5), ("=IFERROR(3, 1/0)", 3), ("=IFERROR(A2+1, \"bad\")", "bad"),
            ("=IFERROR(Q1, 1)", 0), ("=IFERROR(A1:A2, 7)", 7), ("=IFERROR(nope, 2)", 2),
            ("=IFERROR(1)", "#VALUE!"), ("=IFERROR(1,2,3)", "#VALUE!"),
            ("=IFERROR(1/0, 1/0)", "#DIV/0!"), ("=IFERROR(A3, 1)", 1),
        ], A1="10", A2="x", A3="=1/0")
        sheet = Sheet()
        sheet.set("A1", "=B1")
        sheet.set("B1", "=A1")
        sheet.set("C1", "=IFERROR(A1, 0)")
        self.assertEqual(sheet.get("C1"), "#CYCLE!")
        sheet.set("B1", "=1/0")
        self.assertEqual(sheet.get("C1"), 0)

    def test_sumif_countif(self):
        cells = dict(A1="1", A2="5", A3="x", A4="X", A5="=1=1", A6="=1/0", A7="10",
                     B1="100", B2="200", B3="300", B4="=1/0", B5="500", B6="600", B7="hi",
                     C1="7")
        self.check([
            ("=SUMIF(A1:A7, \">2\")", 15), ("=SUMIF(A1:A7, 5)", 5),
            ("=SUMIF(A1:A7, \"5\")", 5), ("=SUMIF(A1:A7, \"<>5\")", 11),
            ("=COUNTIF(A1:A7, \"<>5\")", 4), ("=COUNTIF(A1:A7, \"x\")", 2),
            ("=COUNTIF(A1:A7, \"<>x\")", 3), ("=COUNTIF(A1:A7, \">=a\")", 2),
            ("=COUNTIF(A1:A7, \"<5\")", 1), ("=COUNTIF(A1:A7, \"<=5\")", 2),
            ("=COUNTIF(A1:A7, \"=x\")", 2), ("=COUNTIF(A1:A8, \"\")", 0),
            ("=COUNTIF(A1:A7, TRUE)", 0), ("=COUNTIF(A1:A9, \"<>zz\")", 5),
            ("=SUMIF(A1:A7, \">0\", B1:B7)", 300), ("=SUMIF(A1:A7, \"x\", B1:B7)", "#DIV/0!"),
            ("=SUMIF(A1:A7, \"<>x\", B1:B7)", 300), ("=SUMIF(A1:A3, \">0\", B1:B4)", "#VALUE!"),
            ("=SUMIF(A1:A3, \">0\", B1:C2)", "#VALUE!"), ("=SUMIF(A7, \">0\", B7)", 0),
            ("=SUMIF(A1:A2, \">0\", B6:B7)", 600), ("=SUMIF(C1, 7)", 7),
            ("=SUMIF(1, 1)", "#VALUE!"), ("=SUMIF(A1:A7, 1/0)", "#DIV/0!"),
            ("=SUMIF(A1:A7)", "#VALUE!"), ("=COUNTIF(A1:A7, 1, 2)", "#VALUE!"),
            ("=COUNTIF(A1:A7, \" 5 \")", 1), ("=countif(a7:a1, \">=1E1\")", 1),
        ], **cells)

    def test_sumif_updates(self):
        sheet = Sheet()
        sheet.set("C1", "=SUMIF(A1:A3, \">1\", B1:B3)")
        self.assertEqual(sheet.get("C1"), 0)
        sheet.set("A2", "2")
        sheet.set("B2", "9")
        self.assertEqual(sheet.get("C1"), 9)
        sheet.set("B2", "=C1")
        self.assertEqual(sheet.get("C1"), "#CYCLE!")
        sheet.set("A2", "0")
        self.assertEqual(sheet.get("C1"), "#CYCLE!")  # still depends on the cycle
        sheet.set("B2", "4")
        self.assertEqual(sheet.get("C1"), 0)


if __name__ == "__main__":
    unittest.main()
