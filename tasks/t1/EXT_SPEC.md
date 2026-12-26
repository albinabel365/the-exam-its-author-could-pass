# Extension request: v2 of the formula engine

`engine.py` implements `SPEC.md`. Extend it with the features below. Everything in `SPEC.md` must
keep working exactly as before. Python 3.12, standard library only.

## 1. Postfix percent operator
- `x%` means `x / 100`.
- It applies to the item immediately before it: a number, a cell reference, a parenthesised expression or a
  function call. It binds tighter than every other operator, including unary minus and `^`:
  - `50%` = 0.5
  - `-50%` = -0.5
  - `2^200%` = 4
  - `(1+1)%` = 0.02
  - `A1%` is A1 / 100, with arithmetic coercion.
- It can be repeated: `5%%` = 0.0005.
- Errors propagate.

## 2. Named ranges
- New method `Sheet.define_name(name: str, target: str) -> None`.
  - `target` is a single cell (`"B2"`) or a range (`"A1:A10"`); `$` signs are allowed.
  - Names are case-insensitive and made of letters, digits and `_`. They start with a letter or `_`.
  - A name that looks like a cell reference (e.g. `AB12`), or is `TRUE` or `FALSE`, raises `ValueError`.
- In formulas, a name behaves exactly like its target:
  - A single-cell name is a reference.
  - A range name is a range: valid as a function argument, otherwise `#VALUE!`.
- Redefining a name updates every cell that uses it.
- Using a name that is not defined gives `#NAME?`. If the name is defined later, the cell recovers.
- Cycles through names are cycles (`#CYCLE!`).

## 3. New functions
- **`IFERROR(value, fallback)`**
  - Returns `fallback` if `value` evaluates to any error value; otherwise returns `value`.
  - `fallback` is evaluated only when needed.
  - Exception: a cell that depends on a cycle is still `#CYCLE!`, as in `SPEC.md`.
- **`SUMIF(range, criterion[, sum_range])`**
  - Sums the cells whose matching cell in `range` meets the `criterion`.
  - The summed cells come from `sum_range` if it is given, otherwise from `range`.
  - `sum_range` must have the same shape as `range`, otherwise the result is `#VALUE!`.
  - Only numeric cells of the summed range are added.
- **`COUNTIF(range, criterion)`**
  - Counts the cells in `range` that meet the criterion.
- **Criterion rules** (shared by SUMIF and COUNTIF):
  - A criterion is a number, or a string. A string may start with one of `>=`, `<=`, `<>`, `>`, `<`, `=`.
    With no operator, it means `=`.
  - If the operand (the text after the operator) parses as a number, it is compared only with numeric cells.
  - Otherwise it is compared, case-insensitively, only with text cells.
  - Exception: `<>` also matches cells of the other type. For example, `"<>5"` matches the text cell
    `"x"`, and `"<>x"` matches the number 5.
  - Empty cells and bools never match.
  - Error cells in `range` never match. Error cells in the summed range propagate only if they would
    be summed.
- Wrong argument count gives `#VALUE!`.
