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
        for formula, expected in cases.items():
            with self.subTest(formula=formula):
                actual = calc(formula, **cells)
                self.assertEqual((type(actual), actual), (type(expected), expected))

    def test_raw_values(self):
        sheet = Sheet()
        self.assertIsNone(sheet.get("A1"))
        for raw, expected in {"42": 42, "-3.5": -3.5, "1e3": 1000, " x ": " x ",
                              "nan": "nan", "#REF!": "#REF!", "": None}.items():
            sheet.set("$a$1", raw)
            self.assertEqual(sheet.get("A1"), expected)

    def test_operators(self):
        self.check({
            "=2*3": 6, "=7/2": 3.5, "=2^3^2": 512, "=-2^2": 4, "=2^-2": 0.25,
            "=10-3-2": 5, "=1+2*3": 7, '=1&2.0&TRUE': "12TRUE", '="a""b"': 'a"b',
            '="ABC"="abc"': True, '=999<"0"': True, "=1+1=2": True, "=.5+1e-3": 0.501,
            "=A1": 0, '=A1&"x"': "x", "=TRUE+1": 2, '="3"*2': 6, '="a"+1': "#VALUE!",
            "=1/0": "#DIV/0!", "=0^-1": "#DIV/0!", "=(-8)^(1/3)": "#VALUE!",
            "=10^1000": "#VALUE!", "=(1/0)+A0": "#DIV/0!", "=A0+1/0": "#REF!",
            "=1+": "#PARSE!", "=": "#PARSE!", '="a': "#PARSE!", "=foo": "#PARSE!",
            "=A1:B2": "#VALUE!", "=A0": "#REF!", "=NOPE(1)": "#NAME?",
        })

    def test_functions(self):
        self.check({
            "=sum(A1:B3)": 3, "=SUM(B3:A1)": 3, "=COUNT(A1:B3)": 2,
            "=AVERAGE(A1:B3)": 1.5, "=MIN(C1:C3)": 0, "=MAX(C1:C3)": 0,
            "=AVERAGE(C1:C3)": "#DIV/0!", '=SUM("2",TRUE)': 3, "=SUM(A3)": "#VALUE!",
            '=COUNT(1/0,"a",2)': 1, "=IF(TRUE,1,1/0)": 1, "=IF(0,1)": False,
            "=IF(C1,1,2)": 2, "=AND(A1:B3)": True, "=OR(0,FALSE)": False,
            "=NOT(C1)": True, "=ROUND(2.5,0)": 3, "=ROUND(-2.5,0)": -3,
            "=ROUND(2.675,2)": 2.68, "=ROUND(1234,-2)": 1200, "=ABS(-4)": 4,
            '=CONCAT(A1:B3,"!")': "12xTRUE!", "=LEN(12.0)": 2,
            "=ABS()": "#VALUE!", "=ABS(1,2)": "#VALUE!", "=SUM()": "#VALUE!",
            "=ABS(A1:B1)": "#VALUE!",
        }, A1="1", B1="2", A3="x", B3="=TRUE")

    def test_updates_and_ranges(self):
        sheet = Sheet()
        sheet.set("A1", "=SUM(B1:B5)+SUM(C1:ZZ2)")
        self.assertEqual(sheet.get("A1"), 0)
        sheet.set("B3", "4")
        sheet.set("ZA2", "1")
        self.assertEqual(sheet.get("A1"), 5)
        sheet.set("B3", "")
        self.assertEqual(sheet.get("A1"), 1)
        sheet.set("A1", "7")
        sheet.set("B3", "4")
        self.assertEqual(sheet.get("A1"), 7)

    def test_cycles(self):
        sheet = Sheet()
        sheet.set("A1", "=B1")
        sheet.set("B1", "=SUM(A1:A2)")
        sheet.set("C1", "=COUNT(A1)")
        for ref in ("A1", "B1", "C1"):
            self.assertEqual(sheet.get(ref), "#CYCLE!")
        sheet.set("B1", "3")
        self.assertEqual([sheet.get(r) for r in ("A1", "B1", "C1")], [3, 3, 1])
        sheet.set("D1", "=D1")
        self.assertEqual(sheet.get("D1"), "#CYCLE!")

    def test_long_chain(self):
        for reverse in (False, True):
            sheet = Sheet()
            start = time.perf_counter()
            rows = range(2, 20001)
            for row in reversed(rows) if reverse else rows:
                sheet.set(f"A{row}", f"=A{row - 1}+1")
            sheet.set("A1", "1")
            self.assertEqual(sheet.get("A20000"), 20000)
            self.assertLess(time.perf_counter() - start, 3)
            sheet.set("A1", "11")
            self.assertEqual(sheet.get("A20000"), 20010)
            sheet.set("A1", "=A20000")
            self.assertEqual(sheet.get("A10"), "#CYCLE!")

    def test_interleaved_chain(self):
        sheet = Sheet()
        sheet.set("A1", "1")
        start = time.perf_counter()
        for row in range(2, 20001):
            sheet.set(f"A{row}", f"=A{row - 1}+1")
            self.assertEqual(sheet.get(f"A{row}"), row)
        self.assertLess(time.perf_counter() - start, 3)

    def test_deep_formulas(self):
        self.check({
            "=" + "1+" * 20000 + "1": 20001,
            "=" + "(" * 5000 + "1" + ")" * 5000: 1,
            "=" + "-" * 5000 + "1": 1,
            "=" + "ABS(" * 5000 + "1" + ")" * 5000: 1,
            "=" + "1^" * 5000 + "1": 1,
        })

    def test_incremental_matches_fresh(self):
        rng = random.Random(1)
        refs = [f"{c}{r}" for c in "ABC" for r in range(1, 5)]
        for _ in range(300):
            sheet, raws = Sheet(), {}
            for _ in range(30):
                ref, a, b = (rng.choice(refs) for _ in range(3))
                raws[ref] = rng.choice(["", "1", "x", f"={a}+1", f"={a}&{b}",
                                        f"=SUM({a}:{b})", f"=IF({a},{b},2)"])
                sheet.set(ref, raws[ref])
                probe = rng.choice(refs)
                fresh = Sheet()
                for key, raw in raws.items():
                    fresh.set(key, raw)
                self.assertEqual(sheet.get(probe), fresh.get(probe), raws)


if __name__ == "__main__":
    unittest.main()
