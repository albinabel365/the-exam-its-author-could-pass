import unittest

from engine import Sheet


def sheet(**cells):
    s = Sheet()
    for k, v in cells.items():
        s.set(k, v)
    return s


def ev(formula, **cells):
    s = sheet(**cells)
    s.set("Z99", formula)
    return s.get("Z99")


class Percent(unittest.TestCase):
    def test_percent(self):
        for f, want in [("=50%", 0.5), ("=-50%", -0.5), ("=2^200%", 4),
                        ("=(1+1)%", 0.02), ("=5%%", 0.0005), ("=SUM(1,2)%", 0.03),
                        ('="50"%', 0.5), ('="a"%', "#VALUE!"), ("=(1/0)%", "#DIV/0!"),
                        ("=%", "#PARSE!"), ("=A1:B2%", "#VALUE!")]:
            self.assertEqual(ev(f), want, f)
        self.assertEqual(ev("=A1%", A1="25"), 0.25)

    def test_non_ascii_is_parse_error(self):
        self.assertEqual(ev("=é"), "#PARSE!")
        self.assertEqual(ev("=²"), "#PARSE!")


class Names(unittest.TestCase):
    def test_define_and_redefine(self):
        s = sheet(A1="1", A2="2", B1="=rate*10", B2="=SUM(Rate)", B3="=B1+1")
        self.assertEqual(s.get("B3"), "#NAME?")
        s.define_name("RATE", "$A$1")
        self.assertEqual([s.get(c) for c in ("B1", "B2", "B3")], [10, 1, 11])
        s.define_name("rate", "A2")
        self.assertEqual(s.get("B3"), 21)
        s.set("A2", "5")
        self.assertEqual(s.get("B3"), 51)
        s.define_name("rate", "A2:A1")
        self.assertEqual(s.get("B1"), "#VALUE!")
        self.assertEqual(s.get("B2"), 6)
        s.set("A1", "10")
        self.assertEqual(s.get("B2"), 15)

    def test_big_range(self):
        s = sheet(B1="=SUM(big)")
        s.define_name("big", "A1:A50000")
        s.set("A40000", "3")
        self.assertEqual(s.get("B1"), 3)

    def test_invalid(self):
        s = Sheet()
        for name in ("AB12", "true", "FALSE", "1x", "a b", "a.b", "", "x\n"):
            with self.assertRaises(ValueError, msg=name):
                s.define_name(name, "A1")
        for target in ("A0", "A1:", "A1:B2:C3", "x", "5"):
            with self.assertRaises(ValueError, msg=target):
                s.define_name("ok", target)
        s.define_name("_x1_", "A1")
        s.define_name("A1_b", "A1")

    def test_cycles(self):
        s = sheet(A1="=x", B1="=A1")
        s.define_name("x", "B1")
        self.assertEqual(s.get("A1"), "#CYCLE!")
        s.define_name("x", "C1")
        self.assertEqual(s.get("B1"), 0)


class IfError(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(ev("=IFERROR(1/0, 2)"), 2)
        self.assertEqual(ev("=IFERROR(3, 1/0)"), 3)
        self.assertEqual(ev("=IFERROR(foo, A0)"), "#REF!")
        self.assertEqual(ev("=IFERROR(A1:B2, 7)"), 7)
        self.assertEqual(ev("=IFERROR(1)"), "#VALUE!")

    def test_cycles(self):
        cases = [
            dict(A1="=IFERROR(A1, 1)"),
            dict(A1="=IFERROR(1/0+B1, 1)", B1="=A1"),
            dict(A1="=IFERROR(1/0, B1)", B1="=A1"),
            dict(A1="=IFERROR(SUM(B1:B2), 1)", B1="=1/0", B2="=A1"),
            dict(A1="=IFERROR(IF(TRUE, 1/0+B1), 1)", B1="=A1"),
            dict(A1="=IFERROR(C1+B1, 1)", B1="=B1", C1="=1/0"),
        ]
        for cells in cases:
            for first in cells:
                s = sheet(**cells)
                s.get(first)
                self.assertEqual(s.get("A1"), "#CYCLE!", cells)

    def test_untaken_branch_is_not_a_cycle(self):
        self.assertEqual(ev("=IFERROR(IF(FALSE, Z99, 1/0), 4)"), 4)
        self.assertEqual(ev("=IFERROR(5, Z99)"), 5)

    def test_recovery(self):
        s = sheet(A1="=IFERROR(1/0+B1, 1)", B1="=A1")
        self.assertEqual(s.get("A1"), "#CYCLE!")
        s.set("B1", "2")
        self.assertEqual(s.get("A1"), 1)

    def test_deep_nesting_is_fast(self):
        f = "1/0"
        for _ in range(60):
            f = "IFERROR(%s, 1/0)" % f
        self.assertEqual(ev("=" + f), "#DIV/0!")


class Criteria(unittest.TestCase):
    cells = dict(A1="5", A2="x", A3="X", A4="=TRUE", A5="=1/0", A7="10",
                 B1="1", B2="2", B3="3", B4="4", B5="=1/0", B6="6", B7="t")

    def count(self, crit):
        return ev("=COUNTIF(A1:A7, %s)" % crit, **self.cells)

    def test_countif(self):
        for crit, want in [("5", 1), ('"5"', 1), ('">=5"', 2), ('"<10"', 1),
                           ('"<>5"', 3), ('"x"', 2), ('"=X"', 2), ('"<>x"', 2),
                           ('">w"', 2), ('""', 0), ("TRUE", 0), ("1/0", "#DIV/0!")]:
            self.assertEqual(self.count(crit), want, crit)

    def test_sumif(self):
        c = self.cells
        self.assertEqual(ev('=SUMIF(A1:A7, ">0")', **c), 15)
        self.assertEqual(ev('=SUMIF(A1:A7, "x", B1:B7)', **c), 5)
        self.assertEqual(ev('=SUMIF(A1:A7, ">0", B1:B7)', **c), 1)
        self.assertEqual(ev('=SUMIF(B1:B7, ">5", A1:A7)', **c), 0)
        self.assertEqual(ev('=SUMIF(B1:B7, "t", A1:A7)', **c), 10)
        self.assertEqual(ev('=SUMIF(A1:A7, "x", B1:B6)', **c), "#VALUE!")
        self.assertEqual(ev("=SUMIF(A1, 5, B5)", **c), "#DIV/0!")
        self.assertEqual(ev("=SUMIF(1, 5)"), "#VALUE!")
        self.assertEqual(ev("=COUNTIF(A1:A2)"), "#VALUE!")
        self.assertEqual(ev("=SUMIF(A1:A2)"), "#VALUE!")

    def test_sparse_and_names(self):
        s = sheet(A50000="1", B50000="9", C1="=SUMIF(k, 1, v)")
        s.define_name("k", "A1:A60000")
        s.define_name("v", "B1:B60000")
        self.assertEqual(s.get("C1"), 9)

    def test_cycle_in_range(self):
        c = dict(A1="=A1", A2="1")
        self.assertEqual(ev("=COUNTIF(A1:A2, 1)", **c), "#CYCLE!")
        self.assertEqual(ev("=IFERROR(SUMIF(A2, 1, A1), 0)", **c), "#CYCLE!")


if __name__ == "__main__":
    unittest.main()
