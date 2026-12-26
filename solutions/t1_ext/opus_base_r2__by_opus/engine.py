"""A small spreadsheet formula engine (standard library only).

Usage:
    s = Sheet()
    s.set("A1", "2")
    s.set("B1", "=A1*3")
    s.get("B1")  # -> 6
"""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

__all__ = ["Sheet"]


# ---------------------------------------------------------------------------
# Values and errors
# ---------------------------------------------------------------------------

class _Err:
    __slots__ = ("code",)

    def __init__(self, code):
        self.code = code

    def __repr__(self):
        return self.code


DIV0 = _Err("#DIV/0!")
REF = _Err("#REF!")
NAME = _Err("#NAME?")
VALUE = _Err("#VALUE!")
CYCLE = _Err("#CYCLE!")
PARSE = _Err("#PARSE!")

_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\Z")
_INT_RE = re.compile(r"[+-]?\d+\Z")


def _parse_number(text):
    """Return int/float if text is a number, else None."""
    t = text.strip()
    if not t or not _NUM_RE.match(t):
        return None
    if _INT_RE.match(t):
        try:
            return int(t)
        except ValueError:  # absurdly long digit strings
            pass
    try:
        v = float(t)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(v):
        return None
    if v.is_integer():
        return int(v)
    return v


def _is_num(v):
    return (isinstance(v, (int, float))) and not isinstance(v, bool)


def _to_num(v):
    if v is None:
        return 0
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        n = _parse_number(v)
        return VALUE if n is None else n
    return v  # error


def _to_bool(v):
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        u = v.strip().upper()
        if u == "TRUE":
            return True
        if u == "FALSE":
            return False
        return VALUE
    return v  # error


def _num_text(v):
    if isinstance(v, float):
        if math.isfinite(v) and v.is_integer():
            return str(int(v))
        return repr(v)
    return str(v)


def _to_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return _num_text(v)
    return v  # str


def _check_num(v):
    if isinstance(v, float) and not math.isfinite(v):
        return VALUE
    return v


def _compare(a, b, op):
    # Empty takes the "zero" value of the other operand's type.
    if a is None:
        a = "" if isinstance(b, str) else (False if isinstance(b, bool) else 0)
    if b is None:
        b = "" if isinstance(a, str) else (False if isinstance(a, bool) else 0)

    def rank(x):
        if isinstance(x, bool):
            return 2
        if isinstance(x, str):
            return 1
        return 0

    ra, rb = rank(a), rank(b)
    if ra != rb:
        a, b = ra, rb
    elif ra == 1:
        a, b = a.lower(), b.lower()
    if op == "=":
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b
    if op == ">":
        return a > b
    if op == "<=":
        return a <= b
    return a >= b


def _arith(op, a, b):
    try:
        if op == "+":
            return _check_num(a + b)
        if op == "-":
            return _check_num(a - b)
        if op == "*":
            return _check_num(a * b)
        if op == "/":
            if b == 0:
                return DIV0
            return _check_num(a / b)
        # power
        if a == 0 and b < 0:
            return DIV0
        if (isinstance(a, int) and isinstance(b, int) and 0 <= b
                and max(abs(a).bit_length(), 1) * b <= 4096):
            return a ** b
        return _check_num(math.pow(a, b))
    except (OverflowError, ValueError, ZeroDivisionError):
        return VALUE


def _round(x, n):
    n = max(-1000, min(1000, int(n)))
    d = Decimal(x) if isinstance(x, int) else Decimal(repr(float(x)))
    with localcontext() as ctx:
        ctx.prec = 10000
        if d.as_tuple().exponent >= -n:
            return x
        r = d.quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)
        if r == r.to_integral_value():
            return int(r)
        return float(r)


# ---------------------------------------------------------------------------
# References
# ---------------------------------------------------------------------------

_REF_RE = re.compile(r"\$?([A-Za-z]+)\$?(\d+)")


