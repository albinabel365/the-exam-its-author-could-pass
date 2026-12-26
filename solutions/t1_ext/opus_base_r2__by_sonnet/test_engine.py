import time
import unittest

from engine import Sheet


class T(unittest.TestCase):
    def ev(self, formula, **cells):
        s = Sheet()
        for k, v in cells.items():
            s.set(k, v)
        s.set("Z99", formula)
        return s.get("Z99")

    def test_basics(self):
        s = Sheet()
        self.assertIsNone(s.get("A1"))
        s.set("a1", "42"); self.assertEqual(s.get("$A$1"), 42)
        s.set("A2", "-3.5"); self.assertEqual(s.get("A2"), -3.5)
        s.set("A3", "1e3"); self.assertEqual(s.get("A3"), 1000); self.assertIsInstance(s.get("A3"), int)
        s.set("A4", " hi there"); self.assertEqual(s.get("A4"), " hi there")
        s.set("A4", ""); self.assertIsNone(s.get("A4"))
        self.assertEqual(self.ev("=A1"), 0)

    def test_arith(self):
        cases = {
            "=2*3": 6, "=7/2": 3.5, "=2^3^2": 512, "=-2^2": 4, "=1+2*3": 7,
            "=(1+2)*3": 9, "=.5+1e-3": 0.501, "=1/0": "#DIV/0!", "=2^-1": 0.5,
            '="3"+1': 4, '="a"+1': "#VALUE!", "=TRUE+1": 2, "=10-2-3": 5,
            "=8/2/2": 2, "=1+": "#PARSE!", "=": "#PARSE!", "=(1": "#PARSE!",
            "=A0": "#REF!", "=foo(1)": "#NAME?", "=A1:B2": "#VALUE!",
            "=1:2": "#PARSE!", '="unterminated': "#PARSE!",
        }
        for f, want in cases.items():
            with self.subTest(f=f):
                self.assertEqual(self.ev(f), want)

    def test_compare_concat(self):
        cases = {
            '="abc"="ABC"': True, '=1<"a"': True, '="a"<1': False, "=1+2=3": True,
            '="a"&1.0&TRUE&A1': "a1TRUE", '=1&2.5': "12.5", "=2<>2": False,
            '="say ""hi"""': 'say "hi"', "=1<=1": True, "=2>=3": False,
            "=1/0=1": "#DIV/0!",
        }
        for f, want in cases.items():
            with self.subTest(f=f):
                self.assertEqual(self.ev(f), want)

    def test_functions(self):
        c = dict(A1="1", A2="x", A3="TRUE", B1="2", B2="", B3="3")
        cases = {
            "=SUM(A1:B3)": 6, "=sum(B3:A1)": 6, "=SUM(1,\"2\",TRUE)": 4,
            "=SUM(A2)": "#VALUE!", "=MIN(A2:A3)": 0, "=MAX(A1:B3)": 3,
            "=AVERAGE(A2:A3)": "#DIV/0!", "=AVERAGE(A1:B3)": 2, "=COUNT(A1:B3)": 3,
            "=COUNT(1/0, A1, \"x\")": 1, "=IF(TRUE,1,1/0)": 1, "=IF(0,1/0)": False,
            "=IF(B2,1,2)": 2, "=AND(TRUE,1)": True, "=OR(A1:A3,FALSE)": True,
            "=NOT(0)": True, "=ROUND(2.5,0)": 3, "=ROUND(-2.5,0)": -3,
            "=ROUND(2.675,2)": 2.68, "=ROUND(1234,-2)": 1200, "=ABS(-3)": 3,
            "=CONCAT(A1:A3,\"!\",B2)": "1xTRUE!", "=LEN(\"abc\")": 3, "=LEN(12.5)": 4,
            "=IF(1)": "#VALUE!", "=ABS(1,2)": "#VALUE!", "=AND()": "#VALUE!",
            "=SUM(1/0, A9)": "#DIV/0!", "=SUM(\"a\", 1/0)": "#VALUE!",
            "=IF(A1:A2,1,2)": "#VALUE!", "=IF(TRUE,B2)": 0,
        }
        for f, want in cases.items():
            with self.subTest(f=f):
                got = self.ev(f, **c)
                self.assertEqual(got, want)
                self.assertEqual(type(got), type(want))

    def test_updates_and_cycles(self):
        s = Sheet()
        s.set("A1", "=B1+1"); s.set("B1", "5")
        self.assertEqual(s.get("A1"), 6)
        s.set("B1", "10"); self.assertEqual(s.get("A1"), 11)
        s.set("B1", "=A1"); s.set("C1", "=A1*2"); s.set("D1", "=COUNT(B1)")
        for k in ("A1", "B1", "C1", "D1"):
            self.assertEqual(s.get(k), "#CYCLE!")
        s.set("B1", "1")
        self.assertEqual((s.get("A1"), s.get("C1"), s.get("D1")), (2, 4, 1))
        s.set("E1", "=E1"); self.assertEqual(s.get("E1"), "#CYCLE!")
        s.set("F1", "=IF(TRUE,1,F1)"); self.assertEqual(s.get("F1"), 1)

    def test_chain(self):
        t = time.perf_counter()
        s = Sheet()
        s.set("A1", "1")
        for i in range(2, 20001):
            s.set(f"A{i}", f"=A{i-1}+1")
        self.assertEqual(s.get("A20000"), 20000)
        s.set("A1", "5")
        self.assertEqual(s.get("A20000"), 20004)
        self.assertLess(time.perf_counter() - t, 3)
        # cycle along a long chain
        s.set("A1", "=A20000")
        self.assertEqual(s.get("A20000"), "#CYCLE!")
        s.set("A1", "0")
        self.assertEqual(s.get("A20000"), 19999)

    def test_chain_incremental(self):
        s = Sheet()
        s.set("A1", "1")
        t = time.perf_counter()
        for i in range(2, 20001):
            s.set(f"A{i}", f"=A{i-1}+1")
            s.get(f"A{i}")
        self.assertLess(time.perf_counter() - t, 3)


