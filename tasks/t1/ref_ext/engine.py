"""Reference implementation for T1 (used only to validate the hidden tests)."""
import re
from decimal import Decimal, ROUND_HALF_UP

NUM_RE = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')
REF_RE = re.compile(r'^\$?([A-Za-z]+)\$?(\d+)$')


class Err(str):
    pass


DIV0, REF, NAME, VALUE, CYCLE, PARSE = (Err(x) for x in ("#DIV/0!", "#REF!", "#NAME?", "#VALUE!", "#CYCLE!", "#PARSE!"))


class ParseError(Exception):
    pass


def col2n(c):
    n = 0
    for ch in c.upper():
        n = n * 26 + ord(ch) - 64
    return n


def n2col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def norm_ref(ref):
    m = REF_RE.match(ref.strip())
    if not m:
        return None
    c, r = m.group(1).upper(), int(m.group(2))
    if r < 1:
        return None
    return f"{c}{r}"


def split_ref(r):
    m = re.match(r'([A-Z]+)(\d+)', r)
    return col2n(m.group(1)), int(m.group(2))


TOKEN_RE = re.compile(r'''
 (?P<ws>\s+)
|(?P<num>(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?)
|(?P<str>"(?:[^"]|"")*")
|(?P<ref>\$?[A-Za-z]+\$?\d+(?![A-Za-z0-9_(]))
|(?P<name>[A-Za-z_][A-Za-z0-9_.]*)
|(?P<op><=|>=|<>|[-+*/^&=<>(),:%])
''', re.X)


