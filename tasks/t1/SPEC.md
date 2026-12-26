# Task: a spreadsheet formula engine in Python

Write `engine.py` (Python 3.12, standard library only) exposing:

```python
class Sheet:
    def set(self, ref: str, raw: str) -> None: ...
    def get(self, ref: str): ...   # computed value of the cell
```

## Cells
- References are a column of letters followed by a row number: `A1`, `b7`, `AA10`. They are case-insensitive.
  An optional `$` before the column and/or row (`$A$1`, `A$1`) is accepted and ignored.
- `raw` is the text a user types:
  - `""` makes the cell empty.
  - Text that parses as a number (`"42"`, `"-3.5"`, `"1e3"`) is a number.
  - Text starting with `=` is a formula.
  - Anything else is a string, kept exactly as typed.
- `get` returns one of:
  - `int` or `float`. Return `int` when the value is integral, e.g. `=2*3` gives `6` and `=7/2` gives `3.5`.
  - `str`.
  - `bool`.
  - `None` for an empty cell that was never set, or was set to `""`. A formula whose result is
    empty (e.g. `=A1` where `A1` is empty) gives `0`.
  - An error string: one of `"#DIV/0!"`, `"#REF!"`, `"#NAME?"`, `"#VALUE!"`, `"#CYCLE!"`, `"#PARSE!"`.
- Values must always reflect the current contents of every cell. Changing a cell updates everything that depends on it.

## Formula language
- Literals:
  - numbers (`3`, `2.5`, `.5`, `1e-3`)
  - strings in double quotes (`"abc"`; `""` inside a string is an escaped quote)
  - `TRUE` and `FALSE`
- Cell references and ranges: `A1:B3` is a rectangle, and the corners may be given in any order.
  A range is only valid as a function argument. Anywhere else it gives `#VALUE!`.
- Operators, from lowest to highest precedence:
  1. Comparison: `=`, `<>`, `<`, `>`, `<=`, `>=`. These give a bool. Comparing two strings is
     case-insensitive. A number is always less than a string.
  2. `&`: string concatenation. Numbers are converted to text, with integral floats shown without `.0`.
     Bools become `TRUE` or `FALSE`, and empty becomes `""`.
  3. `+`, `-`.
  4. `*`, `/`.
  5. `^`: power, which is right-associative (`2^3^2` = 512).
  6. Unary `-` and `+`. These bind tighter than `^`, so `-2^2` = 4.
- Binary operators of the same precedence are left-associative, except `^`.
- Arithmetic coercion:
  - empty → 0
  - bool → 1 or 0
  - a string that parses as a number → that number
  - any other string → `#VALUE!`
- Division by zero gives `#DIV/0!`.
- Function names are case-insensitive. An unknown function gives `#NAME?`.
- A malformed formula gives `#PARSE!`.

## Functions
- `SUM`, `MIN`, `MAX`, `AVERAGE`, `COUNT`:
  - Arguments may be values or ranges.
  - Inside ranges, only numbers count. Strings, bools and empties are ignored.
  - Direct arguments are coerced as in arithmetic.
  - `MIN` and `MAX` of nothing give 0.
  - `AVERAGE` of nothing gives `#DIV/0!`.
  - `COUNT` counts the numbers. It never returns an error: it ignores errors and non-numbers.
- `IF(cond, a, b)`: `b` defaults to `FALSE`. Only the chosen branch is evaluated, so an error in the
  other branch does not matter. `cond` is coerced to a bool: a nonzero number is true, and empty is false.
- `AND` and `OR`: one or more arguments, which may include ranges. `NOT(x)`.
- `ROUND(x, n)` rounds half away from zero, working on the number's shortest decimal representation
  (`ROUND(2.5,0)` = 3, `ROUND(-2.5,0)` = -3, `ROUND(2.675,2)` = 2.68). `n` may be negative
  (`ROUND(1234,-2)` = 1200). `ABS(x)`.
- `CONCAT(...)` joins values and ranges as text. `LEN(s)` gives the length of the text.
- Calling a function with the wrong number of arguments gives `#VALUE!`.

## Errors
- An error in any operand propagates, so the result is that error.
  - For multiple errors, the first error in left-to-right evaluation order wins.
- A reference to an invalid cell (e.g. `A0`) gives `#REF!`.
- Every cell on a reference cycle evaluates to `#CYCLE!`, and so does every cell that depends on one.
  Once the cycle is broken, the values recover.

## Performance
- A chain of 20,000 cells (`A2` = `=A1+1`, `A3` = `=A2+1`, ...) must set and evaluate in under 3 seconds total.
- It must not hit Python's recursion limit.
- Changing `A1` afterwards must update `A20000` correctly.

## Deliverable
`engine.py` in the current directory. You may add your own tests, but only `engine.py` is graded,
by a hidden test suite that covers everything above.