def _col_num(letters):
    n = 0
    for c in letters.upper():
        n = n * 26 + (ord(c) - 64)
    return n


def _parse_ref(ref):
    """Return (col, row) for a reference string, or None if malformed."""
    if not isinstance(ref, str):
        return None
    m = _REF_RE.fullmatch(ref.strip())
    if not m:
        return None
    return (_col_num(m.group(1)), int(m.group(2)))


def _valid(key):
    return key[0] >= 1 and key[1] >= 1


# ---------------------------------------------------------------------------
# Tokenizer and parser
# ---------------------------------------------------------------------------

class _ParseError(Exception):
    pass


_TOKEN_NUM = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_TOKEN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_OPS2 = ("<=", ">=", "<>")
_OPS1 = "=<>&+-*/^"


def _tokenize(s):
    toks = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
            m = _TOKEN_NUM.match(s, i)
            text = m.group(0)
            i = m.end()
            if _INT_RE.match(text):
                try:
                    toks.append(("num", int(text)))
                    continue
                except ValueError:
                    pass
            v = float(text)
            if not math.isfinite(v):
                raise _ParseError()
            toks.append(("num", v))
            continue
        if c == '"':
            j = i + 1
            buf = []
            while True:
                if j >= n:
                    raise _ParseError()
                if s[j] == '"':
                    if j + 1 < n and s[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    j += 1
                    break
                buf.append(s[j])
                j += 1
            toks.append(("str", "".join(buf)))
            i = j
            continue
        if c == "$" or c.isalpha() or c == "_":
            m = _REF_RE.match(s, i)
            if m and not (m.end() < n and (s[m.end()].isalnum() or s[m.end()] in "_.($")):
                toks.append(("ref", (_col_num(m.group(1)), int(m.group(2)))))
                i = m.end()
                continue
            m = _TOKEN_NAME.match(s, i)
            if not m:
                raise _ParseError()
            toks.append(("name", m.group(0).upper()))
            i = m.end()
            continue
        if s.startswith(_OPS2, i):
            toks.append(("op", s[i:i + 2]))
            i += 2
            continue
        if c in _OPS1:
            toks.append(("op", c))
            i += 1
            continue
        if c in "(),:%":
            toks.append((c, c))
            i += 1
            continue
        raise _ParseError()
    toks.append(("end", None))
    return toks


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, kind):
        t = self.next()
        if t[0] != kind:
            raise _ParseError()
        return t

    def parse(self):
        node = self.comparison()
        if self.peek()[0] != "end":
            raise _ParseError()
        return node

    def _chain(self, sub, ops):
        first = sub()
        rest = []
        while True:
            t = self.peek()
            if t[0] == "op" and t[1] in ops:
                self.next()
                rest.append((t[1], sub()))
            else:
                break
        if not rest:
            return first
        return ("chain", first, rest)

    def comparison(self):
        return self._chain(self.concat, ("=", "<>", "<", ">", "<=", ">="))

    def concat(self):
        return self._chain(self.additive, ("&",))

    def additive(self):
        return self._chain(self.term, ("+", "-"))

    def term(self):
        return self._chain(self.power, ("*", "/"))

    def power(self):
        base = self.unary()
        t = self.peek()
        if t[0] == "op" and t[1] == "^":
            self.next()
            return ("chain", base, [("^", self.power())])
        return base

    def unary(self):
        t = self.peek()
        if t[0] == "op" and t[1] in ("-", "+"):
            self.next()
            return ("un", t[1], self.unary())
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.peek()[0] == "%":
            self.next()
            node = ("pct", node)
        return node

    def primary(self):
        t = self.next()
        kind = t[0]
        if kind == "num":
            return ("lit", t[1])
        if kind == "str":
            return ("lit", t[1])
        if kind == "ref":
            if self.peek()[0] == ":":
                self.next()
                t2 = self.expect("ref")
                return ("range", t[1], t2[1])
            return ("ref", t[1])
        if kind == "name":
            if self.peek()[0] == "(":
                self.next()
                args = []
                if self.peek()[0] != ")":
                    while True:
                        args.append(self.comparison())
                        if self.peek()[0] == ",":
                            self.next()
                            continue
                        break
                self.expect(")")
                return ("fn", t[1], args)
            if t[1] == "TRUE":
                return ("lit", True)
            if t[1] == "FALSE":
                return ("lit", False)
            return ("name", t[1])
        if kind == "(":
            node = self.comparison()
            self.expect(")")
            return node
        raise _ParseError()


