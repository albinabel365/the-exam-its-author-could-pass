import time
import unittest

from engine import Sheet


def ev(formula, **cells):
    s = Sheet()
    for k, v in cells.items():
        s.set(k, v)
    s.set("Z99", formula)
    return s.get("Z99")


class T(unittest.TestCase):
    def test_basics(self):
        s = Sheet()
        self.assertIsNone(s.get("A1"))
        s.set("a1", "42")
        self.assertEqual(s.get("$A$1"), 42)
        s.set("A2", "-3.5")
        self.assertEqual(s.get("A2"), -3.5)
        s.set("A3", "1e3")
        self.assertEqual(s.get("A3"), 1000)
        self.assertIsInstance(s.get("A3"), int)
        s.set("A4", " hello ")
        self.assertEqual(s.get("A4"), " hello ")
        s.set("A4", "")
        self.assertIsNone(s.get("A4"))
        s.set("B1", "=A9")
        self.assertEqual(s.get("B1"), 0)

    def test_arith(self):
        self.assertEqual(ev("=2*3"), 6)
        self.assertIsInstance(ev("=2*3"), int)
        self.assertEqual(ev("=7/2"), 3.5)
        self.assertEqual(ev("=2^3^2"), 512)
        self.assertEqual(ev("=-2^2"), 4)
        self.assertEqual(ev("=1+2*3"), 7)
        self.assertEqual(ev("=10-2-3"), 5)
        self.assertEqual(ev("=.5+1e-3"), 0.501)
        self.assertEqual(ev("=1/0"), "#DIV/0!")
        self.assertEqual(ev('="3"+1'), 4)
        self.assertEqual(ev('="a"+1'), "#VALUE!")
        self.assertEqual(ev("=TRUE+1"), 2)
        self.assertEqual(ev("=A1+1"), 1)
        self.assertEqual(ev("=2^-1"), 0.5)
        self.assertIsInstance(ev("=2^10"), int)

    def test_text_cmp(self):
        self.assertEqual(ev('="a"&1.0&TRUE&A1'), "a1TRUE")
        self.assertEqual(ev('=1.5&""'), "1.5")
        self.assertEqual(ev('="say ""hi"""'), 'say "hi"')
        self.assertIs(ev('="abc"="ABC"'), True)
        self.assertIs(ev('=1<"a"'), True)
        self.assertIs(ev('=2<>2'), False)
        self.assertIs(ev('=1+1=2'), True)
        self.assertIs(ev('="b">"A"'), True)

    def test_errors(self):
        self.assertEqual(ev("=A0"), "#REF!")
        self.assertEqual(ev("=foo(1)"), "#NAME?")
        self.assertEqual(ev("=foo"), "#NAME?")
        self.assertEqual(ev("=1+"), "#PARSE!")
        self.assertEqual(ev("=(1"), "#PARSE!")
        self.assertEqual(ev('="abc'), "#PARSE!")
        self.assertEqual(ev("="), "#PARSE!")
        self.assertEqual(ev("=A1:B2"), "#VALUE!")
        self.assertEqual(ev("=1/0+A0"), "#DIV/0!")
        self.assertEqual(ev("=A0+1/0"), "#REF!")
        self.assertEqual(ev("=NOT(1,2)"), "#VALUE!")
        self.assertEqual(ev("=IF(1)"), "#VALUE!")

    def test_functions(self):
        c = dict(A1="1", A2="2", A3="x", B1="=TRUE", B2="3", B3="")
        self.assertEqual(ev("=SUM(A1:B3)", **c), 6)
        self.assertEqual(ev("=SUM(B3:A1)", **c), 6)
        self.assertEqual(ev("=SUM(A1:A3, 4, TRUE)", **c), 8)
        self.assertEqual(ev('=SUM("a")'), "#VALUE!")
        self.assertEqual(ev("=MIN(C1:C5)"), 0)
        self.assertEqual(ev("=MAX(A1:B3)", **c), 3)
        self.assertEqual(ev("=AVERAGE(C1:C5)"), "#DIV/0!")
        self.assertEqual(ev("=AVERAGE(A1:B3)", **c), 2)
        self.assertEqual(ev("=COUNT(A1:B3, 1/0, \"x\")", **c), 3)
        self.assertEqual(ev("=IF(TRUE, 1, 1/0)"), 1)
        self.assertIs(ev("=IF(0, 1)"), False)
        self.assertEqual(ev("=IF(A1, 5, 6)"), 6)
        self.assertIs(ev("=AND(TRUE, 1, A1:A2)", A1="1", A2="0"), False)
        self.assertIs(ev("=OR(FALSE, A1:A2)", A1="1", A2="0"), True)
        self.assertIs(ev("=NOT(0)"), True)
        self.assertEqual(ev("=ROUND(2.5,0)"), 3)
        self.assertEqual(ev("=ROUND(-2.5,0)"), -3)
        self.assertEqual(ev("=ROUND(2.675,2)"), 2.68)
        self.assertEqual(ev("=ROUND(1234,-2)"), 1200)
        self.assertEqual(ev("=abs(-3)"), 3)
        self.assertEqual(ev("=CONCAT(\"a\", A1:A2, 3)", A1="x", A2="2"), "ax23")
        self.assertEqual(ev("=LEN(\"hello\")"), 5)
        self.assertEqual(ev("=LEN(12.5)"), 4)

    def test_cycles(self):
        s = Sheet()
        s.set("A1", "=B1")
        s.set("B1", "=A1+1")
        s.set("C1", "=A1*2")
        s.set("D1", "=SUM(D1:D2)")
        self.assertEqual(s.get("C1"), "#CYCLE!")
        self.assertEqual(s.get("A1"), "#CYCLE!")
        self.assertEqual(s.get("B1"), "#CYCLE!")
        self.assertEqual(s.get("D1"), "#CYCLE!")
        s.set("B1", "5")
        self.assertEqual(s.get("A1"), 5)
        self.assertEqual(s.get("C1"), 10)
        s.set("B1", "=C1")
        self.assertEqual(s.get("B1"), "#CYCLE!")
        s.set("B1", "=1")
        self.assertEqual(s.get("C1"), 2)

    def test_updates(self):
        s = Sheet()
        s.set("A1", "1")
        s.set("B1", "=SUM(A1:A3)")
        self.assertEqual(s.get("B1"), 1)
        s.set("A3", "5")
        self.assertEqual(s.get("B1"), 6)
        s.set("C1", "=B1*2")
        self.assertEqual(s.get("C1"), 12)
        s.set("A1", "")
        self.assertEqual(s.get("C1"), 10)

    def test_chain(self):
        t = time.time()
        s = Sheet()
        s.set("A1", "1")
        for i in range(2, 20001):
            s.set("A%d" % i, "=A%d+1" % (i - 1))
        self.assertEqual(s.get("A20000"), 20000)
        s.set("A1", "10")
        self.assertEqual(s.get("A20000"), 20009)
        self.assertLess(time.time() - t, 3)

    def test_chain_reverse(self):
        t = time.time()
        s = Sheet()
        for i in range(20000, 1, -1):
            s.set("A%d" % i, "=A%d+1" % (i - 1))
        s.set("A1", "1")
        self.assertEqual(s.get("A20000"), 20000)
        self.assertLess(time.time() - t, 3)


if __name__ == "__main__":
    unittest.main()
