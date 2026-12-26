"""A small spreadsheet formula engine."""

import math
import operator
import re
from bisect import bisect_left, bisect_right, insort
from decimal import ROUND_HALF_UP, Context, Decimal


class Err(str):
    """An error value, kept distinct from a user string with the same text."""


DIV0 = Err("#DIV/0!")
REF = Err("#REF!")
NAME = Err("#NAME?")
VALUE = Err("#VALUE!")
CYCLE = Err("#CYCLE!")
PARSE = Err("#PARSE!")

REF_PATTERN = r"\$?([A-Za-z]+)\$?([0-9]+)"
REF_RE = re.compile(REF_PATTERN)
NUMBER_RE = re.compile(r"\s*[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*")
TOKEN_RE = re.compile(
    r"""\s*(?:
      (?P<num>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)
    | (?P<str>"(?:[^"]|"")*")
    | (?P<ref>\$?[A-Za-z]+\$?[0-9]+(?![A-Za-z0-9_.]))
    | (?P<name>[A-Za-z_][A-Za-z0-9_.]*)
    | (?P<op><>|<=|>=|[=<>&+\-*/^%(),:])
    )""",
    re.VERBOSE,
)

# Binary precedence levels, lowest first. '^' and unary operators are handled separately.
LEVELS = (("=", "<>", "<", ">", "<=", ">="), ("&",), ("+", "-"), ("*", "/"))
COMPARE = {
    "=": operator.eq, "<>": operator.ne, "<": operator.lt,
    ">": operator.gt, "<=": operator.le, ">=": operator.ge,
}
WIDE_RANGE = 64
DEFINED_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CRITERION_RE = re.compile(r"(>=|<=|<>|>|<|=)?(.*)", re.DOTALL)


def run(gen):
    """Drive generator-based recursion on an explicit stack."""
    stack = [gen]
    value = None
    while stack:
        try:
            stack.append(stack[-1].send(value))
            value = None
        except StopIteration as done:
            stack.pop()
            value = done.value
    return value


def parse_ref(match):
    """Return (row, column) for a REF_RE match, or None if the cell is invalid."""
    column = 0
    for letter in match.group(1).upper():
        column = column * 26 + ord(letter) - ord("A") + 1
    digits = match.group(2).lstrip("0")
    if not digits or len(digits) > 18:
        return None
    return int(digits), column


def rectangle(start, end):
    return (
        min(start[0], end[0]), min(start[1], end[1]),
        max(start[0], end[0]), max(start[1], end[1]),
    )


def parse_number(text):
    if NUMBER_RE.fullmatch(text):
        number = float(text)
        if math.isfinite(number):
            return number
    return None


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, text):
        self.tokens = []
        text = text.rstrip()
        position = 0
        while position < len(text):
            match = TOKEN_RE.match(text, position)
            if not match:
                raise ParseError
            self.tokens.append((match.lastgroup, match.group(match.lastgroup)))
            position = match.end()
        self.index = 0
        self.refs = set()
        self.ranges = []
        self.names = set()

    def parse(self):
        node = run(self.binary(0))
        if self.index != len(self.tokens):
            raise ParseError
        return node

    def peek(self):
        if self.index < len(self.tokens):
            return self.tokens[self.index]
        return (None, None)

    def take(self):
        token = self.peek()
        self.index += 1
        return token

    def accept(self, op):
        if self.peek() == ("op", op):
            self.index += 1
            return True
        return False

    def expect(self, op):
        if not self.accept(op):
            raise ParseError

    def binary(self, level):
        if level == len(LEVELS):
            return (yield self.power())
        node = yield self.binary(level + 1)
        while self.peek()[0] == "op" and self.peek()[1] in LEVELS[level]:
            op = self.take()[1]
            right = yield self.binary(level + 1)
            node = ("bin", op, node, right)
        return node

    def power(self):
        node = yield self.unary()
        if self.accept("^"):
            exponent = yield self.power()
            node = ("bin", "^", node, exponent)
        return node

    def unary(self):
        kind, text = self.take()
        if kind == "op":
            if text in ("+", "-"):
                operand = yield self.unary()
                return ("unary", text, operand)
            if text == "(":
                node = yield self.binary(0)
                self.expect(")")
                return self.percent(node)
        elif kind == "num":
            number = float(text)
            return self.percent(("lit", number if math.isfinite(number) else VALUE))
        elif kind == "str":
            return self.percent(("lit", text[1:-1].replace('""', '"')))
        elif kind in ("ref", "name"):
            if self.accept("("):
                args = []
                if not self.accept(")"):
                    args.append((yield self.binary(0)))
                    while self.accept(","):
                        args.append((yield self.binary(0)))
                    self.expect(")")
                return self.percent(("call", text.upper(), args))
            if kind == "ref":
                return self.percent(self.reference(text))
            if text.upper() in ("TRUE", "FALSE"):
                return self.percent(("lit", text.upper() == "TRUE"))
            if DEFINED_NAME_RE.fullmatch(text):
                self.names.add(text.upper())
                return self.percent(("name", text.upper()))
        raise ParseError

    def percent(self, node):
        while self.accept("%"):
            node = ("percent", node)
        return node

    def reference(self, text):
        start = parse_ref(REF_RE.fullmatch(text))
        if not self.accept(":"):
            if start is None:
                return ("lit", REF)
            self.refs.add(start)
            return ("ref", start)
        kind, text = self.take()
        if kind != "ref":
            raise ParseError
        end = parse_ref(REF_RE.fullmatch(text))
        if start is None or end is None:
            return ("lit", REF)
        rect = rectangle(start, end)
        self.ranges.append(rect)
        return ("range", rect)


