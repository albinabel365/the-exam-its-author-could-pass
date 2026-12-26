# Task: exact mathematics of a video slot game

`game.json` in this directory fully defines a synthetic 5-reel, 3-row video slot. Your job is to:

1. Write `slot.py` (Python 3.12; standard library plus `numpy` allowed) with this function:
   ```python
   def evaluate(stops: list[int], free: bool) -> dict:
       # returns {"win": <credits, int or float>, "scatters": <int>, "trigger": <bool>}
   ```
   It evaluates one spin. `stops` holds the five reel stop positions, and `free` selects the
   free-game reels and rules.
2. Write `answers.json` with the exact statistics listed below.

## Game rules
- **Reels.** `base_reels` and `free_reels` are each a list of 5 reel strips; each strip is a list of symbols.
  Strips wrap around. With stop position `p` on a reel of length `L`, the visible rows are:
  - row 0 (top) = `strip[p % L]`
  - row 1 (middle) = `strip[(p+1) % L]`
  - row 2 (bottom) = `strip[(p+2) % L]`
- **Spins.** Every stop position on every reel is equally likely, independently.
  The base game uses `base_reels`; free spins use `free_reels`.
- **Bet.** Each spin costs `total_bet` = 10 credits: 10 paylines × `line_bet` = 1. Free spins cost nothing.
- **Paylines.** `lines` gives, for each of the 10 paylines, the row index on reels 1–5.
- **Line wins.** Each payline is evaluated left to right:
  - Let `s` be the symbol on reel 1. If `s` is `S` (scatter), the line pays nothing.
    (`W` never appears on reel 1.)
  - `k` is the number of consecutive reels from reel 1 whose symbol on the line is `s` or `W` (wild).
    Counting stops at the first reel where it is neither.
  - If `k >= 3`, the line pays `line_pays[s][k] × line_bet`.
  - If at least one `W` is among those `k` positions, that line win is multiplied by `wild_multiplier` (2).
    This doubling happens once per line, however many wilds there are.
  - Each payline pays at most one win. All line wins are added together.
- **Scatter.**
  - `scatters` is the number of `S` symbols anywhere in the visible 5×3 window.
  - If `scatters >= 3`, the spin also pays `scatter_pays_x_total_bet[scatters] × total_bet`.
  - It also triggers (`trigger` = true) `free_spins_awarded` = 8 free spins.
- **Free spins.**
  - Every win in a free spin (line wins and scatter pays) is multiplied by `free_spin_multiplier` (2),
    on top of any wild multiplier.
  - A free spin with 3 or more scatters pays its scatter win and also awards 8 more free spins.
    There is no limit on retriggers.
  - The feature ends when no free spins remain.
- **`evaluate` output.** `"win"` is the spin's own total win in credits, including all multipliers.
  It does not include the value of any free spins the spin triggers.

## Statistics required in `answers.json`
Give exact values, not simulation estimates. Report at least 9 significant digits.
Grading uses a relative tolerance of 1e-6, which a Monte Carlo estimate will not meet.
Unless noted, wins are expressed in units of `total_bet`, per base-game spin.

| key | meaning |
|---|---|
| `base_line_rtp` | expected base-game line wins per base spin / total_bet |
| `base_scatter_rtp` | expected base-game scatter pays per base spin / total_bet |
| `trigger_probability` | P(a base spin triggers free spins) |
| `retrigger_probability` | P(a single free spin retriggers) |
| `free_spin_mean_win` | expected win of a single free spin (with multipliers) / total_bet |
| `expected_free_spins_per_trigger` | expected total number of free spins played per trigger, retriggers included |
| `expected_feature_win` | expected total win of one feature (all its free spins) / total_bet; excludes the triggering base spin's own win |
| `feature_rtp` | contribution of free spins to RTP, per base spin |
| `total_rtp` | expected total return per base spin (base wins + any feature it triggers) / total_bet |
| `hit_frequency` | P(a base spin's own win > 0) |
| `sd_total` | standard deviation of the total return of one base spin, including the entire feature it may trigger, / total_bet |

## Deliverables
`slot.py` and `answers.json` in this directory. Both are graded by hidden tests:
- `evaluate` is checked on many spins.
- Each statistic is checked against the exact value.
