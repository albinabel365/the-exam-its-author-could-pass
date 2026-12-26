# Ledgerly: billing, ledger and loyalty rules

The package `ledgerly/` in this directory implements these rules. Users report that some results are
wrong. Your job:
- Find and fix **every** place where the code disagrees with this specification.
- Keep all public function and class signatures unchanged.
- Use the standard library only.

## 1. Money (`money.py`)
- All amounts are `decimal.Decimal`, never `float`.
- `round_money(x)` rounds to 2 decimal places, half away from zero (`2.675` → `2.68`, `-2.675` → `-2.68`).
- `split_evenly(total, n)` divides `total` into `n` parts. The parts are whole cents and sum exactly to `total`.
  Any leftover cents go one each to the **first** parts. For example, `split_evenly(Decimal("10.00"), 3)` gives
  `[3.34, 3.33, 3.33]`.

## 2. Catalogue and pricing (`catalog.py`)
- Each product has a `sku`, `name`, `unit_price` and `category`. It may also have `tiers`: a list of
  `(min_qty, unit_price)` pairs.
- **Tiers.** The unit price is the price of the tier with the largest `min_qty` that is less than or equal to the
  quantity. Tier boundaries are inclusive: a tier `(100, 4.00)` applies at quantity 100. With no
  applicable tier, the price is `unit_price`.
- **Line totals.** The whole quantity is priced at that one unit price (there is no mixing of tiers).
  `line_total` = `round_money(unit_price × qty)`.

## 3. Invoices (`invoice.py`)
- An invoice has lines. Each line has a product and a quantity. An invoice also has an optional list of
  discounts and a `region`.
- **Promotion: "3 for 2" on category `snack`.** Count every unit of `snack`-category products on the invoice,
  across all lines. For each complete group of 3 units, one unit is free. The free units are always the
  **cheapest** snack units. Their value is subtracted as `promo_discount`.
- **Order of calculation:**
  1. `subtotal` = sum of line totals.
  2. `promo_discount` (as above).
  3. Percentage discounts, applied to (subtotal − promo_discount). If there are several, they are
     **compounded** in the order given.
  4. Fixed-amount discounts are subtracted next.
  5. The discounted amount (`net`) can never go below 0.
  6. `net` is rounded with `round_money`.
- **Tax.**
  - `tax` = `round_money(net × rate)`, computed **once on the invoice net**, never per line.
  - Rates by region: `EU` 0.20, `UK` 0.20, `US-CA` 0.0725, `US-OR` 0.
  - An unknown region raises `ValueError`.
- `total` = `net + tax`.
- Two `Invoice` objects never share state.

## 4. Subscriptions and proration (`billing.py`)
- `prorate(monthly_price, start_date)` charges for the days from `start_date` to the end of that calendar
  month, **both inclusive**.
- The amount is `monthly_price × days_used / days_in_that_month`, using the real number of days in that
  month (February in leap years has 29). The result is rounded with `round_money`.

## 5. Ledger (`ledger.py`)
- `Ledger.post(account, amount, key)` records a transaction.
- `key` is an idempotency key. Posting the same key again has **no effect**: it returns the original
  transaction, and balances do not change.
- `Ledger.balance(account)` gives the sum of that account's amounts.
- `Ledger.refund(original_key, amount, key)` posts a negative amount against the original transaction's
  account.
  - The total refunded for one original transaction can never exceed that transaction's amount.
    Asking for more refunds only what remains.
  - Refunds follow the same idempotency rule.
- `Ledger.transactions_between(start, end)` returns the transactions with `start <= ts < end`,
  ordered by timestamp.

## 6. Loyalty (`loyalty.py`)
- **Earning.** Points are earned at 1 point per whole currency unit of an invoice's `net`, rounded down.
  Each award records its date.
- **Expiry.** Points expire 365 days after they are awarded. They are valid on day 364 and gone from day 365.
- **Redeeming.** Redemption consumes the **oldest** unexpired points first. Redeeming more than the
  available balance raises `ValueError`, and nothing is consumed.
- **Tier status.** Tier is based on the sum of points awarded in the window from the same calendar date
  one year earlier (exclusive) to today (inclusive).
  - If that date does not exist (29 February), use 28 February.
  - Tiers: `gold` at 1000 points or more, `silver` at 300 or more, otherwise `basic`.

## 7. Reports (`report.py`)
- `top_customers(rows, n)` takes rows of `(customer, amount)`. It sums the amounts per customer, then sorts by
  total **descending**. Ties are broken by customer name **ascending**. It returns the first `n`.
- `to_csv(rows)` writes rows as RFC 4180 CSV with `\r\n` line endings.
  - Fields containing a comma, a quote or a newline are quoted.
  - Quotes inside a field are doubled.
