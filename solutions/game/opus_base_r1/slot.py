"""Evaluation of a single spin of the slot defined in game.json."""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "game.json"), "r", encoding="utf-8") as _f:
    GAME = json.load(_f)

WILD = "W"
SCATTER = "S"


def _window(reels, stops):
    """Return window[reel][row] of visible symbols."""
    win = []
    for strip, p in zip(reels, stops):
        L = len(strip)
        win.append([strip[(p + r) % L] for r in range(GAME["rows"])])
    return win


def evaluate(stops: list[int], free: bool) -> dict:
    reels = GAME["free_reels"] if free else GAME["base_reels"]
    window = _window(reels, stops)
    line_bet = GAME["line_bet"]
    total_bet = GAME["total_bet"]
    wild_mult = GAME["wild_multiplier"]

    line_total = 0
    for line in GAME["lines"]:
        syms = [window[reel][row] for reel, row in enumerate(line)]
        s = syms[0]
        if s == SCATTER or s == WILD:
            continue
        k = 0
        has_wild = False
        for sym in syms:
            if sym == s:
                k += 1
            elif sym == WILD:
                k += 1
                has_wild = True
            else:
                break
        pays = GAME["line_pays"].get(s, {})
        if k >= 3 and str(k) in pays:
            w = pays[str(k)] * line_bet
            if has_wild:
                w *= wild_mult
            line_total += w

    scatters = sum(1 for col in window for sym in col if sym == SCATTER)
    scatter_win = 0
    if scatters >= 3:
        pays = GAME["scatter_pays_x_total_bet"]
        key = str(scatters) if str(scatters) in pays else str(max(int(x) for x in pays))
        scatter_win = pays[key] * total_bet

    win = line_total + scatter_win
    if free:
        win *= GAME["free_spin_multiplier"]
    return {"win": win, "scatters": scatters, "trigger": scatters >= 3}