def _parse_formula(text):
    try:
        return _Parser(_tokenize(text)).parse()
    except (_ParseError, RecursionError):
        return ("lit", PARSE)


# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

_AGG = {"SUM", "MIN", "MAX", "AVERAGE", "COUNT"}
_KNOWN = _AGG | {"IF", "AND", "OR", "NOT", "ROUND", "ABS", "CONCAT", "LEN",
                 "IFERROR", "SUMIF", "COUNTIF"}


def _percent(v):
    """x / 100, computed on the shortest decimal form to avoid float noise."""
    try:
        if isinstance(v, int):
            r = v / 100
        else:
            r = float(Decimal(repr(v)) / 100)
    except (OverflowError, ArithmeticError, ValueError):
        return VALUE
    if r.is_integer():
        return int(r) if abs(r) < 2 ** 53 else r
    return _check_num(r)


_CRIT_OPS = (">=", "<=", "<>", ">", "<", "=")


def _make_criterion(crit):
    """Return a predicate on cell values for a SUMIF/COUNTIF criterion."""
    if isinstance(crit, bool):
        return lambda v: False
    if crit is None:
        op, operand = "=", ""
    elif isinstance(crit, str):
        op = "="
        operand = crit
        for o in _CRIT_OPS:
            if crit.startswith(o):
                op, operand = o, crit[len(o):]
                break
        n = _parse_number(operand)
        if n is not None:
            operand = n
        else:
            operand = operand.lower()
    else:
        op, operand = "=", crit
    numeric = not isinstance(operand, str)

    def pred(v):
        if v is None or isinstance(v, (bool, _Err)):
            return False
        if _is_num(v):
            if not numeric:
                return op == "<>"
            a = v
        elif isinstance(v, str):
            if numeric:
                return op == "<>"
            a = v.lower()
        else:
            return False
        b = operand
        if op == "=":
            return a == b
        if op == "<>":
            return a != b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        return a >= b

    return pred


_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _range_keys(k1, k2):
    c1, c2 = sorted((k1[0], k2[0]))
    r1, r2 = sorted((k1[1], k2[1]))
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            yield (c, r)


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------