class Ext(unittest.TestCase):
    def check(self, s, cases):
        for f, want in cases.items():
            with self.subTest(f=f):
                s.set("Z99", f)
                got = s.get("Z99")
                self.assertEqual(got, want)
                self.assertEqual(type(got), type(want))

    def test_percent(self):
        s = Sheet()
        s.set("A1", "50")
        s.set("A2", "x")
        self.check(s, {
            "=50%": 0.5, "=-50%": -0.5, "=2^200%": 4, "=(1+1)%": 0.02,
            "=A1%": 0.5, "=5%%": 0.0005, "=SUM(100,100)%": 2, "=A2%": "#VALUE!",
            "=(1/0)%": "#DIV/0!", "=B9%": 0, '="50"%': 0.5, "=%5": "#PARSE!",
            "=5%5": "#PARSE!", "=A1:A2%": "#VALUE!", "=1" + "%" * 5000: 0,
        })

    def test_names(self):
        s = Sheet()
        s.set("A1", "1")
        s.set("A2", "2")
        s.set("B1", "=total*2")
        s.set("B2", "=IFERROR(total, -1)")
        s.set("B3", "=COUNT(total)")

        def get():
            return (s.get("B1"), s.get("B2"), s.get("B3"))

        self.assertEqual(get(), ("#NAME?", -1, 0))
        s.define_name("Total", "$A$1")
        self.assertEqual(get(), (2, 1, 1))
        s.define_name("TOTAL", "A2")
        self.assertEqual(get(), (4, 2, 1))
        s.define_name("total", "A2:A1")
        self.assertEqual(get(), ("#VALUE!", -1, 2))
        self.check(s, {"=SUM(total)": 3, "=total": "#VALUE!", "=total%": "#VALUE!"})
        s.define_name("total", "A1")
        s.set("A1", "=B3")
        self.assertEqual(get(), ("#CYCLE!",) * 3)
        s.set("A1", "=B1")
        self.assertEqual((s.get("B1"), s.get("B2")), ("#CYCLE!",) * 2)
        s.define_name("total", "C1")
        self.assertEqual(get(), (0, 0, 1))
        for bad in ("AB12", "a0", "true", "False", "1x", "a.b", "a b", "", "$a"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                s.define_name(bad, "A1")
        for bad in ("A0", "A1:", "A1:B2:C3", "x", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                s.define_name("ok", bad)

    def test_iferror(self):
        s = Sheet()
        self.check(s, {
            "=IFERROR(1/0, 2)": 2, "=IFERROR(3, 1/0)": 3, "=IFERROR(nope, A0)": "#REF!",
            "=IFERROR(A1:A2, 4)": 4, "=IFERROR(1)": "#VALUE!", "=IFERROR(1,2,3)": "#VALUE!",
            "=IFERROR(Z99, 1)": "#CYCLE!", "=IFERROR(1, Z99)": 1,
        })
        s.set("A1", "=A2")
        s.set("A2", "=A1")
        self.check(s, {"=IFERROR(A1, 1)": "#CYCLE!", "=IFERROR(1/0, A1)": "#CYCLE!"})

    def test_conditional(self):
        s = Sheet()
        for i, v in enumerate(["5", "10", "x", "TRUE", "", "=1/0", '="5"', "=TRUE"], 1):
            s.set(f"A{i}", v)
            s.set(f"B{i}", str(10 ** i))
        self.check(s, {
            "=COUNTIF(A1:A8, 5)": 1, '=COUNTIF(A1:A8, "5")': 1,
            '=COUNTIF(A1:A8, ">=5")': 2, '=COUNTIF(A1:A8, "<>5")': 4,
            '=COUNTIF(A1:A8, "X")': 1, '=COUNTIF(A1:A8, "<>x")': 4,
            '=COUNTIF(A1:A8, "true")': 1, '=COUNTIF(A1:A8, TRUE)': 0,
            '=COUNTIF(A1:A8, ">a")': 2, "=COUNTIF(A1, 5)": 1,
            '=SUMIF(A1:A8, ">4")': 15, '=SUMIF(A1:A8, "<>5", B1:B8)': 10011100,
            "=SUMIF(A1:A8, 5, B1:B7)": "#VALUE!", "=SUMIF(A1:A8, 1/0)": "#DIV/0!",
            "=SUMIF(A0:A2, 1)": "#REF!", "=SUMIF(5, 5)": "#VALUE!",
            "=SUMIF(nope, 5)": "#NAME?", "=COUNTIF(A1:A2)": "#VALUE!",
            "=COUNTIF(A1:A2, 1, 2)": "#VALUE!", "=SUMIF(A1:A2)": "#VALUE!",
        })
        s.set("B1", "=1/0")
        self.check(s, {
            "=SUMIF(A1:A2, 10, B1:B2)": 100,
            "=SUMIF(A1:A2, 5, B1:B2)": "#DIV/0!",
        })


if __name__ == "__main__":
    unittest.main()
