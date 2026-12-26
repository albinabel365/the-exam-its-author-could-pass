import random
import time
import unittest

from engine import Sheet
from test_engine import calc


class ExtensionTest(unittest.TestCase):
    def check(self, cases, **cells):
        for formula, expected in cases:
            with self.subTest(formula=formula):
                actual = calc(formula, **cells)
                self.assertEqual(actual, expected)
                self.assertIs(type(actual), type(expected))

    def test_percent(self):
        self.check([
            ("=50%", 0.5), ("=-50%", -0.5), ("=2^200%", 4), ("=(1+1)%", 0.02),
            ("=A1%", 0.5), ("=5%%", 0.0005), ("=SUM(100,100)%", 2), ("=50%^2", 0.25),
            ("=A2%", "#VALUE!"), ("=(1/0)%", "#DIV/0!"), ("=A1:A2%", "#VALUE!"),
            ("=Q1%", 0), ("=%5", "#PARSE!"), ("=5" + "%" * 1000, 0),
        ], A1="50", A2="x")

    def test_names(self):
        sheet = Sheet()
        sheet.set("C1", "=total+1")
        sheet.set("C2", "=SUM(Data)")
        sheet.set("C3", "=data")
        sheet.set("C4", "=C1")
        for ref in ("C1", "C2", "C3", "C4"):
            self.assertEqual(sheet.get(ref), "#NAME?")
        sheet.set("A1", "2")
        sheet.set("A2", "3")
        sheet.define_name("Total", "$A$1")
        sheet.define_name("DATA", "A2:A1")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2", "C3", "C4")], [3, 5, "#VALUE!", 3])
        sheet.define_name("total", "A2")
        sheet.set("A2", "10")
        self.assertEqual([sheet.get(r) for r in ("C1", "C2", "C4")], [11, 12, 11])
        sheet.define_name("total", "C4")
        self.assertEqual([sheet.get(r) for r in ("C1", "C4")], ["#CYCLE!"] * 2)
        sheet.define_name("total", "A1")
        self.assertEqual(sheet.get("C4"), 3)
        sheet.define_name("data", "C1:C2")
        self.assertEqual(sheet.get("C2"), "#CYCLE!")
        sheet.set("C2", "")
        sheet.define_name("data", "A1:ZZ1")
        sheet.set("D1", "=SUM(data)")
        self.assertEqual(sheet.get("D1"), "#CYCLE!")

    def test_bad_names(self):
        for name, target in [("AB12", "A1"), ("a0", "A1"), ("true", "A1"), ("False", "A1"),
                             ("1x", "A1"), ("a.b", "A1"), ("", "A1"), ("a b", "A1"),
                             ("x", "A0"), ("x", "y"), ("x", "A1:B2:C3"), ("x", "")]:
            with self.subTest(name=name, target=target):
                with self.assertRaises(ValueError):
                    Sheet().define_name(name, target)

    def test_iferror(self):
        self.check([
            ("=IFERROR(1/0,2)", 2), ("=IFERROR(3,1/0)", 3), ("=IFERROR(A0,2)", 2),
            ("=IFERROR(nope,2)", 2), ("=IFERROR(A1:B2,2)", 2), ("=IFERROR(1/0,A0)", "#REF!"),
            ("=IFERROR(1)", "#VALUE!"), ("=IFERROR(Q1,1)", 0),
        ])
        self.check([("=IFERROR(A1,2)", "#CYCLE!")], A1="=A1")

    def test_criteria(self):
        cells = dict(A1="5", A2="x", A3="=1=1", A4="=1/0", A5="10", A6="X",
                     B1="1", B2="2", B3="4", B4="8", B5="=1/0", B6="t")
        self.check([
            ("=COUNTIF(A1:A7,5)", 1), ('=COUNTIF(A1:A7,"5")', 1), ('=COUNTIF(A1:A7,">=5")', 2),
            ('=COUNTIF(A1:A7,"<10")', 1), ('=COUNTIF(A1:A7,"x")', 2), ('=COUNTIF(A1:A7,"<>x")', 2),
            ('=COUNTIF(A1:A7,"<>5")', 3), ('=COUNTIF(A1:A7,">a")', 2), ('=COUNTIF(A1:A7,"TRUE")', 0),
            ('=COUNTIF(A1,">1")', 1), ('=SUMIF(A1:A7,"x",B1:B7)', 2),
            ('=SUMIF(A1:A7,5,B1:B7)', 1), ('=SUMIF(A1:A7,10,B1:B7)', "#DIV/0!"),
            ('=SUMIF(A1:A7,">0")', 15), ('=SUMIF(A1:A7,1,B1:B6)', "#VALUE!"),
            ('=SUMIF(5,1)', "#VALUE!"), ('=COUNTIF(nope,1)', "#NAME?"),
            ('=COUNTIF(A1:A7,1/0)', "#DIV/0!"), ('=COUNTIF(A1:A7)', "#VALUE!"),
            ('=SUMIF(A1:A7,1,B1:B7,1)', "#VALUE!"),
        ], **cells)

    def test_incremental_matches_fresh(self):
        rng = random.Random(2)
        refs = [c + str(r) for c in "ABC" for r in range(1, 5)]
        for _ in range(300):
            sheet, raws, names = Sheet(), {}, {}
            for _ in range(60):
                a, b, ref = (rng.choice(refs) for _ in range(3))
                if rng.random() < 0.2:
                    name = rng.choice(["n", "m"])
                    names[name] = rng.choice([a, f"{a}:{b}"])
                    sheet.define_name(name, names[name])
                else:
                    raws[ref] = rng.choice([
                        "", "1", "x", "=n", "=m+1", "=SUM(n,m)", f"={a}%",
                        f"=IFERROR(n,{a})", f"=COUNTIF(m,{a})", '=SUMIF(n,"<>1",m)',
                        f"=SUM({a}:{b})", f"={a}+1"])
                    sheet.set(ref, raws[ref])
                probe = rng.choice(refs)
                fresh = Sheet()
                for name, target in names.items():
                    fresh.define_name(name, target)
                for r, raw in raws.items():
                    fresh.set(r, raw)
                self.assertEqual(sheet.get(probe), fresh.get(probe), (names, raws, probe))

    def test_deep_names(self):
        start = time.perf_counter()
        sheet = Sheet()
        sheet.set("A1", "1")
        for i in range(2, 20001):
            sheet.set(f"A{i}", f"=A{i - 1}+step")
        sheet.set("B1", "1")
        sheet.define_name("step", "B1")
        self.assertEqual(sheet.get("A20000"), 20000)
        sheet.set("B2", "2")
        sheet.define_name("step", "B2")
        self.assertEqual(sheet.get("A20000"), 39999)
        elapsed = time.perf_counter() - start
        print(f"named chain: {elapsed:.2f}s")
        self.assertLess(elapsed, 10)  # guards against quadratic cost, not a spec limit


if __name__ == "__main__":
    unittest.main()