class Formula:
    def __init__(self, text):
        try:
            parser = Parser(text)
            self.node = parser.parse()
            self.own_refs = parser.refs
            self.own_ranges = parser.ranges
            self.names = parser.names or ()
        except ParseError:
            self.node = ("lit", PARSE)
            self.own_refs = set()
            self.own_ranges = []
            self.names = ()

    def bind(self, definitions):
        """Set the dependencies, including those reached through names."""
        self.refs = self.own_refs
        self.ranges = self.own_ranges
        if not self.names:
            return
        self.refs = set(self.own_refs)
        self.ranges = list(self.own_ranges)
        for name in self.names:
            kind, target = definitions.get(name, (None, None))
            if kind == "ref":
                self.refs.add(target)
            elif kind == "range":
                self.ranges.append(target)


def to_number(value):
    if isinstance(value, Err):
        return value
    if value is None:
        return 0.0
    if isinstance(value, str):
        number = parse_number(value)
        return VALUE if number is None else number
    return float(value)


def to_text(value):
    if isinstance(value, str):  # includes Err, which callers check for
        return value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(int(value)) if value.is_integer() else repr(value)


def to_bool(value):
    number = to_number(value)
    return number if isinstance(number, Err) else number != 0


def compare(op, left, right):
    if left is None:
        left = "" if isinstance(right, str) else False if isinstance(right, bool) else 0.0
    if right is None:
        right = "" if isinstance(left, str) else False if isinstance(left, bool) else 0.0

    def key(value):
        # numbers sort before strings, which sort before bools
        if isinstance(value, bool):
            return 2, value
        if isinstance(value, str):
            return 1, value.casefold()
        return 0, value

    return COMPARE[op](key(left), key(right))


def arithmetic(op, left, right):
    left = to_number(left)
    if isinstance(left, Err):
        return left
    right = to_number(right)
    if isinstance(right, Err):
        return right
    try:
        if op == "+":
            result = left + right
        elif op == "-":
            result = left - right
        elif op == "*":
            result = left * right
        elif op == "/":
            result = left / right
        else:
            result = left ** right
    except ZeroDivisionError:
        return DIV0
    except OverflowError:
        return VALUE
    # a negative number to a fractional power is complex
    if isinstance(result, complex) or not math.isfinite(result):
        return VALUE
    return result


def round_half_up(value, digits):
    digits = math.trunc(digits)
    if digits > 400:
        return value
    if digits < -400:
        return 0.0
    context = Context(prec=1000, rounding=ROUND_HALF_UP)
    rounded = Decimal(repr(value)).quantize(Decimal(1).scaleb(-digits), context=context)
    result = float(rounded)
    return result if math.isfinite(result) else VALUE


