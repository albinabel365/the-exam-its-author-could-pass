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
            "=1+": "#PARSE!", "=": "#PARSE!", '="a': "#PARSE!", "=foo": "#NAME?", "=foo.bar": "#PARSE!",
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

    def test_percent(self):
        self.check({
            "=50%": 0.5, "=-50%": -0.5, "=2^200%": 4, "=(1+1)%": 0.02, "=5%%": 0.0005,
            "=A1%": 0.1, "=A2%": 0, '="x"%': "#VALUE!", "=(1/0)%": "#DIV/0!",
            "=ABS(-50)%": 0.5, "=10%*4": 0.4, "=%": "#PARSE!", "=5 %": 0.05,
            "=A1:A2%": "#VALUE!", "=SUM(A1:A2)%": 0.1,
        }, A1="10")

    def test_names(self):
        sheet = Sheet()
        for bad in ("AB12", "true", "False", "1x", "a-b", "", "A0"):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, sheet.define_name, bad, "A1")
        for bad_target in ("A0", "A1:B", "x", "A1:B2:C3"):
            self.assertRaises(ValueError, sheet.define_name, "ok", bad_target)
        sheet.set("C1", "=total*2")
        sheet.set("C2", "=SUM(vals)")
        sheet.set("C3", "=vals")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2", "C3")], ["#NAME?"] * 3)
        sheet.set("A1", "1")
        sheet.set("A2", "2")
        sheet.set("B1", "5")
        sheet.define_name("Total", "$B$1")
        sheet.define_name("_vals", "A1:A2")
        sheet.define_name("vals", "A2:$A$1")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2", "C3")], [10, 3, "#VALUE!"])
        sheet.set("B1", "6")
        sheet.set("A3", "4")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2")], [12, 3])
        sheet.define_name("VALS", "A1:A3")
        sheet.define_name("total", "A3")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2")], [8, 7])
        sheet.set("A3", "10")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2")], [20, 13])
        # cycles through names
        sheet.define_name("loop", "D1")
        sheet.set("D1", "=loop+1")
        sheet.set("D2", "=D1")
        self.assertEqual([sheet.get("D1"), sheet.get("D2")], ["#CYCLE!"] * 2)
        sheet.define_name("loop", "B1")
        self.assertEqual([sheet.get("D1"), sheet.get("D2")], [7, 7])
        sheet.define_name("rng", "E1:E3")
        sheet.set("E2", "=SUM(rng)")
        self.assertEqual(sheet.get("E2"), "#CYCLE!")
        sheet.define_name("rng", "E3:E4")
        self.assertEqual(sheet.get("E2"), 0)

    def test_iferror(self):
        self.check({
            "=IFERROR(1/0,5)": 5, "=IFERROR(3,1/0)": 3, "=IFERROR(A0,\"r\")": "r",
            "=IFERROR(nope,1)": 1, "=IFERROR(A1:A2,2)": 2, "=IFERROR(B9,1)": 0,
            "=IFERROR(1)": "#VALUE!", "=IFERROR(1,2,3)": "#VALUE!",
            "=IFERROR(1/0,1/0)": "#DIV/0!",
        })
        sheet = Sheet()
        sheet.set("A1", "=A1")
        sheet.set("B1", "=IFERROR(A1,0)")
        sheet.set("C1", "=IFERROR(C1,0)")
        self.assertEqual([sheet.get("B1"), sheet.get("C1")], ["#CYCLE!"] * 2)
        sheet.set("A1", "=1/0")
        self.assertEqual(sheet.get("B1"), 0)

    def test_sumif_countif(self):
        cells = dict(A1="1", A2="5", A3="x", A4="X", A5="=TRUE", A6="=1/0", A8="10",
                     B1="100", B2="200", B3="300", B4="400", B5="500", B6="600",
                     B7="700", B8="=1/0", C1="5", D1=">2")
        self.check({
            '=SUMIF(A1:A8,">2")': 15, '=SUMIF(A1:A8,">2",B1:B8)': "#DIV/0!",
            '=SUMIF(A1:A7,">2",B1:B7)': 200, '=SUMIF(A1:A8,"x",B1:B8)': 700,
            '=SUMIF(A1:A8,"<>5",B1:B8)': "#DIV/0!", '=SUMIF(A1:A7,"<>5",B1:B7)': 800,
            '=SUMIF(A1:A8,5,B1:B8)': 200, "=SUMIF(A1:A8,C1,B1:B8)": 200,
            "=SUMIF(A1:A8,D1)": 15, '=SUMIF(A1:A8,">2",B1:B7)': "#VALUE!",
            '=SUMIF(A1:A8,"=5",B2:B9)': 300, '=SUMIF(B1:B3,">150")': 500,
            '=COUNTIF(A1:A8,"x")': 2, '=COUNTIF(A1:A8,"<>x")': 3,
            '=COUNTIF(A1:A8,"<>5")': 4, '=COUNTIF(A1:A8,">=5")': 2,
            '=COUNTIF(A1:A8,"<y")': 2, "=COUNTIF(A1:A8,TRUE)": 0,
            '=COUNTIF(A1:A8,"=")': 0, '=COUNTIF(A1:A8,1/0)': "#DIV/0!",
            '=COUNTIF(A1:A8)': "#VALUE!", '=COUNTIF(A1:A8,1,2)': "#VALUE!",
            '=SUMIF(A1:A8)': "#VALUE!", '=COUNTIF(1,1)': "#VALUE!",
            '=COUNTIF(A2,5)': 1, '=COUNTIF(A8:A1,"5")': 1,
        }, **cells)
        sheet = Sheet()
        sheet.set("A1", "3")
        sheet.set("C1", '=SUMIF(data,">1",B1:B2)')
        sheet.define_name("data", "A1:A2")
        sheet.set("B1", "7")
        self.assertEqual(sheet.get("C1"), 7)
        sheet.set("A1", "0")
        self.assertEqual(sheet.get("C1"), 0)
        sheet.set("A2", "9")
        sheet.set("B2", "4")
        self.assertEqual(sheet.get("C1"), 4)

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
