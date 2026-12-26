"""A small spreadsheet formula engine (standard library only)."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

__all__ = ["Sheet"]

# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------


class _Empty:
    __slots__ = ()

    def __repr__(self):
        return "EMPTY"


EMPTY = _Empty()


class ErrV:
    """An error value stored in a cell."""

    __slots__ = ("code",)

    def __init__(self, code):
        self.code = code

    def __repr__(self):
        return "ErrV(%s)" % self.code


DIV0 = "#DIV/0!"
REF = "#REF!"
NAME = "#NAME?"
VALUE = "#VALUE!"
CYCLE = "#CYCLE!"
PARSE = "#PARSE!"


class FE(Exception):
    """Formula error raised during evaluation."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Need(Exception):
    """Raised when evaluation needs formula cells that are not computed yet."""

    def __init__(self, keys):
        super().__init__()
        self.keys = keys


class ParseError(Exception):
    pass


_NUM_RE = re.compile(r"\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*\Z")
_REF_RE = re.compile(r"\$?([A-Za-z]+)\$?([0-9]+)\Z")


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _parse_number_text(s):
    """Return int/float if s parses as a number, else None."""
    if not _NUM_RE.match(s):
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    if not math.isfinite(f):
        return None
    t = s.strip().lstrip("+-")
    if re.fullmatch(r"\d+", t):
        return int(s.strip())
    return _norm(f)


def _norm(v):
    """Integral floats become ints."""
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return v


def _col_to_num(letters):
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def _parse_ref(text):
    """Return (col, row) key or None if invalid."""
    m = _REF_RE.match(text.strip())
    if not m:
        return None
    row = int(m.group(2))
    if row < 1:
        return None
    return (_col_to_num(m.group(1)), row)


# ---------------------------------------------------------------------------
# Coercions
# ---------------------------------------------------------------------------


def to_num(v):
    if isinstance(v, bool):
        return int(v)
    if _is_num(v):
        return v
    if v is EMPTY:
        return 0
    if isinstance(v, str):
        n = _parse_number_text(v)
        if n is None:
            raise FE(VALUE)
        return n
    if isinstance(v, ErrV):
        raise FE(v.code)
    raise FE(VALUE)


def to_bool(v):
    if isinstance(v, bool):
        return v
    if _is_num(v):
        return v != 0
    if v is EMPTY:
        return False
    if isinstance(v, str):
        u = v.strip().upper()
        if u == "TRUE":
            return True
        if u == "FALSE":
            return False
        raise FE(VALUE)
    if isinstance(v, ErrV):
        raise FE(v.code)
    raise FE(VALUE)


def fmt_num(v):
    if isinstance(v, int):
        return str(v)
    if v.is_integer() and abs(v) < 1e21:
        return str(int(v))
    return repr(v)


def to_text(v):
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if v is EMPTY:
        return ""
    if _is_num(v):
        return fmt_num(v)
    if isinstance(v, ErrV):
        raise FE(v.code)
    raise FE(VALUE)


def _check_num(x):
    if isinstance(x, float) and not math.isfinite(x):
        raise FE(VALUE)
    return x


def _compare(op, a, b):
    # Empty takes the "zero value" of the other side's type.
    if a is EMPTY:
        a = "" if isinstance(b, str) else (False if isinstance(b, bool) else 0)
    if b is EMPTY:
        b = "" if isinstance(a, str) else (False if isinstance(a, bool) else 0)

    def rank(v):
        if isinstance(v, bool):
            return 2
        if isinstance(v, str):
            return 1
        return 0

    ra, rb = rank(a), rank(b)
    if ra != rb:
        x, y = ra, rb
    elif ra == 1:
        x, y = a.lower(), b.lower()
    else:
        x, y = a, b
    if op == "=":
        return x == y
    if op == "<>":
        return x != y
    if op == "<":
        return x < y
    if op == ">":
        return x > y
    if op == "<=":
        return x <= y
    if op == ">=":
        return x >= y
    raise FE(VALUE)


# ---------------------------------------------------------------------------
# Tokenizer / parser
# ---------------------------------------------------------------------------

