import unittest
from engine import Sheet


class Ext(unittest.TestCase):
    def ev(self, formula, names=None, **cells):
        s = Sheet()
        for k, v in cells.items():
            s.set(k, v)
        for n, t in (names or {}).items():
            s.define_name(n, t)
        s.set("Z99", formula)
        return s.get("Z99")

    def test_percent(self):
        cases = {"=50%": 0.5, "=-50%": -0.5, "=2^200%": 4, "=(1+1)%": 0.02,
                 "=5%%": 0.0005, "=A1%": 0.1, "=A2%": "#VALUE!", "=(1/0)%": "#DIV/0!",
                 "=0.07%": 0.0007, "=SUM(1,50%)": 1.5, "=%": "#PARSE!", "=5 %": 0.05,
                 "=200%*3": 6, "=A1:A2%": "#VALUE!", "=ABS(-5)%": 0.05, "=A3%": 0}
        for f, want in cases.items():
            with self.subTest(f=f):
                got = self.ev(f, A1="10", A2="x")
                self.assertEqual(got, want)
                self.assertEqual(type(got), type(want))

    def test_names(self):
        s = Sheet()
        for n in ("AB12", "true", "False", "1abc", "a-b", "", "a b", "$A1"):
            with self.subTest(n=n):
                self.assertRaises(ValueError, s.define_name, n, "A1")
        s.set("A1", "1"); s.set("A2", "2"); s.set("A3", "3"); s.set("B2", "7")
        s.set("C1", "=SUM(Data)"); s.set("C2", "=Data"); s.set("C3", "=pt*2")
        self.assertEqual(s.get("C1"), "#NAME?")
        s.define_name("data", "$A$1:A3"); s.define_name("_pt", "b2")
        self.assertEqual(s.get("C1"), 6)
        self.assertEqual(s.get("C2"), "#VALUE!")
        self.assertEqual(s.get("C3"), "#NAME?")
        s.define_name("Pt", "B$2")
        self.assertEqual(s.get("C3"), 14)
        s.define_name("DATA", "A1:A2")
        self.assertEqual(s.get("C1"), 3)
        s.set("A1", "10"); self.assertEqual(s.get("C1"), 12)
        s.define_name("x1y", "C5"); s.set("C5", "=X1Y"); self.assertEqual(s.get("C5"), "#CYCLE!")
        s.define_name("loop", "D1"); s.set("D1", "=SUM(loop)+1"); self.assertEqual(s.get("D1"), "#CYCLE!")
        s.define_name("loop", "D2"); self.assertEqual(s.get("D1"), 1)
        s.set("E1", "=IF(pt>5, COUNT(data), 0)"); self.assertEqual(s.get("E1"), 2)
        s.set("E2", "=SUM(nosuch, 1/0)"); self.assertEqual(s.get("E2"), "#NAME?")
        s.set("E3", "=pt%"); self.assertEqual(s.get("E3"), 0.07)

    def test_iferror(self):
        cases = {"=IFERROR(1/0, 5)": 5, "=IFERROR(3, 1/0)": 3, "=IFERROR(A9, 1)": 0,
                 "=IFERROR(foo(), \"x\")": "x", "=IFERROR(A1:A2, 2)": 2,
                 "=IFERROR(1)": "#VALUE!", "=IFERROR(1/0, 1/0)": "#DIV/0!"}
        for f, want in cases.items():
            with self.subTest(f=f):
                self.assertEqual(self.ev(f), want)
        s = Sheet()
        s.set("A1", "=B1"); s.set("B1", "=A1"); s.set("C1", "=IFERROR(A1, 0)")
        self.assertEqual(s.get("C1"), "#CYCLE!")
        s.set("D1", "=IFERROR(D1, 0)"); self.assertEqual(s.get("D1"), "#CYCLE!")
        s.set("B1", "4"); self.assertEqual(s.get("C1"), 4)

    def test_sumif_countif(self):
        c = dict(A1="5", A2="x", A3="10", A4="", A5="=TRUE", A6="=1/0", A7="X",
                 B1="1", B2="2", B3="3", B4="4", B5="5", B6="6", B7="=1/0")
        cases = {
            "=COUNTIF(A1:A7, 5)": 1, '=COUNTIF(A1:A7, ">4")': 2, '=COUNTIF(A1:A7, "<>5")': 3,
            '=COUNTIF(A1:A7, "x")': 2, '=COUNTIF(A1:A7, "<>x")': 2, '=COUNTIF(A1:A7, "=10")': 1,
            '=COUNTIF(A1:A7, ">=a")': 2, '=COUNTIF(A1:A7, "TRUE")': 0,
            '=SUMIF(A1:A7, ">0")': 15, '=SUMIF(A1:A7, ">0", B1:B7)': 4,
            '=SUMIF(A1:A7, "x", B1:B7)': "#DIV/0!", '=SUMIF(A1:A6, "x", B1:B6)': 2,
            '=SUMIF(A1:A7, ">0", B1:B6)': "#VALUE!", '=SUMIF(A1:A7, 1/0)': "#DIV/0!",
            '=COUNTIF(A1:A7)': "#VALUE!", '=SUMIF(A1:A7)': "#VALUE!",
            '=COUNTIF(5, 5)': "#VALUE!", '=COUNTIF(A1, 5)': 1, '=COUNTIF(A0:A2, 5)': "#REF!",
            '=SUMIF(rng, "<10")': 5, '=COUNTIF(A1:A7, "<>")': 4, '=countif(A1:A7, "<6")': 1,
            '=COUNTIF(A1:A7, 2.5*2)': 1,
        }
        for f, want in cases.items():
            with self.subTest(f=f):
                got = self.ev(f, names={"rng": "A1:A7"}, **c)
                self.assertEqual(got, want)
                self.assertEqual(type(got), type(want))
        s = Sheet()
        s.set("A1", "1"); s.set("B1", "=COUNTIF(A1:A3, \">0\")")
        self.assertEqual(s.get("B1"), 1)
        s.set("A2", "2"); self.assertEqual(s.get("B1"), 2)


if __name__ == "__main__":
    unittest.main()