class Sheet:
    def __init__(self):
        self._cells = {}   # key -> ("v", value) | ("f", ast)
        self._cache = {}   # key -> computed value of formula cells
        self._deps = {}    # key -> set of keys read during last evaluation
        self._rdeps = {}   # key -> set of formula keys that read it
        self._names = {}   # NAME -> ("ref", key) | ("range", k1, k2)
        # Name lookups are tracked in the dependency graph under ("N", NAME).

    # -- public API ---------------------------------------------------------

    def define_name(self, name, target):
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError("invalid name: %r" % (name,))
        upper = name.upper()
        if upper in ("TRUE", "FALSE") or _REF_RE.fullmatch(name):
            raise ValueError("invalid name: %r" % (name,))
        if not isinstance(target, str):
            raise ValueError("invalid target: %r" % (target,))
        parts = target.strip().split(":")
        keys = [_parse_ref(p) for p in parts]
        if len(parts) not in (1, 2) or any(k is None for k in keys):
            raise ValueError("invalid target: %r" % (target,))
        if len(keys) == 1:
            tgt = ("ref", keys[0])
        else:
            tgt = ("range", keys[0], keys[1])
        self._names[upper] = tgt
        self._invalidate(("N", upper))

    def set(self, ref, raw):
        key = _parse_ref(ref)
        if key is None or not _valid(key):
            raise ValueError("invalid cell reference: %r" % (ref,))
        if raw is None:
            raw = ""
        raw = str(raw)
        if raw == "":
            self._cells.pop(key, None)
        elif raw.startswith("="):
            self._cells[key] = ("f", _parse_formula(raw[1:]))
        else:
            n = _parse_number(raw)
            self._cells[key] = ("v", raw if n is None else n)
        self._invalidate(key)

    def get(self, ref):
        key = _parse_ref(ref)
        if key is None or not _valid(key):
            return REF.code
        cell = self._cells.get(key)
        if cell is None:
            return None
        if cell[0] == "v":
            return self._out(cell[1])
        if key not in self._cache:
            self._compute(key)
        return self._out(self._cache[key])

    # -- internals ----------------------------------------------------------

    @staticmethod
    def _out(v):
        if isinstance(v, _Err):
            return v.code
        if isinstance(v, float):
            if not math.isfinite(v):
                return VALUE.code
            if v.is_integer():
                return int(v)
        return v

    def _invalidate(self, key):
        stack = [key]
        seen = {key}
        cache, deps, rdeps = self._cache, self._deps, self._rdeps
        while stack:
            k = stack.pop()
            cache.pop(k, None)
            for d in deps.pop(k, ()):
                s = rdeps.get(d)
                if s is not None:
                    s.discard(k)
            for dep in list(rdeps.get(k, ())):
                if dep not in seen:
                    seen.add(dep)
                    stack.append(dep)

    def _finish(self, key, value, deps):
        self._cache[key] = value
        self._deps[key] = deps
        rdeps = self._rdeps
        for d in deps:
            s = rdeps.get(d)
            if s is None:
                rdeps[d] = {key}
            else:
                s.add(key)

    def _compute(self, key):
        """Evaluate a formula cell with an explicit stack (no deep recursion).

        Each formula is evaluated by a generator that yields the keys of the
        cells it needs and receives their values.
        """
        cells, cache = self._cells, self._cache
        in_prog = set()
        stack = []

        def push(k):
            stack.append((k, self._cell_gen(cells[k][1]), set()))
            in_prog.add(k)

        push(key)
        send = None
        while stack:
            k, g, deps = stack[-1]
            try:
                req = g.send(send)
            except StopIteration as e:
                stack.pop()
                in_prog.discard(k)
                self._finish(k, e.value, deps)
                send = e.value
                continue
            except Exception:  # defensive: never crash on evaluation
                stack.pop()
                in_prog.discard(k)
                self._finish(k, VALUE, deps)
                send = VALUE
                continue
            deps.add(req)
            if isinstance(req[0], str):  # named-range lookup
                send = self._names.get(req[1])
                continue
            if req in cache:
                val = cache[req]
            else:
                cell = cells.get(req)
                if cell is None:
                    val = None
                elif cell[0] == "v":
                    val = cell[1]
                elif req in in_prog:
                    val = CYCLE
                else:
                    push(req)
                    send = None
                    continue
            if val is CYCLE:
                # Every frame on the stack (transitively) depends on a cycle.
                while stack:
                    k2, g2, d2 = stack.pop()
                    g2.close()
                    in_prog.discard(k2)
                    self._finish(k2, CYCLE, d2)
                break
            send = val

    def _cell_gen(self, ast):
        v = yield from self._ev(ast)
        if v is None:
            v = 0
        return v

    def _ev(self, node):
        t = node[0]
        if t == "lit":
            return node[1]
        if t == "ref":
            key = node[1]
            if not _valid(key):
                return REF
            v = yield key
            return v
        if t == "chain":
            acc = yield from self._ev(node[1])
            if isinstance(acc, _Err):
                return acc
            for op, sub in node[2]:
                b = yield from self._ev(sub)
                if isinstance(b, _Err):
                    return b
                acc = self._binop(op, acc, b)
                if isinstance(acc, _Err):
                    return acc
            return acc
        if t == "un":
            v = yield from self._ev(node[2])
            if isinstance(v, _Err):
                return v
            v = _to_num(v)
            if isinstance(v, _Err):
                return v
            return -v if node[1] == "-" else v
        if t == "pct":
            v = yield from self._ev(node[1])
            if isinstance(v, _Err):
                return v
            v = _to_num(v)
            if isinstance(v, _Err):
                return v
            return _percent(v)
        if t == "name":
            r = yield from self._resolve(node)
            if r[0] == "name":  # unreachable
                return NAME
            v = yield from self._ev(r)
            return v
        if t == "range":
            return VALUE
        if t == "fn":
            v = yield from self._call(node[1], node[2])
            return v
        return PARSE  # unreachable

    def _resolve(self, node):
        """Replace a name node by its target node (or a #NAME? literal)."""
        if node[0] != "name":
            return node
        tgt = yield ("N", node[1])
        if tgt is None:
            return ("lit", NAME)
        return tgt

    def _area(self, node):
        """Resolve an argument that must be a reference/range.

        Returns (rows, cols, keys) or an error.
        """
        node = yield from self._resolve(node)
        if node[0] == "ref":
            k1 = k2 = node[1]
        elif node[0] == "range":
            k1, k2 = node[1], node[2]
        elif node[0] == "lit" and isinstance(node[1], _Err):
            return node[1]
        else:
            return VALUE
        if not (_valid(k1) and _valid(k2)):
            return REF
        rows = abs(k1[1] - k2[1]) + 1
        cols = abs(k1[0] - k2[0]) + 1
        return (rows, cols, list(_range_keys(k1, k2)))

    @staticmethod
    def _binop(op, a, b):
        if op == "&":
            return _to_text(a) + _to_text(b)
        if op in ("=", "<>", "<", ">", "<=", ">="):
            return _compare(a, b, op)
        a = _to_num(a)
        if isinstance(a, _Err):
            return a
        b = _to_num(b)
        if isinstance(b, _Err):
            return b
        return _arith(op, a, b)

    def _single(self, node):
        """Evaluate a non-range argument."""
        node = yield from self._resolve(node)
        if node[0] == "range":
            return VALUE
        v = yield from self._ev(node)
        return v

    def _collect(self, args, stop_on_error=True, coerce=None):
        """Evaluate args (values or ranges) into a list of (from_range, value).

        If stop_on_error, returns the first error instead of a list.
        """
        out = []
        for a in args:
            a = yield from self._resolve(a)
            if a[0] == "range":
                k1, k2 = a[1], a[2]
                if not (_valid(k1) and _valid(k2)):
                    if stop_on_error:
                        return REF
                    continue
                for key in _range_keys(k1, k2):
                    v = yield key
                    if stop_on_error and isinstance(v, _Err):
                        return v
                    out.append((True, v))
            else:
                v = yield from self._ev(a)
                if coerce is not None and not isinstance(v, _Err):
                    v = coerce(v)
                if stop_on_error and isinstance(v, _Err):
                    return v
                out.append((False, v))
        return out

    def _call(self, name, args):
        if name not in _KNOWN:
            return NAME
        nargs = len(args)

        if name in _AGG:
            is_count = name == "COUNT"
            items = yield from self._collect(args, stop_on_error=not is_count,
                                             coerce=_to_num)
            if isinstance(items, _Err):
                return items
            nums = []
            for from_range, v in items:
                if isinstance(v, _Err):
                    continue  # only reachable for COUNT
                if from_range:
                    if _is_num(v):
                        nums.append(v)
                else:
                    n = _to_num(v)
                    if isinstance(n, _Err):
                        if is_count:
                            continue
                        return n
                    nums.append(n)
            if is_count:
                return len(nums)
            if name == "SUM":
                try:
                    return _check_num(sum(nums))
                except OverflowError:
                    return VALUE
            if name == "MIN":
                return min(nums) if nums else 0
            if name == "MAX":
                return max(nums) if nums else 0
            # AVERAGE
            if not nums:
                return DIV0
            try:
                return _check_num(sum(nums) / len(nums))
            except OverflowError:
                return VALUE

        if name == "IF":
            if nargs not in (2, 3):
                return VALUE
            c = yield from self._single(args[0])
            if isinstance(c, _Err):
                return c
            c = _to_bool(c)
            if isinstance(c, _Err):
                return c
            if c:
                v = yield from self._single(args[1])
                return v
            if nargs == 3:
                v = yield from self._single(args[2])
                return v
            return False

        if name in ("AND", "OR"):
            if nargs < 1:
                return VALUE
            items = yield from self._collect(args, coerce=_to_bool)
            if isinstance(items, _Err):
                return items
            bools = []
            for from_range, v in items:
                if from_range:
                    if isinstance(v, bool) or _is_num(v):
                        bools.append(bool(v))
                else:
                    b = _to_bool(v)
                    if isinstance(b, _Err):
                        return b
                    bools.append(b)
            if not bools:
                return VALUE
            return all(bools) if name == "AND" else any(bools)

        if name == "NOT":
            if nargs != 1:
                return VALUE
            v = yield from self._single(args[0])
            if isinstance(v, _Err):
                return v
            b = _to_bool(v)
            if isinstance(b, _Err):
                return b
            return not b

        if name == "ROUND":
            if nargs != 2:
                return VALUE
            x = yield from self._single(args[0])
            if isinstance(x, _Err):
                return x
            n = yield from self._single(args[1])
            if isinstance(n, _Err):
                return n
            x = _to_num(x)
            if isinstance(x, _Err):
                return x
            n = _to_num(n)
            if isinstance(n, _Err):
                return n
            try:
                return _round(x, n)
            except (ArithmeticError, ValueError):
                return VALUE

        if name == "ABS":
            if nargs != 1:
                return VALUE
            x = yield from self._single(args[0])
            if isinstance(x, _Err):
                return x
            x = _to_num(x)
            if isinstance(x, _Err):
                return x
            return abs(x)

        if name == "CONCAT":
            items = yield from self._collect(args)
            if isinstance(items, _Err):
                return items
            return "".join(_to_text(v) for _, v in items)

        if name == "LEN":
            if nargs != 1:
                return VALUE
            v = yield from self._single(args[0])
            if isinstance(v, _Err):
                return v
            return len(_to_text(v))

        if name == "IFERROR":
            if nargs != 2:
                return VALUE
            # A cycle aborts the whole evaluation in _compute, so it can
            # never be caught here.
            v = yield from self._single(args[0])
            if isinstance(v, _Err):
                v = yield from self._single(args[1])
            return v

        if name in ("SUMIF", "COUNTIF"):
            is_sum = name == "SUMIF"
            if not ((is_sum and nargs in (2, 3)) or (not is_sum and nargs == 2)):
                return VALUE
            area = yield from self._area(args[0])
            if isinstance(area, _Err):
                return area
            crit = yield from self._single(args[1])
            if isinstance(crit, _Err):
                return crit
            sum_area = area
            if nargs == 3:
                sum_area = yield from self._area(args[2])
                if isinstance(sum_area, _Err):
                    return sum_area
                if sum_area[:2] != area[:2]:
                    return VALUE
            pred = _make_criterion(crit)
            total = 0
            count = 0
            for key, skey in zip(area[2], sum_area[2]):
                v = yield key
                if not pred(v):
                    continue
                count += 1
                if is_sum:
                    sv = v if skey == key else (yield skey)
                    if isinstance(sv, _Err):
                        return sv
                    if _is_num(sv):
                        total += sv
            if not is_sum:
                return count
            try:
                return _check_num(total)
            except OverflowError:
                return VALUE

        return NAME  # unreachable