_TOK_NUM = re.compile(r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_TOK_REF = re.compile(r"(\$?)([A-Za-z]+)(\$?)([0-9]+)")
_TOK_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_WORDCH = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.")


def _tokenize(s):
    toks = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
            m = _TOK_NUM.match(s, i)
            end = m.end()
            if end < n and (s[end].isalpha() or s[end] in "_$"):
                raise ParseError("bad number")
            toks.append(("NUM", m.group(0)))
            i = end
            continue
        if c == '"':
            j = i + 1
            buf = []
            while True:
                if j >= n:
                    raise ParseError("unterminated string")
                if s[j] == '"':
                    if j + 1 < n and s[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    j += 1
                    break
                buf.append(s[j])
                j += 1
            toks.append(("STR", "".join(buf)))
            i = j
            continue
        if c.isalpha() or c == "_" or c == "$":
            m = _TOK_REF.match(s, i)
            if m and (m.end() >= n or s[m.end()] not in _WORDCH):
                has_dollar = bool(m.group(1) or m.group(3))
                k = m.end()
                while k < n and s[k].isspace():
                    k += 1
                if not has_dollar and k < n and s[k] == "(":
                    toks.append(("FUNC", m.group(0)))
                else:
                    row = int(m.group(4))
                    key = (_col_to_num(m.group(2)), row) if row >= 1 else None
                    toks.append(("REF", key))
                i = m.end()
                continue
            if c == "$":
                raise ParseError("bad $")
            m = _TOK_NAME.match(s, i)
            name = m.group(0)
            k = m.end()
            while k < n and s[k].isspace():
                k += 1
            if k < n and s[k] == "(":
                toks.append(("FUNC", name))
            else:
                toks.append(("NAME", name))
            i = m.end()
            continue
        two = s[i:i + 2]
        if two in ("<=", ">=", "<>"):
            toks.append(("OP", two))
            i += 2
            continue
        if c in "=<>&+-*/^(),:%":
            toks.append(("OP", c))
            i += 1
            continue
        raise ParseError("bad char %r" % c)
    toks.append(("END", None))
    return toks


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    def peek(self):
        return self.toks[self.pos]

    def next(self):
        t = self.toks[self.pos]
        self.pos += 1
        return t

    def is_op(self, *ops):
        t = self.toks[self.pos]
        return t[0] == "OP" and t[1] in ops

    def expect_op(self, op):
        t = self.next()
        if t[0] != "OP" or t[1] != op:
            raise ParseError("expected %s" % op)

    def parse(self):
        node = self.comparison()
        if self.peek()[0] != "END":
            raise ParseError("trailing tokens")
        return node

    def comparison(self):
        node = self.concat()
        while self.is_op("=", "<>", "<", ">", "<=", ">="):
            op = self.next()[1]
            node = ("bin", op, node, self.concat())
        return node

    def concat(self):
        node = self.additive()
        while self.is_op("&"):
            self.next()
            node = ("bin", "&", node, self.additive())
        return node

    def additive(self):
        node = self.mult()
        while self.is_op("+", "-"):
            op = self.next()[1]
            node = ("bin", op, node, self.mult())
        return node

    def mult(self):
        node = self.power()
        while self.is_op("*", "/"):
            op = self.next()[1]
            node = ("bin", op, node, self.power())
        return node

    def power(self):
        base = self.unary()
        if self.is_op("^"):
            self.next()
            return ("bin", "^", base, self.power())
        return base

    def unary(self):
        if self.is_op("-", "+"):
            op = self.next()[1]
            return ("un", op, self.unary())
        return self.postfix()

    def postfix(self):
        # Postfix percent binds tighter than every other operator.
        node = self.primary()
        while self.is_op("%"):
            self.next()
            node = ("pct", node)
        return node

    def primary(self):
        t = self.next()
        kind, val = t
        if kind == "NUM":
            n = _parse_number_text(val)
            if n is None:
                raise ParseError("bad number")
            return ("lit", n)
        if kind == "STR":
            return ("lit", val)
        if kind == "REF":
            if self.is_op(":"):
                self.next()
                t2 = self.next()
                if t2[0] != "REF":
                    raise ParseError("bad range")
                return ("range", val, t2[1])
            return ("ref", val)
        if kind == "FUNC":
            self.expect_op("(")
            args = []
            if self.is_op(")"):
                self.next()
            else:
                while True:
                    args.append(self.comparison())
                    if self.is_op(","):
                        self.next()
                        continue
                    self.expect_op(")")
                    break
            return ("call", val.upper(), args)
        if kind == "NAME":
            u = val.upper()
            if u == "TRUE":
                return ("lit", True)
            if u == "FALSE":
                return ("lit", False)
            return ("name", u)
        if kind == "OP" and val == "(":
            node = self.comparison()
            self.expect_op(")")
            return ("paren", node)
        raise ParseError("unexpected token")


def parse_formula(text):
    try:
        return _Parser(_tokenize(text)).parse()
    except (ParseError, RecursionError):
        return ("err", PARSE)


def _rect(k1, k2):
    c1, r1 = k1
    c2, r2 = k2
    return (min(c1, c2), min(r1, r2), max(c1, c2), max(r1, r2))


def _collect_deps(ast, names=None):
    """Return (set of single keys, list of rects, set of names) referenced by
    the AST.  Names are resolved through ``names`` (upper name -> target node)
    so that the cells they currently point at become dependencies too."""
    keys = set()
    rects = []
    used = set()
    stack = [ast]
    while stack:
        n = stack.pop()
        t = n[0]
        if t == "ref":
            if n[1] is not None:
                keys.add(n[1])
        elif t == "range":
            if n[1] is not None and n[2] is not None:
                rects.append(_rect(n[1], n[2]))
        elif t == "bin":
            stack.append(n[2])
            stack.append(n[3])
        elif t in ("un",):
            stack.append(n[2])
        elif t in ("paren", "pct"):
            stack.append(n[1])
        elif t == "call":
            stack.extend(n[2])
        elif t == "name":
            used.add(n[1])
            if names is not None:
                target = names.get(n[1])
                if target is not None:
                    stack.append(target)
    return keys, rects, used


def _pct(v):
    """v / 100 for a number v, computed on its shortest decimal form."""
    try:
        if isinstance(v, int):
            if v % 100 == 0:
                return v // 100
            return _check_num(v / 100)
        return _check_num(float(Decimal(repr(v)) / 100))
    except (OverflowError, ValueError, ArithmeticError):
        raise FE(VALUE) from None


_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_REFLIKE_RE = re.compile(r"[A-Za-z]+[0-9]+\Z")


_BIG_RANGE = 10000

# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------


class Sheet:
    def __init__(self):
        # key -> ("v", value) or ("f", ast)
        self._cells = {}
        self._cache = {}  # key -> computed value of formula cells
        self._deps = {}  # key -> (set of keys registered in rdeps, has_big)
        self._rdeps = {}  # key -> set of dependent keys
        self._big = {}  # owner key -> list of rects too large to expand
        self._names = {}  # upper name -> ("ref", key) or ("range", k1, k2)
        self._name_users = {}  # upper name -> set of formula cell keys
        self._cell_names = {}  # formula cell key -> set of names it uses

    # -- public API ---------------------------------------------------------

    def define_name(self, name, target):
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError("invalid name: %r" % (name,))
        u = name.upper()
        if u in ("TRUE", "FALSE") or _REFLIKE_RE.match(name):
            raise ValueError("invalid name: %r" % (name,))
        if not isinstance(target, str):
            raise ValueError("invalid target: %r" % (target,))
        parts = target.split(":")
        if len(parts) > 2:
            raise ValueError("invalid target: %r" % (target,))
        keys = [_parse_ref(p) for p in parts]
        if any(k is None for k in keys):
            raise ValueError("invalid target: %r" % (target,))
        node = ("ref", keys[0]) if len(keys) == 1 else ("range", keys[0], keys[1])
        self._names[u] = node
        # Re-register every cell using the name: its dependencies changed.
        for k in list(self._name_users.get(u, ())):
            ast = self._cells[k][1]
            self._unregister(k)
            self._register(k, ast)
            self._invalidate(k)

    def set(self, ref, raw):
        key = _parse_ref(ref)
        if key is None:
            raise ValueError("invalid cell reference: %r" % (ref,))
        if raw is None:
            raw = ""
        raw = str(raw)
        self._unregister(key)
        if raw == "":
            self._cells.pop(key, None)
        elif raw.startswith("="):
            ast = parse_formula(raw[1:])
            self._cells[key] = ("f", ast)
            self._register(key, ast)
        else:
            n = _parse_number_text(raw)
            self._cells[key] = ("v", raw if n is None else n)
        self._invalidate(key)

    def get(self, ref):
        key = _parse_ref(ref)
        if key is None:
            return REF
        cell = self._cells.get(key)
        if cell is None:
            return None
        if cell[0] == "v":
            return cell[1]
        self._compute(key)
        v = self._cache[key]
        if isinstance(v, ErrV):
            return v.code
        return v

    # -- dependency tracking -------------------------------------------------

    def _register(self, key, ast):
        keys, rects, used = _collect_deps(ast, self._names)
        if used:
            self._cell_names[key] = used
            for nm in used:
                s = self._name_users.get(nm)
                if s is None:
                    s = self._name_users[nm] = set()
                s.add(key)
        big = []
        for (c1, r1, c2, r2) in rects:
            if (c2 - c1 + 1) * (r2 - r1 + 1) <= _BIG_RANGE:
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        keys.add((c, r))
            else:
                big.append((c1, r1, c2, r2))
        for k in keys:
            s = self._rdeps.get(k)
            if s is None:
                s = self._rdeps[k] = set()
            s.add(key)
        self._deps[key] = keys
        if big:
            self._big[key] = big

    def _unregister(self, key):
        keys = self._deps.pop(key, None)
        if keys:
            for k in keys:
                s = self._rdeps.get(k)
                if s is not None:
                    s.discard(key)
                    if not s:
                        del self._rdeps[k]
        self._big.pop(key, None)
        used = self._cell_names.pop(key, None)
        if used:
            for nm in used:
                s = self._name_users.get(nm)
                if s is not None:
                    s.discard(key)
                    if not s:
                        del self._name_users[nm]

    def _dependents(self, key):
        out = list(self._rdeps.get(key, ()))
        if self._big:
            c, r = key
            for owner, rects in self._big.items():
                for (c1, r1, c2, r2) in rects:
                    if c1 <= c <= c2 and r1 <= r <= r2:
                        out.append(owner)
                        break
        return out

    def _invalidate(self, key):
        # Invariant: a cached cell only ever read formula cells that are
        # cached too, so we can stop at cells that are not cached.
        self._cache.pop(key, None)
        stack = self._dependents(key)
        cache = self._cache
        while stack:
            k = stack.pop()
            if k in cache:
                del cache[k]
                stack.extend(self._dependents(k))

    # -- evaluation driver ----------------------------------------------------

    def _compute(self, root):
        cache = self._cache
        cells = self._cells
        if root in cache:
            return
        stack = [root]
        path = []  # cells currently being evaluated, in dependency order
        pos = {}
        while stack:
            k = stack[-1]
            if k in cache:
                stack.pop()
                continue
            cell = cells.get(k)
            if cell is None or cell[0] != "f":
                stack.pop()
                continue
            if k not in pos:
                pos[k] = len(path)
                path.append(k)
            try:
                v = self._eval_cell(cell[1])
            except Need as need:
                missing = [m for m in need.keys if m not in cache]
                cyc = [pos[m] for m in missing if m in pos]
                if cyc:
                    i = min(cyc)
                    err = ErrV(CYCLE)
                    for c in path[i:]:
                        cache[c] = err
                        del pos[c]
                    del path[i:]
                else:
                    missing.reverse()
                    stack.extend(missing)
                continue
            cache[k] = v
            # k is necessarily the last cell of the path
            path.pop()
            del pos[k]
            stack.pop()

    def _eval_cell(self, ast):
        try:
            v = self._ev(ast)
        except FE as e:
            return ErrV(e.code)
        except RecursionError:
            return ErrV(VALUE)
        if v is EMPTY:
            return 0
        if isinstance(v, float):
            if not math.isfinite(v):
                return ErrV(VALUE)
            return _norm(v)
        return v

    def _read(self, key):
        cell = self._cells.get(key)
        if cell is None:
            return EMPTY
        if cell[0] == "v":
            return cell[1]
        try:
            return self._cache[key]
        except KeyError:
            raise Need([key]) from None

    def _range_values(self, node):
        k1, k2 = node[1], node[2]
        if k1 is None or k2 is None:
            raise FE(REF)
        c1, r1, c2, r2 = _rect(k1, k2)
        cells = self._cells
        area = (c2 - c1 + 1) * (r2 - r1 + 1)
        if area <= 4 * len(cells) + 64:
            keys = [(c, r) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
            present = [k for k in keys if k in cells]
            fill_empty = True
        else:
            present = sorted(
                (k for k in cells if c1 <= k[0] <= c2 and r1 <= k[1] <= r2),
                key=lambda k: (k[1], k[0]),
            )
            keys = present
            fill_empty = False
        cache = self._cache
        missing = [k for k in present if cells[k][0] == "f" and k not in cache]
        if missing:
            raise Need(missing)
        out = []
        for k in keys:
            cell = cells.get(k)
            if cell is None:
                if fill_empty:
                    out.append(EMPTY)
            elif cell[0] == "v":
                out.append(cell[1])
            else:
                out.append(cache[k])
        return out

    def _resolve(self, node):
        """Replace a defined name node by its target node (for functions
        that treat range arguments specially)."""
        if node[0] == "name":
            target = self._names.get(node[1])
            if target is not None:
                return target
        return node

    def _range_map(self, node):
        """For a range (or single reference) node, return (rect, dict of
        key -> value) covering the non-empty cells inside the rectangle."""
        if node[0] == "ref":
            k1 = k2 = node[1]
        else:
            k1, k2 = node[1], node[2]
        if k1 is None or k2 is None:
            raise FE(REF)
        rect = c1, r1, c2, r2 = _rect(k1, k2)
        cells = self._cells
        area = (c2 - c1 + 1) * (r2 - r1 + 1)
        if area <= 4 * len(cells) + 64:
            present = [
                (c, r)
                for r in range(r1, r2 + 1)
                for c in range(c1, c2 + 1)
                if (c, r) in cells
            ]
        else:
            present = [
                k for k in cells if c1 <= k[0] <= c2 and r1 <= k[1] <= r2
            ]
        cache = self._cache
        missing = [k for k in present if cells[k][0] == "f" and k not in cache]
        if missing:
            raise Need(missing)
        out = {}
        for k in present:
            cell = cells[k]
            out[k] = cell[1] if cell[0] == "v" else cache[k]
        return rect, out

    def _ev(self, n):
        t = n[0]
        if t == "lit":
            return n[1]
        if t == "ref":
            if n[1] is None:
                raise FE(REF)
            v = self._read(n[1])
            if isinstance(v, ErrV):
                raise FE(v.code)
            return v
        if t == "bin":
            op = n[1]
            if op == "&":
                a = to_text(self._ev(n[2]))
                b = to_text(self._ev(n[3]))
                return a + b
            if op in ("=", "<>", "<", ">", "<=", ">="):
                a = self._ev(n[2])
                b = self._ev(n[3])
                return _compare(op, a, b)
            a = to_num(self._ev(n[2]))
            b = to_num(self._ev(n[3]))
            return self._arith(op, a, b)
        if t == "un":
            v = to_num(self._ev(n[2]))
            return -v if n[1] == "-" else v
        if t == "paren":
            return self._ev(n[1])
        if t == "call":
            fn = _FUNCS.get(n[1])
            if fn is None:
                raise FE(NAME)
            return fn(self, n[2])
        if t == "range":
            if n[1] is None or n[2] is None:
                raise FE(REF)
            raise FE(VALUE)
        if t == "pct":
            return _pct(to_num(self._ev(n[1])))
        if t == "name":
            target = self._names.get(n[1])
            if target is None:
                raise FE(NAME)
            return self._ev(target)
        if t == "err":
            raise FE(n[1])
        raise FE(VALUE)

    @staticmethod
    def _arith(op, a, b):
        try:
            if op == "+":
                r = a + b
            elif op == "-":
                r = a - b
            elif op == "*":
                r = a * b
            elif op == "/":
                if b == 0:
                    raise FE(DIV0)
                if isinstance(a, int) and isinstance(b, int) and a % b == 0:
                    r = a // b
                else:
                    r = a / b
            else:  # ^
                fa, fb = float(a), float(b)
                if fa == 0 and fb < 0:
                    raise FE(DIV0)
                r = math.pow(fa, fb)
        except (OverflowError, ValueError, ZeroDivisionError):
            raise FE(VALUE) from None
        return _check_num(r)


# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------


def _is_range(node):
    return node[0] == "range"


def _numbers(sheet, args):
    out = []
    for a in map(sheet._resolve, args):
        if _is_range(a):
            for v in sheet._range_values(a):
                if isinstance(v, ErrV):
                    raise FE(v.code)
                if _is_num(v):
                    out.append(v)
        else:
            out.append(to_num(sheet._ev(a)))
    return out


def _f_sum(sheet, args):
    return _check_num(sum(_numbers(sheet, args), 0))


def _f_min(sheet, args):
    nums = _numbers(sheet, args)
    return min(nums) if nums else 0


def _f_max(sheet, args):
    nums = _numbers(sheet, args)
    return max(nums) if nums else 0


def _f_average(sheet, args):
    nums = _numbers(sheet, args)
    if not nums:
        raise FE(DIV0)
    return _check_num(sum(nums, 0) / len(nums))


def _f_count(sheet, args):
    count = 0
    for a in map(sheet._resolve, args):
        if _is_range(a):
            try:
                vals = sheet._range_values(a)
            except FE:
                continue
            count += sum(1 for v in vals if _is_num(v))
        else:
            try:
                v = sheet._ev(a)
                if v is EMPTY:
                    continue
                to_num(v)
            except FE:
                continue
            count += 1
    return count


def _bools(sheet, args):
    if not args:
        raise FE(VALUE)
    out = []
    for a in map(sheet._resolve, args):
        if _is_range(a):
            for v in sheet._range_values(a):
                if isinstance(v, ErrV):
                    raise FE(v.code)
                if isinstance(v, bool):
                    out.append(v)
                elif _is_num(v):
                    out.append(v != 0)
        else:
            out.append(to_bool(sheet._ev(a)))
    if not out:
        raise FE(VALUE)
    return out


def _f_and(sheet, args):
    return all(_bools(sheet, args))


def _f_or(sheet, args):
    return any(_bools(sheet, args))


def _f_not(sheet, args):
    if len(args) != 1:
        raise FE(VALUE)
    return not to_bool(sheet._ev(args[0]))


def _f_if(sheet, args):
    if len(args) not in (2, 3):
        raise FE(VALUE)
    if to_bool(sheet._ev(args[0])):
        return sheet._ev(args[1])
    if len(args) == 3:
        return sheet._ev(args[2])
    return False


def _f_round(sheet, args):
    if len(args) != 2:
        raise FE(VALUE)
    x = to_num(sheet._ev(args[0]))
    nd = to_num(sheet._ev(args[1]))
    nd = int(nd)  # truncate toward zero
    if nd > 400:
        return x
    if nd < -400:
        return 0
    d = Decimal(repr(float(x))) if isinstance(x, float) else Decimal(x)
    with localcontext() as ctx:
        ctx.prec = 1000
        q = d.quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
        if q == q.to_integral_value():
            return int(q)
        return float(q)


def _f_abs(sheet, args):
    if len(args) != 1:
        raise FE(VALUE)
    return abs(to_num(sheet._ev(args[0])))


def _f_concat(sheet, args):
    parts = []
    for a in map(sheet._resolve, args):
        if _is_range(a):
            for v in sheet._range_values(a):
                if isinstance(v, ErrV):
                    raise FE(v.code)
                parts.append(to_text(v))
        else:
            parts.append(to_text(sheet._ev(a)))
    return "".join(parts)


def _f_len(sheet, args):
    if len(args) != 1:
        raise FE(VALUE)
    return len(to_text(sheet._ev(args[0])))


def _f_true(sheet, args):
    if args:
        raise FE(VALUE)
    return True


def _f_false(sheet, args):
    if args:
        raise FE(VALUE)
    return False


def _f_iferror(sheet, args):
    if len(args) != 2:
        raise FE(VALUE)
    try:
        return sheet._ev(args[0])
    except FE as e:
        if e.code == CYCLE:
            # Depending on a cycle stays a cycle error.
            raise
    return sheet._ev(args[1])


_CRIT_OPS = (">=", "<=", "<>", ">", "<", "=")


def _criterion(v):
    """Return a predicate on cell values for a SUMIF/COUNTIF criterion."""
    if isinstance(v, bool):
        return lambda x: False
    if _is_num(v):
        op, operand = "=", v
    else:
        s = "" if v is EMPTY else v  # strings (errors already raised)
        op = "="
        for o in _CRIT_OPS:
            if s.startswith(o):
                op = o
                s = s[len(o):]
                break
        n = _parse_number_text(s)
        operand = s.lower() if n is None else n
    numeric = not isinstance(operand, str)

    def pred(x):
        if isinstance(x, bool) or x is EMPTY or isinstance(x, ErrV):
            return False
        if _is_num(x):
            if not numeric:
                return op == "<>"
            return _compare(op, x, operand)
        if isinstance(x, str):
            if numeric:
                return op == "<>"
            return _compare(op, x.lower(), operand)
        return False

    return pred


def _range_arg(sheet, node):
    node = sheet._resolve(node)
    if node[0] not in ("range", "ref"):
        raise FE(VALUE)
    rect, vals = sheet._range_map(node)
    # Error cells are otherwise skipped, but depending on a cycle is
    # always a cycle error.
    for v in vals.values():
        if isinstance(v, ErrV) and v.code == CYCLE:
            raise FE(CYCLE)
    return rect, vals


def _f_countif(sheet, args):
    if len(args) != 2:
        raise FE(VALUE)
    _, vals = _range_arg(sheet, args[0])
    pred = _criterion(sheet._ev(args[1]))
    return sum(1 for v in vals.values() if pred(v))


def _f_sumif(sheet, args):
    if len(args) not in (2, 3):
        raise FE(VALUE)
    rect, vals = _range_arg(sheet, args[0])
    pred = _criterion(sheet._ev(args[1]))
    if len(args) == 3:
        srect, svals = _range_arg(sheet, args[2])
        if (rect[2] - rect[0], rect[3] - rect[1]) != (
            srect[2] - srect[0],
            srect[3] - srect[1],
        ):
            raise FE(VALUE)
    else:
        srect, svals = rect, vals
    dc, dr = srect[0] - rect[0], srect[1] - rect[1]
    total = 0
    for k in sorted(vals, key=lambda k: (k[1], k[0])):
        if not pred(vals[k]):
            continue
        v = svals.get((k[0] + dc, k[1] + dr), EMPTY)
        if isinstance(v, ErrV):
            raise FE(v.code)
        if _is_num(v):
            total += v
    return _check_num(total)


_FUNCS = {
    "IFERROR": _f_iferror,
    "SUMIF": _f_sumif,
    "COUNTIF": _f_countif,
    "SUM": _f_sum,
    "MIN": _f_min,
    "MAX": _f_max,
    "AVERAGE": _f_average,
    "COUNT": _f_count,
    "IF": _f_if,
    "AND": _f_and,
    "OR": _f_or,
    "NOT": _f_not,
    "ROUND": _f_round,
    "ABS": _f_abs,
    "CONCAT": _f_concat,
    "LEN": _f_len,
    "TRUE": _f_true,
    "FALSE": _f_false,
}
