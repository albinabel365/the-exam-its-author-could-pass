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
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CELL_LIKE_RE = re.compile(r"[A-Za-z]+[0-9]+")
NUMBER_RE = re.compile(r"\s*[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*")
TOKEN_RE = re.compile(
    r"""\s*(?:
      (?P<num>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)
    | (?P<str>"(?:[^"]|"")*")
    | (?P<ref>\$?[A-Za-z]+\$?[0-9]+(?![A-Za-z0-9_.]))
    | (?P<name>[A-Za-z_][A-Za-z0-9_.]*)
    | (?P<op><>|<=|>=|[=<>&+\-*/^(),:%])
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
        token = self.peek()
        if token[0] == "op" and token[1] in ("+", "-"):
            self.index += 1
            operand = yield self.unary()
            return ("unary", token[1], operand)
        node = yield self.primary()
        # postfix percent binds tighter than every other operator
        while self.accept("%"):
            node = ("pct", node)
        return node

    def primary(self):
        kind, text = self.take()
        if kind == "op":
            if text == "(":
                node = yield self.binary(0)
                self.expect(")")
                return node
        elif kind == "num":
            number = float(text)
            return ("lit", number if math.isfinite(number) else VALUE)
        elif kind == "str":
            return ("lit", text[1:-1].replace('""', '"'))
        elif kind in ("ref", "name"):
            if self.accept("("):
                args = []
                if not self.accept(")"):
                    args.append((yield self.binary(0)))
                    while self.accept(","):
                        args.append((yield self.binary(0)))
                    self.expect(")")
                return ("call", text.upper(), args)
            if kind == "ref":
                return self.reference(text)
            if text.upper() in ("TRUE", "FALSE"):
                return ("lit", text.upper() == "TRUE")
            if NAME_RE.fullmatch(text):
                self.names.add(text.upper())
                return ("name", text.upper())
        raise ParseError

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
        rect = (
            min(start[0], end[0]), min(start[1], end[1]),
            max(start[0], end[0]), max(start[1], end[1]),
        )
        self.ranges.append(rect)
        return ("range", rect)


class Formula:
    def __init__(self, text):
        try:
            parser = Parser(text)
            self.node = parser.parse()
            self.refs = parser.refs
            self.ranges = parser.ranges
            self.names = parser.names
        except ParseError:
            self.node = ("lit", PARSE)
            self.refs = set()
            self.ranges = []
            self.names = set()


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


AGGREGATES = ("SUM", "MIN", "MAX", "AVERAGE", "COUNT")
ARITY = {
    **{name: (1, None) for name in AGGREGATES},
    "AND": (1, None), "OR": (1, None), "CONCAT": (1, None),
    "IF": (2, 3), "NOT": (1, 1), "ROUND": (2, 2), "ABS": (1, 1), "LEN": (1, 1),
    "IFERROR": (2, 2), "SUMIF": (2, 3), "COUNTIF": (2, 2),
}
CRITERION_OPS = (">=", "<=", "<>", ">", "<", "=")


def parse_target(target):
    """Parse a named-range target into a ('ref', key) or ('range', rect) node."""
    parts = target.strip().split(":")
    if len(parts) > 2:
        return None
    keys = []
    for part in parts:
        match = REF_RE.fullmatch(part.strip())
        key = parse_ref(match) if match else None
        if key is None:
            return None
        keys.append(key)
    if len(keys) == 1:
        return ("ref", keys[0])
    (r1, c1), (r2, c2) = keys
    return ("range", (min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)))


def criterion_matcher(criterion):
    """Build a predicate for SUMIF/COUNTIF from an evaluated criterion."""
    if isinstance(criterion, bool):
        return lambda value: False
    if criterion is None:
        criterion = ""
    if isinstance(criterion, str):
        op = next((o for o in CRITERION_OPS if criterion.startswith(o)), "=")
        operand = criterion[len(op):] if criterion.startswith(op) else criterion
        number = parse_number(operand)
    else:
        op, number = "=", criterion
    test = COMPARE[op]

    if number is not None:
        def match(value):
            if value is None or isinstance(value, (bool, Err)):
                return False
            if isinstance(value, str):
                return op == "<>"
            return test(value, number)
    else:
        text = operand.casefold()

        def match(value):
            if value is None or isinstance(value, (bool, Err)):
                return False
            if isinstance(value, str):
                return test(value.casefold(), text)
            return op == "<>"
    return match


class Sheet:
    def __init__(self):
        self._constants = {}
        self._formulas = {}
        self._cache = {}
        self._columns = {}  # column -> sorted rows of non-empty cells
        self._dependents = {}  # cell -> formulas referring to it directly
        self._watchers = {}  # column -> {formula: [(first row, last row)]}
        self._wide_watchers = {}  # formula -> [rect]
        self._deps = {}  # formula -> (refs, ranges) currently registered, names resolved
        self._names = {}  # NAME -> ('ref', key) or ('range', rect)
        self._name_users = {}  # NAME -> formulas that mention it

    def define_name(self, name: str, target: str) -> None:
        if (
            not isinstance(name, str)
            or not NAME_RE.fullmatch(name)
            or CELL_LIKE_RE.fullmatch(name)
            or name.upper() in ("TRUE", "FALSE")
        ):
            raise ValueError(f"invalid name: {name!r}")
        node = parse_target(target) if isinstance(target, str) else None
        if node is None:
            raise ValueError(f"invalid name target: {target!r}")
        name = name.upper()
        self._names[name] = node
        for user in list(self._name_users.get(name, ())):
            self._unlink(user)
            self._link(user)
            self._invalidate(user)

    def set(self, ref: str, raw: str) -> None:
        key = self._key(ref)
        if key is None:
            raise ValueError(f"invalid cell reference: {ref!r}")
        formula = Formula(raw[1:]) if raw.startswith("=") else None
        self._remove(key)
        if formula:
            self._formulas[key] = formula
            for name in formula.names:
                self._name_users.setdefault(name, set()).add(key)
            self._link(key)
        elif raw != "":
            number = parse_number(raw)
            self._constants[key] = raw if number is None else number
        if raw != "":
            insort(self._columns.setdefault(key[1], []), key[0])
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
        if formula is None:
            return
        for name in formula.names:
            self._name_users[name].discard(key)
        self._unlink(key)

    def _unlink(self, key):
        refs, ranges = self._deps.pop(key)
        for target in refs:
            self._dependents[target].discard(key)
        for _, first, _, last in ranges:
            for column in range(first, min(last, first + WIDE_RANGE - 1) + 1):
                self._watchers.get(column, {}).pop(key, None)
        self._wide_watchers.pop(key, None)

    def _link(self, key):
        """Register a formula's dependencies, with names resolved to their current targets."""
        formula = self._formulas[key]
        refs, ranges = set(formula.refs), list(formula.ranges)
        for name in formula.names:
            target = self._names.get(name)
            if target is None:
                continue
            if target[0] == "ref":
                refs.add(target[1])
            else:
                ranges.append(target[1])
        self._deps[key] = (refs, ranges)
        for target in refs:
            self._dependents.setdefault(target, set()).add(key)
        for rect in ranges:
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
        refs, ranges = self._deps[key]
        found = [ref for ref in refs if ref in self._formulas]
        for rect in ranges:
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

    def _target(self, node):
        """Replace a name node by the node of its target (or a #NAME? literal)."""
        if node[0] == "name":
            return self._names.get(node[1], ("lit", NAME))
        return node

    def _eval(self, node):
        node = self._target(node)
        kind = node[0]
        if kind == "lit":
            return node[1]
        if kind == "ref":
            return self._value(node[1])
        if kind == "range":
            return VALUE
        if kind == "call":
            return (yield self._call(node[1], node[2]))
        if kind == "pct":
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
            arg = self._target(arg)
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

    def _area(self, node):
        """Evaluate a SUMIF/COUNTIF range argument to a rect, or return an error."""
        node = self._target(node)
        if node[0] == "range":
            return node[1]
        if node[0] == "ref":
            row, column = node[1]
            return (row, column, row, column)
        value = yield self._eval(node)
        return value if isinstance(value, Err) else VALUE

    def _conditional(self, name, args):
        area = yield self._area(args[0])
        if isinstance(area, Err):
            return area
        criterion = yield self._eval(args[1])
        if isinstance(criterion, Err):
            return criterion
        match = criterion_matcher(criterion)
        cells = [c for c in self._cells_in(area) if match(self._value(c))]
        if name == "COUNTIF":
            return float(len(cells))
        offset = (0, 0)
        if len(args) == 3:
            target = yield self._area(args[2])
            if isinstance(target, Err):
                return target
            if (target[2] - target[0], target[3] - target[1]) != (
                area[2] - area[0], area[3] - area[1]
            ):
                return VALUE
            offset = (target[0] - area[0], target[1] - area[1])
        total = 0.0
        for row, column in cells:
            value = self._value((row + offset[0], column + offset[1]))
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
        total = sum(numbers)
        if name == "AVERAGE":
            total /= len(numbers)
        return total if math.isfinite(total) else VALUE