def matcher(criterion):
    """Return a predicate on cell values for a SUMIF/COUNTIF criterion."""
    if isinstance(criterion, float):
        op, wanted = "=", criterion
    else:
        op, operand = CRITERION_RE.fullmatch(criterion).groups()
        op = op or "="
        number = parse_number(operand)
        wanted = operand.casefold() if number is None else number

    def matches(value):
        if value is None or isinstance(value, (bool, Err)):
            return False
        if isinstance(value, str) != isinstance(wanted, str):
            return op == "<>"
        if isinstance(value, str):
            value = value.casefold()
        return COMPARE[op](value, wanted)

    return matches


AGGREGATES = ("SUM", "MIN", "MAX", "AVERAGE", "COUNT")
ARITY = {
    **{name: (1, None) for name in AGGREGATES},
    "AND": (1, None), "OR": (1, None), "CONCAT": (1, None),
    "IF": (2, 3), "NOT": (1, 1), "ROUND": (2, 2), "ABS": (1, 1), "LEN": (1, 1),
    "IFERROR": (2, 2), "SUMIF": (2, 3), "COUNTIF": (2, 2),
}


class Sheet:
    def __init__(self):
        self._constants = {}
        self._formulas = {}
        self._cache = {}
        self._columns = {}  # column -> sorted rows of non-empty cells
        self._dependents = {}  # cell -> formulas referring to it directly
        self._watchers = {}  # column -> {formula: [(first row, last row)]}
        self._wide_watchers = {}  # formula -> [rect]
        self._names = {}  # name -> target node
        self._name_users = {}  # name -> formulas mentioning it

    def set(self, ref: str, raw: str) -> None:
        key = self._key(ref)
        if key is None:
            raise ValueError(f"invalid cell reference: {ref!r}")
        formula = Formula(raw[1:]) if raw.startswith("=") else None
        self._remove(key)
        if formula:
            formula.bind(self._names)
            self._formulas[key] = formula
            self._register(key, formula)
        elif raw != "":
            number = parse_number(raw)
            self._constants[key] = raw if number is None else number
        if raw != "":
            insort(self._columns.setdefault(key[1], []), key[0])
        self._invalidate(key)

    def define_name(self, name: str, target: str) -> None:
        if (
            not DEFINED_NAME_RE.fullmatch(name)
            or REF_RE.fullmatch(name)
            or name.upper() in ("TRUE", "FALSE")
        ):
            raise ValueError(f"invalid name: {name!r}")
        matches = [REF_RE.fullmatch(part) for part in target.split(":")]
        if len(matches) > 2 or not all(matches):
            raise ValueError(f"invalid target: {target!r}")
        cells = [parse_ref(match) for match in matches]
        if None in cells:
            node = ("lit", REF)
        elif len(cells) == 1:
            node = ("ref", cells[0])
        else:
            node = ("range", rectangle(*cells))

        name = name.upper()
        self._names[name] = node
        users = list(self._name_users.get(name, ()))
        for key in users:
            formula = self._formulas[key]
            self._unregister(key, formula)
            formula.bind(self._names)
            self._register(key, formula)
        for key in users:
            self._invalidate(key)

    def get(self, ref: str):
        key = self._key(ref)
        if key is None:
            return str(REF)
        if key in self._formulas and key not in self._cache:
            self._evaluate(key)
        value = self._value(key)
        if isinstance(value, Err):
            return str(value)
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value

    @staticmethod
    def _key(ref):
        match = REF_RE.fullmatch(ref)
        return parse_ref(match) if match else None

    def _value(self, key):
        if key in self._formulas:
            return self._cache[key]
        return self._constants.get(key)

    # Dependency bookkeeping

    def _remove(self, key):
        formula = self._formulas.pop(key, None)
        if formula is None and key not in self._constants:
            return
        self._constants.pop(key, None)
        rows = self._columns[key[1]]
        del rows[bisect_left(rows, key[0])]
        if not rows:
            del self._columns[key[1]]
        if formula is not None:
            self._unregister(key, formula)

    def _unregister(self, key, formula):
        for name in formula.names:
            self._name_users[name].discard(key)
        for target in formula.refs:
            self._dependents[target].discard(key)
        for _, first, _, last in formula.ranges:
            for column in range(first, min(last, first + WIDE_RANGE - 1) + 1):
                self._watchers.get(column, {}).pop(key, None)
        self._wide_watchers.pop(key, None)

    def _register(self, key, formula):
        for name in formula.names:
            self._name_users.setdefault(name, set()).add(key)
        for target in formula.refs:
            self._dependents.setdefault(target, set()).add(key)
        for rect in formula.ranges:
            top, first, bottom, last = rect
            if last - first >= WIDE_RANGE:
                self._wide_watchers.setdefault(key, []).append(rect)
                continue
            for column in range(first, last + 1):
                watchers = self._watchers.setdefault(column, {})
                watchers.setdefault(key, []).append((top, bottom))

    def _invalidate(self, changed):
        # A cached formula only ever depends on cached formulas, so the walk
        # can stop at any formula that is already uncached.
        self._cache.pop(changed, None)
        pending = [changed]
        while pending:
            row, column = key = pending.pop()
            found = list(self._dependents.get(key, ()))
            for formula, spans in self._watchers.get(column, {}).items():
                if any(top <= row <= bottom for top, bottom in spans):
                    found.append(formula)
            for formula, rects in self._wide_watchers.items():
                if any(t <= row <= b and f <= column <= l for t, f, b, l in rects):
                    found.append(formula)
            for formula in found:
                if formula in self._cache:
                    del self._cache[formula]
                    pending.append(formula)

    def _cells_in(self, rect):
        """Non-empty cells inside a range, in row-major order."""
        top, first, bottom, last = rect
        if last - first < len(self._columns):
            columns = [c for c in range(first, last + 1) if c in self._columns]
        else:
            columns = [c for c in self._columns if first <= c <= last]
        cells = []
        for column in columns:
            rows = self._columns[column]
            for row in rows[bisect_left(rows, top):bisect_right(rows, bottom)]:
                cells.append((row, column))
        cells.sort()
        return cells

    def _precedents(self, key):
        formula = self._formulas[key]
        found = [ref for ref in formula.refs if ref in self._formulas]
        for rect in formula.ranges:
            found.extend(c for c in self._cells_in(rect) if c in self._formulas)
        return found

    # Evaluation

    def _evaluate(self, start):
        """Tarjan's algorithm: finishes each strongly connected component after its precedents."""
        order, low, edges = {}, {}, {}
        component, work = [], []

        def visit(key):
            order[key] = low[key] = len(order)
            component.append(key)
            edges[key] = self._precedents(key)
            work.append((key, iter(edges[key])))

        visit(start)
        while work:
            key, remaining = work[-1]
            for target in remaining:
                if target in self._cache:
                    continue
                if target not in order:
                    visit(target)
                    break
                low[key] = min(low[key], order[target])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[key])
                if low[key] == order[key]:
                    members = [component.pop()]
                    while members[-1] != key:
                        members.append(component.pop())
                    self._finish(members, edges)

    def _finish(self, members, edges):
        key = members[0]
        if (
            len(members) > 1
            or key in edges[key]
            or any(self._cache[target] is CYCLE for target in edges[key])
        ):
            for member in members:
                self._cache[member] = CYCLE
            return
        value = run(self._eval(self._formulas[key].node))
        self._cache[key] = 0.0 if value is None else value

    def _resolve(self, node):
        if node[0] == "name":
            return self._names.get(node[1], ("lit", NAME))
        return node

    def _eval(self, node):
        kind = node[0]
        if kind == "name":
            node = self._resolve(node)
            kind = node[0]
        if kind == "lit":
            return node[1]
        if kind == "ref":
            return self._value(node[1])
        if kind == "range":
            return VALUE
        if kind == "call":
            return (yield self._call(node[1], node[2]))
        if kind == "percent":
            number = to_number((yield self._eval(node[1])))
            return number if isinstance(number, Err) else number / 100
        if kind == "unary":
            number = to_number((yield self._eval(node[2])))
            if isinstance(number, Err) or node[1] == "+":
                return number
            return -number
        op = node[1]
        left = yield self._eval(node[2])
        if isinstance(left, Err):
            return left
        right = yield self._eval(node[3])
        if isinstance(right, Err):
            return right
        if op in COMPARE:
            return compare(op, left, right)
        if op == "&":
            return to_text(left) + to_text(right)
        return arithmetic(op, left, right)

    def _call(self, name, args):
        if name not in ARITY:
            return NAME
        low, high = ARITY[name]
        if len(args) < low or (high is not None and len(args) > high):
            return VALUE

        if name == "IF":
            condition = to_bool((yield self._eval(args[0])))
            if isinstance(condition, Err):
                return condition
            if condition:
                return (yield self._eval(args[1]))
            return (yield self._eval(args[2])) if len(args) == 3 else False

        if name == "IFERROR":
            value = yield self._eval(args[0])
            if isinstance(value, Err):
                return (yield self._eval(args[1]))
            return value

        if name in ("SUMIF", "COUNTIF"):
            return (yield self._conditional(name, args))

        # (value, came from a range)
        items = []
        for arg in args:
            arg = self._resolve(arg)
            if arg[0] == "range" and (name in AGGREGATES or name in ("AND", "OR", "CONCAT")):
                items.extend((self._value(c), True) for c in self._cells_in(arg[1]))
            else:
                items.append(((yield self._eval(arg)), False))

        if name in AGGREGATES:
            return self._aggregate(name, items)

        if name == "CONCAT":
            parts = []
            for value, _ in items:
                if isinstance(value, Err):
                    return value
                parts.append(to_text(value))
            return "".join(parts)

        if name in ("AND", "OR"):
            flags = []
            for value, in_range in items:
                if isinstance(value, Err):
                    return value
                if in_range and (value is None or isinstance(value, str)):
                    continue
                flag = to_bool(value)
                if isinstance(flag, Err):
                    return flag
                flags.append(flag)
            if not flags:
                return VALUE
            return all(flags) if name == "AND" else any(flags)

        values = [value for value, _ in items]
        for value in values:
            if isinstance(value, Err):
                return value
        if name == "LEN":
            return float(len(to_text(values[0])))
        if name == "NOT":
            flag = to_bool(values[0])
            return flag if isinstance(flag, Err) else not flag
        numbers = [to_number(value) for value in values]
        for number in numbers:
            if isinstance(number, Err):
                return number
        if name == "ABS":
            return abs(numbers[0])
        return round_half_up(*numbers)

    def _rect(self, node):
        """The rectangle a range argument denotes, or an error."""
        node = self._resolve(node)
        if node[0] == "range":
            return node[1]
        if node[0] == "ref":
            return node[1] + node[1]
        value = yield self._eval(node)
        return value if isinstance(value, Err) else VALUE

    def _conditional(self, name, args):
        rect = yield self._rect(args[0])
        if isinstance(rect, Err):
            return rect
        criterion = yield self._eval(args[1])
        if isinstance(criterion, Err):
            return criterion
        if isinstance(criterion, bool):
            return VALUE
        summed = rect
        if len(args) == 3:
            summed = yield self._rect(args[2])
            if isinstance(summed, Err):
                return summed
        top, first, bottom, last = rect
        if (bottom - top, last - first) != (summed[2] - summed[0], summed[3] - summed[1]):
            return VALUE

        matches = matcher("" if criterion is None else criterion)
        found = [c for c in self._cells_in(rect) if matches(self._value(c))]
        if name == "COUNTIF":
            return float(len(found))
        total = 0.0
        for row, column in found:
            value = self._value((row - top + summed[0], column - first + summed[1]))
            if isinstance(value, Err):
                return value
            if isinstance(value, float):
                total += value
        return total if math.isfinite(total) else VALUE

    @staticmethod
    def _aggregate(name, items):
        numbers = []
        for value, in_range in items:
            if in_range and not isinstance(value, (float, Err)):
                continue  # bool is not a float, so it is skipped too
            number = to_number(value)
            if isinstance(number, Err):
                if name == "COUNT":
                    continue
                return number
            numbers.append(number)
        if name == "COUNT":
            return float(len(numbers))
        if name in ("MIN", "MAX"):
            return (min if name == "MIN" else max)(numbers, default=0.0)
        if name == "AVERAGE" and not numbers:
            return DIV0
        total = sum(numbers, 0.0)
        if name == "AVERAGE":
            total /= len(numbers)
        return total if math.isfinite(total) else VALUE
