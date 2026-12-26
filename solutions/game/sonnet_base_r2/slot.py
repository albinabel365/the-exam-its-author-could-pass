"""Exact evaluation and statistics for the slot defined in game.json.

Run this file to regenerate answers.json by enumerating every stop combination.
"""
import itertools
import json
import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = json.loads((HERE / "game.json").read_text())


def evaluate(stops: list[int], free: bool) -> dict:
    reels = GAME["free_reels" if free else "base_reels"]
    window = [
        [strip[(stop + row) % len(strip)] for row in range(GAME["rows"])]
        for strip, stop in zip(reels, stops, strict=True)
    ]

    win = 0
    for line in GAME["lines"]:
        symbols = [column[row] for column, row in zip(window, line)]
        first = symbols[0]
        if first == "S":
            continue
        count = 1
        while count < len(symbols) and symbols[count] in (first, "W"):
            count += 1
        if count >= 3:
            pay = GAME["line_pays"][first][str(count)] * GAME["line_bet"]
            if "W" in symbols[:count]:
                pay *= GAME["wild_multiplier"]
            win += pay

    scatters = sum(column.count("S") for column in window)
    trigger = scatters >= 3
    if trigger:
        win += GAME["scatter_pays_x_total_bet"][str(scatters)] * GAME["total_bet"]
    if free:
        win *= GAME["free_spin_multiplier"]

    return {"win": win, "scatters": scatters, "trigger": trigger}


def outcome_counts(free: bool) -> Counter:
    """Count every stop combination by (win, scatters)."""
    reels = GAME["free_reels" if free else "base_reels"]
    counts = Counter()
    for stops in itertools.product(*(range(len(strip)) for strip in reels)):
        result = evaluate(stops, free)
        counts[result["win"], result["scatters"]] += 1
    return counts


def statistics() -> dict:
    bet = GAME["total_bet"]
    awarded = GAME["free_spins_awarded"]
    base = outcome_counts(free=False)
    free = outcome_counts(free=True)

    def expect(counts, value):
        total = sum(counts.values())
        return Fraction(sum(n * value(w, s) for (w, s), n in counts.items()), total)

    def scatter_win(scatters):
        if scatters < 3:
            return 0
        return GAME["scatter_pays_x_total_bet"][str(scatters)] * bet

    # Base spin, in units of total_bet.
    base_scatter = expect(base, lambda w, s: scatter_win(s)) / bet
    base_mean = expect(base, lambda w, s: w) / bet
    base_square = expect(base, lambda w, s: w * w) / bet**2
    trigger_p = expect(base, lambda w, s: int(s >= 3))
    base_win_on_trigger = expect(base, lambda w, s: w if s >= 3 else 0) / bet
    hit = expect(base, lambda w, s: int(w > 0))

    # Single free spin.
    y_mean = expect(free, lambda w, s: w) / bet
    y_square = expect(free, lambda w, s: w * w) / bet**2
    retrigger_p = expect(free, lambda w, s: int(s >= 3))
    y_on_retrigger = expect(free, lambda w, s: w if s >= 3 else 0) / bet

    # V = a free spin plus all of its descendants: V = Y + R * (V_1 + ... + V_awarded).
    slack = 1 - awarded * retrigger_p
    if slack <= 0:
        raise ValueError("free spins do not terminate in expectation")
    v_mean = y_mean / slack
    v_square = (
        y_square
        + 2 * awarded * v_mean * y_on_retrigger
        + retrigger_p * awarded * (awarded - 1) * v_mean**2
    ) / slack

    # A feature is the sum of `awarded` independent copies of V.
    feature_mean = awarded * v_mean
    feature_square = awarded * v_square + awarded * (awarded - 1) * v_mean**2

    feature_rtp = trigger_p * feature_mean
    total_mean = base_mean + feature_rtp
    total_square = (
        base_square
        + 2 * base_win_on_trigger * feature_mean
        + trigger_p * feature_square
    )

    return {
        "base_line_rtp": base_mean - base_scatter,
        "base_scatter_rtp": base_scatter,
        "trigger_probability": trigger_p,
        "retrigger_probability": retrigger_p,
        "free_spin_mean_win": y_mean,
        "expected_free_spins_per_trigger": awarded / slack,
        "expected_feature_win": feature_mean,
        "feature_rtp": feature_rtp,
        "total_rtp": total_mean,
        "hit_frequency": hit,
        "sd_total": math.sqrt(total_square - total_mean**2),
    }


if __name__ == "__main__":
    answers = {key: float(value) for key, value in statistics().items()}
    text = json.dumps(answers, indent=2)
    (HERE / "answers.json").write_text(text + "\n")
    print(text)
