"""A small spreadsheet formula engine. Parsing and evaluation are non-recursive."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext


class Err:
    __slots__ = ("code",)

    def __init__(self, code):
        self.code = code


DIV0 = Err("#DIV/0!")
REF = Err("#REF!")
NAME = Err("#NAME?")
VALUE = Err("#VALUE!")
CYCLE = Err("#CYCLE!")
PARSE = Err("#PARSE!")

_NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_NUMBER_TEXT = re.compile(r"\s*[+-]?" + _NUMBER + r"\s*")
_CELL = re.compile(r"\$?([A-Za-z]+)\$?([0-9]+)")
_NAME_TEXT = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
_TOKEN = re.compile(
    r"(?P<ws>\s+)"
    r"|(?P<num>" + _NUMBER + r")"
    r'|(?P<str>"(?:[^"]|"")*")'
    r"|(?P<word>[A-Za-z_$][A-Za-z0-9_$.]*)"
    r"|(?P<op><>|<=|>=|[=<>&+\-*/^(),:%])"
)
_DEFINED_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_CELL_LIKE = re.compile(r"[A-Za-z]+[0-9]+")
_CRITERION_OPS = (">=", "<=", "<>", ">", "<", "=")

_BINDING = {
    "=": 1, "<>": 1, "<": 1, ">": 1, "<=": 1, ">=": 1,
    "&": 2,
    "+": 3, "-": 3,
    "*": 4, "/": 4,
    "^": 5,
}

# Ranges wider than this are not indexed column by column.
_WIDE = 64


def _run(start, expand):
    """Drive generator-based recursion on an explicit stack."""
    stack = [start]
    value = None
    while True:
        try:
            child = stack[-1].send(value)
        except StopIteration as done:
            stack.pop()
            if not stack:
                return done.value
            value = done.value
        else:
            stack.append(expand(child))
            value = None


def _text_to_number(text):
    if _NUMBER_TEXT.fullmatch(text):
        number = float(text)
        if math.isfinite(number):
            return number
    return None


def _cell_key(match):
    """(column, row) for a _CELL match, or None if the row is invalid."""
    column = 0
    for letter in match.group(1).upper():
        column = column * 26 + ord(letter) - 64
    row = int(match.group(2))
    return (column, row) if row > 0 else None


class _ParseError(Exception):
    pass


class _Parser:
    def __init__(self, source):
        self.tokens = []
        position = 0
        while position < len(source):
            match = _TOKEN.match(source, position)
            if not match:
                raise _ParseError
            if match.lastgroup != "ws":
                self.tokens.append((match.lastgroup, match.group()))
            position = match.end()
        self.tokens.append(("end", ""))
        self.index = 0
        self.refs = set()
        self.ranges = []
        self.names = set()

    def parse(self):
        tree = _run(self.expression(1), self.expression)
        if self.tokens[self.index][0] != "end":
            raise _ParseError
        return tree

    def next(self):
        token = self.tokens[self.index]
        if token[0] == "end":
            raise _ParseError
        self.index += 1
        return token

    def accept(self, op):
        if self.tokens[self.index] == ("op", op):
            self.index += 1
            return True
        return False

    def expect(self, op):
        if not self.accept(op):
            raise _ParseError

    def expression(self, minimum):
        """Precedence climbing; yields the minimum binding of each subexpression."""
        signs = []
        kind, text = self.next()
        while kind == "op" and text in "+-":
            signs.append(text)
            kind, text = self.next()

        if kind == "num":
            number = float(text)
            node = ("lit", number) if math.isfinite(number) else ("lit", VALUE)
        elif kind == "str":
            node = ("lit", text[1:-1].replace('""', '"'))
        elif kind == "op" and text == "(":
            node = yield 1
            self.expect(")")
        elif kind == "word" and self.accept("("):
            if not _NAME_TEXT.fullmatch(text):
                raise _ParseError
            args = []
            if not self.accept(")"):
                args.append((yield 1))
                while self.accept(","):
                    args.append((yield 1))
                self.expect(")")
            node = ("call", text.upper(), args)
        elif kind == "word":
            node = self.reference(text)
        else:
            raise _ParseError

        # Postfix percent binds tighter than unary signs and ^.
        while self.accept("%"):
            node = ("percent", node)

        for sign in reversed(signs):
            node = ("unary", sign, node)

        while True:
            kind, text = self.tokens[self.index]
            binding = _BINDING.get(text) if kind == "op" else None
            if binding is None or binding < minimum:
                return node
            self.index += 1
            right = yield (binding if text == "^" else binding + 1)
            node = ("binary", text, node, right)

    def reference(self, word):
        if word.upper() in ("TRUE", "FALSE"):
            return ("lit", word.upper() == "TRUE")
        match = _CELL.fullmatch(word)
        if not match:
            if not _DEFINED_NAME.fullmatch(word):
                raise _ParseError
            name = word.upper()
            self.names.add(name)
            return ("name", name)
        start = _cell_key(match)
        if not self.accept(":"):
            if start is None:
                return ("lit", REF)
            self.refs.add(start)
            return ("ref", start)
        kind, text = self.next()
        match = _CELL.fullmatch(text) if kind == "word" else None
        if not match:
            raise _ParseError
        end = _cell_key(match)
        if start is None or end is None:
            return ("lit", REF)
        rect = (
            min(start[0], end[0]), min(start[1], end[1]),
            max(start[0], end[0]), max(start[1], end[1]),
        )
        self.ranges.append(rect)
        return ("range", rect)


class _Formula:
    __slots__ = ("tree", "refs", "ranges", "names")

    def __init__(self, source):
        try:
            parser = _Parser(source)
            self.tree = parser.parse()
            self.refs = parser.refs
            self.ranges = parser.ranges
            self.names = parser.names
        except (_ParseError, ValueError):  # ValueError: absurdly long row number
            self.tree = ("lit", PARSE)
            self.refs = set()
            self.ranges = []
            self.names = set()


def _number(value):
    """Arithmetic coercion: returns a float or an Err."""
    if isinstance(value, Err):
        return value
    if value is None:
        return 0.0
    if isinstance(value, str):
        number = _text_to_number(value)
        return VALUE if number is None else number
    return float(value)


def _text(value):
    if isinstance(value, Err):
        return value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return value


def _truth(value):
    number = _number(value)
    return number if isinstance(number, Err) else number != 0


def _finite(number):
    return number if math.isfinite(number) else VALUE


def _compare(op, left, right):
    if left is None:
        left = "" if isinstance(right, str) else False if isinstance(right, bool) else 0.0
    if right is None:
        right = "" if isinstance(left, str) else False if isinstance(left, bool) else 0.0

    def key(value):
        if isinstance(value, bool):
            return (2, value)
        if isinstance(value, str):
            return (1, value.casefold())
        return (0, value)

    a, b = key(left), key(right)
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


def _binary(op, left, right):
    if isinstance(left, Err):
        return left
    if isinstance(right, Err):
        return right
    if op == "&":
        return _text(left) + _text(right)
    if _BINDING[op] == 1:
        return _compare(op, left, right)
    a = _number(left)
    if isinstance(a, Err):
        return a
    b = _number(right)
    if isinstance(b, Err):
        return b
    if op == "+":
        return _finite(a + b)
    if op == "-":
        return _finite(a - b)
    if op == "*":
        return _finite(a * b)
    try:
        if op == "/":
            return _finite(a / b)
        result = a ** b
    except ZeroDivisionError:
        return DIV0
    except OverflowError:
        return VALUE
    return VALUE if isinstance(result, complex) else _finite(result)


def _round(number, places):
    decimal = Decimal(repr(number))
    if decimal.as_tuple().exponent >= -places:
        return number
    if decimal.adjusted() < -places - 1:
        return 0.0
    with localcontext() as context:
        context.prec = 1000
        step = Decimal(1).scaleb(-int(places))
        return _finite(float(decimal.quantize(step, rounding=ROUND_HALF_UP)))


def _criterion(criterion):
    """Build a predicate for SUMIF/COUNTIF from a criterion value."""
    if isinstance(criterion, float):
        op, number, text = "=", criterion, None
    else:
        source = _text(criterion)
        op = "="
        for candidate in _CRITERION_OPS:
            if source.startswith(candidate):
                op, source = candidate, source[len(candidate):]
                break
        number = _text_to_number(source)
        text = source.casefold() if number is None else None

    def matches(value):
        if isinstance(value, float):
            if number is None:
                return op == "<>"
            return _compare(op, value, number)
        if isinstance(value, str):
            if text is None:
                return op == "<>"
            return _compare(op, value.casefold(), text)
        return False  # empty, bool or error

    return matches


_AGGREGATES = ("SUM", "MIN", "MAX", "AVERAGE", "COUNT")

# name: (minimum arguments, maximum arguments or None)
_ARITY = {
    "SUM": (1, None), "MIN": (1, None), "MAX": (1, None),
    "AVERAGE": (1, None), "COUNT": (1, None),
    "AND": (1, None), "OR": (1, None), "CONCAT": (1, None),
    "IF": (2, 3), "NOT": (1, 1), "ABS": (1, 1), "LEN": (1, 1), "ROUND": (2, 2),
    "IFERROR": (2, 2), "SUMIF": (2, 3), "COUNTIF": (2, 2),
}


class Sheet:
    def __init__(self):
        self._cells = {}      # key -> constant (float or str) or _Formula
        self._cache = {}      # key of formula cell -> computed value
        self._readers = {}    # key -> formula cells that reference it directly
        self._columns = {}    # column -> {formula cell: [(top, bottom)]}
        self._wide = {}       # formula cell -> [rect]
        self._names = {}      # NAME -> ("ref", key) or ("range", rect)
        self._name_readers = {}  # NAME -> formula cells that use it
        self._deps = {}       # formula cell -> (refs, ranges) with names resolved

    def define_name(self, name: str, target: str) -> None:
        if (
            not isinstance(name, str)
            or not _DEFINED_NAME.fullmatch(name)
            or _CELL_LIKE.fullmatch(name)
            or name.upper() in ("TRUE", "FALSE")
        ):
            raise ValueError(f"invalid name: {name!r}")
        corners = []
        for part in target.split(":") if isinstance(target, str) else [None]:
            match = _CELL.fullmatch(part.strip()) if part is not None else None
            key = _cell_key(match) if match else None
            if key is None:
                raise ValueError(f"invalid name target: {target!r}")
            corners.append(key)
        if len(corners) == 1:
            node = ("ref", corners[0])
        elif len(corners) == 2:
            (c1, r1), (c2, r2) = corners
            node = ("range", (min(c1, c2), min(r1, r2), max(c1, c2), max(r1, r2)))
        else:
            raise ValueError(f"invalid name target: {target!r}")

        name = name.upper()
        self._names[name] = node
        for key in list(self._name_readers.get(name, ())):
            formula = self._cells[key]
            self._unregister(key, formula)
            self._register(key, formula)
            self._invalidate(key)

    def set(self, ref: str, raw: str) -> None:
        key = self._parse_ref(ref)
        if key is None:
            raise ValueError(f"invalid cell reference: {ref!r}")

        if raw == "":
            content = None
        elif raw.startswith("="):
            content = _Formula(raw[1:])
        else:
            number = _text_to_number(raw)
            content = raw if number is None else number

        old = self._cells.pop(key, None)
        if isinstance(old, _Formula):
            self._unregister(key, old)
        if content is not None:
            self._cells[key] = content
        if isinstance(content, _Formula):
            self._register(key, content)
        self._invalidate(key)

    def get(self, ref: str):
        key = self._parse_ref(ref)
        if key is None:
            return REF.code
        content = self._cells.get(key)
        if isinstance(content, _Formula) and key not in self._cache:
            self._calculate(key)
        value = self._value(key)
        if isinstance(value, Err):
            return value.code
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value

    @staticmethod
    def _parse_ref(ref):
        match = _CELL.fullmatch(ref)
        if not match:
            raise ValueError(f"invalid cell reference: {ref!r}")
        return _cell_key(match)

    # Dependency tracking

    def _register(self, key, formula):
        refs, ranges = formula.refs, formula.ranges
        if formula.names:
            refs, ranges = set(refs), list(ranges)
            for name in formula.names:
                self._name_readers.setdefault(name, set()).add(key)
                target = self._names.get(name)
                if target is None:
                    continue
                if target[0] == "ref":
                    refs.add(target[1])
                else:
                    ranges.append(target[1])
        self._deps[key] = (refs, ranges)
        for target in refs:
            self._readers.setdefault(target, set()).add(key)
        for left, top, right, bottom in ranges:
            if right - left >= _WIDE:
                self._wide.setdefault(key, []).append((left, top, right, bottom))
                continue
            for column in range(left, right + 1):
                owners = self._columns.setdefault(column, {})
                owners.setdefault(key, []).append((top, bottom))

    def _unregister(self, key, formula):
        refs, ranges = self._deps.pop(key)
        for name in formula.names:
            self._name_readers[name].discard(key)
        for target in refs:
            self._readers[target].discard(key)
        for left, _, right, _ in ranges:
            if right - left < _WIDE:
                for column in range(left, right + 1):
                    self._columns[column].pop(key, None)
        self._wide.pop(key, None)

    def _dependents(self, key):
        column, row = key
        yield from self._readers.get(key, ())
        for owner, spans in self._columns.get(column, {}).items():
            if any(top <= row <= bottom for top, bottom in spans):
                yield owner
        for owner, rects in self._wide.items():
            if any(l <= column <= r and t <= row <= b for l, t, r, b in rects):
                yield owner

    def _invalidate(self, key):
        # A cached formula implies everything it reads is cached, so an
        # uncached dependent has no cached dependents of its own.
        self._cache.pop(key, None)
        pending = [key]
        while pending:
            for reader in self._dependents(pending.pop()):
                if reader in self._cache:
                    del self._cache[reader]
                    pending.append(reader)

    def _cells_in(self, rect):
        """Non-empty cells inside a rectangle, in row-major order."""
        left, top, right, bottom = rect
        if (right - left + 1) * (bottom - top + 1) <= len(self._cells):
            return [
                (column, row)
                for row in range(top, bottom + 1)
                for column in range(left, right + 1)
                if (column, row) in self._cells
            ]
        found = [
            (c, r) for c, r in self._cells
            if left <= c <= right and top <= r <= bottom
        ]
        found.sort(key=lambda k: (k[1], k[0]))
        return found

    def _inputs(self, key):
        refs, ranges = self._deps[key]
        keys = set(refs)
        for rect in ranges:
            keys.update(self._cells_in(rect))
        return [k for k in keys if isinstance(self._cells.get(k), _Formula)]

    # Calculation

    def _calculate(self, start):
        """Iterative Tarjan: evaluate strongly connected components inputs-first."""
        index = {}
        low = {}
        component = []
        work = []

        def visit(key):
            index[key] = low[key] = len(index)
            component.append(key)
            inputs = self._inputs(key)
            work.append((key, inputs, iter(inputs)))

        visit(start)
        while work:
            key, inputs, remaining = work[-1]
            for other in remaining:
                if other in self._cache:
                    continue
                if other not in index:
                    visit(other)
                    break
                # Uncached and already visited means it is still on the stack.
                low[key] = min(low[key], index[other])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[key])
                if low[key] != index[key]:
                    continue
                members = [component.pop()]
                while members[-1] != key:
                    members.append(component.pop())
                if (
                    len(members) > 1
                    or key in inputs
                    or any(self._cache[k] is CYCLE for k in inputs)
                ):
                    for member in members:
                        self._cache[member] = CYCLE
                else:
                    value = _run(self._evaluate(self._cells[key].tree), self._evaluate)
                    self._cache[key] = 0.0 if value is None else value

    def _value(self, key):
        content = self._cells.get(key)
        if isinstance(content, _Formula):
            return self._cache[key]
        return content

    def _evaluate(self, node):
        """Generator: yields child nodes, receives their values, returns a value."""
        kind = node[0]
        if kind == "lit":
            return node[1]
        if kind == "ref":
            return self._value(node[1])
        if kind == "range":
            return VALUE
        if kind == "name":
            target = self._names.get(node[1])
            if target is None:
                return NAME
            return self._value(target[1]) if target[0] == "ref" else VALUE
        if kind == "percent":
            number = _number((yield node[1]))
            return number if isinstance(number, Err) else number / 100
        if kind == "unary":
            number = _number((yield node[2]))
            if isinstance(number, Err):
                return number
            return -number if node[1] == "-" else number
        if kind == "binary":
            left = yield node[2]
            if isinstance(left, Err):
                return left
            right = yield node[3]
            return _binary(node[1], left, right)

        _, name, args = node
        if name not in _ARITY:
            return NAME
        minimum, maximum = _ARITY[name]
        if len(args) < minimum or (maximum is not None and len(args) > maximum):
            return VALUE

        if name == "IF":
            condition = _truth((yield args[0]))
            if isinstance(condition, Err):
                return condition
            if condition:
                return (yield args[1])
            if len(args) == 3:
                return (yield args[2])
            return False

        if name == "IFERROR":
            value = yield args[0]
            if isinstance(value, Err) and value is not CYCLE:
                return (yield args[1])
            return value

        args = [self._resolve(arg) for arg in args]

        if name in ("SUMIF", "COUNTIF"):
            return (yield from self._conditional(name, args))

        # (value, came_from_range) pairs, in left-to-right order
        values = []
        for arg in args:
            if arg[0] == "range" and name not in ("NOT", "ABS", "LEN", "ROUND"):
                values.extend((self._value(k), True) for k in self._cells_in(arg[1]))
            else:
                values.append(((yield arg), False))

        if name in _AGGREGATES:
            return self._aggregate(name, values)

        if name in ("AND", "OR"):
            truths = []
            for value, ranged in values:
                if ranged and (value is None or isinstance(value, str)):
                    continue
                truth = _truth(value)
                if isinstance(truth, Err):
                    return truth
                truths.append(truth)
            if not truths:
                return VALUE
            return all(truths) if name == "AND" else any(truths)

        if name == "CONCAT":
            parts = []
            for value, _ in values:
                part = _text(value)
                if isinstance(part, Err):
                    return part
                parts.append(part)
            return "".join(parts)

        first = values[0][0]
        if name == "LEN":
            text = _text(first)
            return text if isinstance(text, Err) else float(len(text))
        if name == "NOT":
            truth = _truth(first)
            return truth if isinstance(truth, Err) else not truth

        number = _number(first)
        if isinstance(number, Err):
            return number
        if name == "ABS":
            return abs(number)
        places = _number(values[1][0])
        if isinstance(places, Err):
            return places
        return _round(number, math.trunc(places))

    def _resolve(self, node):
        """Replace a defined-name node by its target; other nodes are unchanged."""
        if node[0] != "name":
            return node
        return self._names.get(node[1], ("lit", NAME))

    @staticmethod
    def _rect(node):
        if node[0] == "range":
            return node[1]
        if node[0] == "ref":
            return node[1] + node[1]
        return None

    def _conditional(self, name, args):
        """SUMIF / COUNTIF. Generator like _evaluate; args are already resolved."""
        rect = self._rect(args[0])
        if rect is None:
            # Evaluate anyway so an error operand propagates first.
            value = yield args[0]
            return value if isinstance(value, Err) else VALUE
        criterion = yield args[1]
        if isinstance(criterion, Err):
            return criterion
        matches = _criterion(criterion)

        left, top, right, bottom = rect
        if len(args) == 3:
            target = self._rect(args[2])
            if target is None:
                value = yield args[2]
                return value if isinstance(value, Err) else VALUE
            if (target[2] - target[0], target[3] - target[1]) != (right - left, bottom - top):
                return VALUE
            dx, dy = target[0] - left, target[1] - top
        else:
            dx = dy = 0

        count = 0
        total = 0.0
        for column, row in self._cells_in(rect):
            if not matches(self._value((column, row))):
                continue
            count += 1
            if name == "SUMIF":
                value = self._value((column + dx, row + dy))
                if isinstance(value, Err):
                    return value
                if isinstance(value, float):
                    total += value
        if name == "COUNTIF":
            return float(count)
        return _finite(total)

    @staticmethod
    def _aggregate(name, values):
        numbers = []
        for value, ranged in values:
            if ranged:
                if isinstance(value, float):
                    numbers.append(value)
                    continue
                if not isinstance(value, Err):
                    continue
            number = _number(value)
            if isinstance(number, Err):
                if name == "COUNT":
                    continue
                return number
            numbers.append(number)

        if name == "COUNT":
            return float(len(numbers))
        if name == "SUM":
            return _finite(sum(numbers))
        if name == "AVERAGE":
            return _finite(sum(numbers) / len(numbers)) if numbers else DIV0
        if not numbers:
            return 0.0
        return min(numbers) if name == "MIN" else max(numbers)
