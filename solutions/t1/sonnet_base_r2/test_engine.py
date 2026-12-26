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


if __name__ == "__main__":
    unittest.main()