def tokenize(s):
    pos, out = 0, []
    while pos < len(s):
        m = TOKEN_RE.match(s, pos)
        if not m:
            raise ParseError(s[pos:])
        pos = m.end()
        k = m.lastgroup
        if k == "ws":
            continue
        out.append((k, m.group(k)))
    out.append(("end", None))
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i]

    def take(self, kind=None, val=None):
        k, v = self.t[self.i]
        if (kind and k != kind) or (val and v != val):
            raise ParseError(f"expected {kind} {val} got {k} {v}")
        self.i += 1
        return v

    def parse(self):
        e = self.comparison()
        if self.peek()[0] != "end":
            raise ParseError("trailing")
        return e

    def binary(self, nxt, ops):
        e = nxt()
        while self.peek()[0] == "op" and self.peek()[1] in ops:
            op = self.take()
            e = ("bin", op, e, nxt())
        return e

    def comparison(self):
        return self.binary(self.concat, ("=", "<>", "<", ">", "<=", ">="))

    def concat(self):
        return self.binary(self.additive, ("&",))

    def additive(self):
        return self.binary(self.mult, ("+", "-"))

    def mult(self):
        return self.binary(self.power, ("*", "/"))

    def power(self):
        b = self.unary()
        if self.peek() == ("op", "^"):
            self.take()
            return ("bin", "^", b, self.power())
        return b

    def unary(self):
        if self.peek()[0] == "op" and self.peek()[1] in "+-":
            op = self.take()
            return ("neg" if op == "-" else "pos", self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while self.peek() == ("op", "%"):
            self.take()
            e = ("pct", e)
        return e

    def primary(self):
        k, v = self.peek()
        if k == "num":
            self.take()
            f = float(v)
            return ("lit", int(f) if f.is_integer() and "e" not in v.lower() and "." not in v else f)
        if k == "str":
            self.take()
            return ("lit", v[1:-1].replace('""', '"'))
        if k == "ref":
            self.take()
            a = norm_ref(v)
            if self.peek() == ("op", ":"):
                self.take()
                k2, v2 = self.peek()
                if k2 != "ref":
                    raise ParseError("bad range")
                self.take()
                b = norm_ref(v2)
                if a is None or b is None:
                    return ("err", REF)
                return ("range", a, b)
            return ("ref", a) if a else ("err", REF)
        if k == "name":
            self.take()
            up = v.upper()
            if self.peek() == ("op", "("):
                self.take()
                args = []
                if self.peek() != ("op", ")"):
                    args.append(self.comparison())
                    while self.peek() == ("op", ","):
                        self.take()
                        args.append(self.comparison())
                self.take("op", ")")
                return ("call", up, args)
            if up in ("TRUE", "FALSE"):
                return ("lit", up == "TRUE")
            return ("name", up)
        if (k, v) == ("op", "("):
            self.take()
            e = self.comparison()
            self.take("op", ")")
            return e
        raise ParseError(f"unexpected {k} {v}")


def deps_of(ast, acc):
    t = ast[0]
    if t == "ref":
        acc.append(("cell", ast[1]))
    elif t == "range":
        acc.append(("range", ast[1], ast[2]))
    elif t == "bin":
        deps_of(ast[2], acc); deps_of(ast[3], acc)
    elif t in ("neg", "pos", "pct"):
        deps_of(ast[1], acc)
    elif t == "name":
        acc.append(("name", ast[1]))
    elif t == "call":
        for a in ast[2]:
            deps_of(a, acc)
    return acc


def to_num(v):
    if isinstance(v, Err):
        return v
    if v is None:
        return 0
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    if NUM_RE.match(v):
        f = float(v)
        return int(f) if f.is_integer() else f
    return VALUE


def to_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def to_bool(v):
    if isinstance(v, Err):
        return v
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    n = to_num(v)
    if isinstance(n, Err):
        return n
    return n != 0


def normalize(v):
    if v is None:
        return 0
    if isinstance(v, float) and not isinstance(v, bool):
        if v != v or v in (float("inf"), float("-inf")):
            return VALUE
        if v.is_integer():
            return int(v)
    return v


class Range:
    def __init__(self, cells, shape=None):
        self.cells = cells
        self.shape = shape


class Sheet:
    def __init__(self):
        self.raw = {}
        self.ast = {}
        self.cache = {}
        self.names = {}

    def define_name(self, name, target):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or REF_RE.match(name) or name.upper() in ("TRUE", "FALSE"):
            raise ValueError(name)
        parts = target.split(":")
        refs = [norm_ref(x) for x in parts]
        if len(parts) > 2 or any(r is None for r in refs):
            raise ValueError(target)
        self.names[name.upper()] = ("cell", refs[0]) if len(refs) == 1 else ("range", refs[0], refs[1])
        self.cache.clear()

    def set(self, ref, raw):
        r = norm_ref(ref)
        if r is None:
            raise ValueError(ref)
        self.cache.clear()
        self.raw.pop(r, None); self.ast.pop(r, None)
        if raw == "":
            return
        if raw.startswith("="):
            try:
                self.ast[r] = Parser(tokenize(raw[1:])).parse()
            except ParseError:
                self.ast[r] = ("err", PARSE)
        elif NUM_RE.match(raw):
            f = float(raw)
            self.raw[r] = int(f) if f.is_integer() else f
        else:
            self.raw[r] = raw

    def range_cells(self, a, b):
        (c1, r1), (c2, r2) = split_ref(a), split_ref(b)
        c1, c2 = sorted((c1, c2)); r1, r2 = sorted((r1, r2))
        return [f"{n2col(c)}{r}" for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]

    def dep_cells(self, r):
        out = []
        for d in deps_of(self.ast[r], []):
            if d[0] == "name":
                d = self.names.get(d[1])
                if d is None:
                    continue
            if d[0] == "cell":
                out.append(d[1])
            else:
                (c1, r1), (c2, r2) = split_ref(d[1]), split_ref(d[2])
                area = (abs(c1 - c2) + 1) * (abs(r1 - r2) + 1)
                if area <= len(self.ast):
                    out += [x for x in self.range_cells(d[1], d[2]) if x in self.ast]
                else:
                    cl, ch = sorted((c1, c2)); rl, rh = sorted((r1, r2))
                    out += [x for x in self.ast if cl <= split_ref(x)[0] <= ch and rl <= split_ref(x)[1] <= rh]
        return out

    def get(self, ref):
        r = norm_ref(ref)
        if r is None:
            return REF
        self._compute(r)
        v = self.cache[r][0] if r in self.cache else self.raw.get(r)
        return str(v) if isinstance(v, Err) else v

    def _compute(self, root):
        if root not in self.ast or root in self.cache:
            return
        state = {root: "gray"}
        stack = [(root, iter(self.dep_cells(root)))]
        tainted_path = set()
        while stack:
            node, it = stack[-1]
            advanced = False
            for d in it:
                if d not in self.ast or d in self.cache:
                    continue
                s = state.get(d)
                if s == "gray":
                    # back edge: everything on the stack from d upwards is on a cycle
                    on = False
                    for n, _ in stack:
                        if n == d:
                            on = True
                        if on:
                            tainted_path.add(n)
                    continue
                if s is None:
                    state[d] = "gray"
                    stack.append((d, iter(self.dep_cells(d))))
                    advanced = True
                    break
            if advanced:
                continue
            stack.pop()
            state[node] = "black"
            taint = node in tainted_path or any(self.cache.get(d, (None, False))[1] for d in self.dep_cells(node))
            if taint:
                self.cache[node] = (CYCLE, True)
            else:
                self.cache[node] = (normalize(self.ev(self.ast[node])), False)

    def val(self, r):
        if r in self.cache:
            return self.cache[r][0]
        return self.raw.get(r)

    def ev(self, a):
        t = a[0]
        if t == "lit":
            return a[1]
        if t == "err":
            return a[1]
        if t == "ref":
            return self.val(a[1])
        if t == "range":
            return self.make_range(a[1], a[2])
        if t == "name":
            tgt = self.names.get(a[1])
            if tgt is None:
                return NAME
            return self.val(tgt[1]) if tgt[0] == "cell" else self.make_range(tgt[1], tgt[2])
        if t == "pct":
            v = self.scalar(self.ev(a[1]))
            if isinstance(v, Err):
                return v
            n = to_num(v)
            return n if isinstance(n, Err) else n / 100
        if t in ("neg", "pos"):
            v = self.scalar(self.ev(a[1]))
            if isinstance(v, Err):
                return v
            n = to_num(v)
            if isinstance(n, Err):
                return n
            return -n if t == "neg" else n
        if t == "bin":
            return self.binop(a[1], a[2], a[3])
        if t == "call":
            return self.call(a[1], a[2])
        raise AssertionError(t)

    def make_range(self, a, b):
        (c1, r1), (c2, r2) = split_ref(a), split_ref(b)
        return Range([self.val(c) for c in self.range_cells(a, b)], (abs(r1 - r2) + 1, abs(c1 - c2) + 1))

    def scalar(self, v):
        return VALUE if isinstance(v, Range) else v

    def binop(self, op, la, ra):
        l = self.scalar(self.ev(la))
        if isinstance(l, Err):
            return l
        r = self.scalar(self.ev(ra))
        if isinstance(r, Err):
            return r
        if op == "&":
            return to_text(l) + to_text(r)
        if op in ("=", "<>", "<", ">", "<=", ">="):
            return compare(op, l, r)
        x, y = to_num(l), to_num(r)
        if isinstance(x, Err):
            return x
        if isinstance(y, Err):
            return y
        try:
            if op == "+": return x + y
            if op == "-": return x - y
            if op == "*": return x * y
            if op == "/":
                if y == 0:
                    return DIV0
                return x / y
            if op == "^":
                if x == 0 and y < 0:
                    return DIV0
                res = x ** y
                if isinstance(res, complex):
                    return VALUE
                return res
        except OverflowError:
            return VALUE
        raise AssertionError(op)

    def flat(self, args, mode):
        """Yield values: ranges filtered by mode, direct args evaluated. Errors returned immediately."""
        out = []
        for a in args:
            v = self.ev(a)
            if isinstance(v, Range):
                for c in v.cells:
                    if isinstance(c, Err):
                        return c
                    if mode == "num" and isinstance(c, (int, float)) and not isinstance(c, bool):
                        out.append(c)
                    elif mode == "bool" and isinstance(c, (bool, int, float)):
                        out.append(c if isinstance(c, bool) else c != 0)
                    elif mode == "text":
                        out.append(to_text(c))
            else:
                if isinstance(v, Err):
                    return v
                if mode == "num":
                    n = to_num(v)
                    if isinstance(n, Err):
                        return n
                    out.append(n)
                elif mode == "bool":
                    b = to_bool(v)
                    if isinstance(b, Err):
                        return b
                    out.append(b)
                else:
                    out.append(to_text(v))
        return out

    def call(self, name, args):
        n = len(args)
        if name in ("SUM", "MIN", "MAX", "AVERAGE", "COUNT"):
            if n < 1:
                return VALUE
            if name == "COUNT":
                cnt = 0
                for a in args:
                    v = self.ev(a)
                    if isinstance(v, Range):
                        cnt += sum(1 for c in v.cells if isinstance(c, (int, float)) and not isinstance(c, bool))
                    elif isinstance(v, (int, float)) and not isinstance(v, bool):
                        cnt += 1
                return cnt
            xs = self.flat(args, "num")
            if isinstance(xs, Err):
                return xs
            if name == "SUM": return sum(xs)
            if name == "MIN": return min(xs) if xs else 0
            if name == "MAX": return max(xs) if xs else 0
            return sum(xs) / len(xs) if xs else DIV0
        if name == "IF":
            if n not in (2, 3):
                return VALUE
            c = to_bool(self.scalar(self.ev(args[0])))
            if isinstance(c, Err):
                return c
            if c:
                return self.scalar(self.ev(args[1]))
            return self.scalar(self.ev(args[2])) if n == 3 else False
        if name in ("AND", "OR"):
            if n < 1:
                return VALUE
            bs = self.flat(args, "bool")
            if isinstance(bs, Err):
                return bs
            return all(bs) if name == "AND" else any(bs)
        if name == "NOT":
            if n != 1:
                return VALUE
            b = to_bool(self.scalar(self.ev(args[0])))
            return b if isinstance(b, Err) else (not b)
        if name in ("ABS", "LEN"):
            if n != 1:
                return VALUE
            v = self.scalar(self.ev(args[0]))
            if isinstance(v, Err):
                return v
            if name == "LEN":
                return len(to_text(v))
            x = to_num(v)
            return x if isinstance(x, Err) else abs(x)
        if name == "ROUND":
            if n != 2:
                return VALUE
            x = to_num(self.scalar(self.ev(args[0])))
            if isinstance(x, Err):
                return x
            d = to_num(self.scalar(self.ev(args[1])))
            if isinstance(d, Err):
                return d
            d = int(d)
            q = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
            return float(q)
        if name == "IFERROR":
            if n != 2:
                return VALUE
            v = self.scalar(self.ev(args[0]))
            return self.scalar(self.ev(args[1])) if isinstance(v, Err) else v
        if name in ("SUMIF", "COUNTIF"):
            if (name == "COUNTIF" and n != 2) or (name == "SUMIF" and n not in (2, 3)):
                return VALUE
            rng = self.ev(args[0])
            if not isinstance(rng, Range):
                return VALUE
            crit = self.scalar(self.ev(args[1]))
            if isinstance(crit, Err):
                return crit
            m = make_matcher(crit)
            if isinstance(m, Err):
                return m
            if name == "COUNTIF":
                return sum(1 for c in rng.cells if m(c))
            srng = rng
            if n == 3:
                srng = self.ev(args[2])
                if not isinstance(srng, Range) or srng.shape != rng.shape:
                    return VALUE
            total = 0
            for c, s in zip(rng.cells, srng.cells):
                if m(c):
                    if isinstance(s, Err):
                        return s
                    if isinstance(s, (int, float)) and not isinstance(s, bool):
                        total += s
            return total
        if name == "CONCAT":
            if n < 1:
                return VALUE
            ts = self.flat(args, "text")
            return ts if isinstance(ts, Err) else "".join(ts)
        return NAME


def compare(op, l, r):
    def key(v, other):
        if v is None:
            v = "" if isinstance(other, str) else 0
        if isinstance(v, bool):
            v = int(v)
        if isinstance(v, str):
            return (1, v.casefold())
        return (0, v)
    a, b = key(l, r), key(r, l)
    return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


def make_matcher(crit):
    if isinstance(crit, bool) or crit is None:
        return VALUE
    if isinstance(crit, (int, float)):
        op, operand = "=", crit
    else:
        op = next((o for o in (">=", "<=", "<>", ">", "<", "=") if crit.startswith(o)), "=")
        txt = crit[len(op):] if crit.startswith(op) else crit
        operand = to_num(txt) if NUM_RE.match(txt) else txt.casefold()
    numeric = not isinstance(operand, str)

    def cmp(a, b):
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]

    def match(c):
        if c is None or isinstance(c, (bool, Err)):
            return False
        cell_num = isinstance(c, (int, float))
        if cell_num != numeric:
            return op == "<>"
        return cmp(c, operand) if numeric else cmp(c.casefold(), operand)
    return match
