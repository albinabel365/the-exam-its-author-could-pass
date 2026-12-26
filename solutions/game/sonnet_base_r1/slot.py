"""Single-spin evaluator for the slot defined in game.json."""

import json
from pathlib import Path

GAME = json.loads((Path(__file__).parent / "game.json").read_text(encoding="utf-8"))


def evaluate(stops: list[int], free: bool) -> dict:
    reels = GAME["free_reels" if free else "base_reels"]
    # window[reel][row]
    window = [
        [strip[(stop + row) % len(strip)] for row in range(GAME["rows"])]
        for strip, stop in zip(reels, stops, strict=True)
    ]

    win = 0
    for line in GAME["lines"]:
        symbols = [window[reel][row] for reel, row in enumerate(line)]
        first = symbols[0]
        if first == "S":
            continue
        count = 1
        while count < len(symbols) and symbols[count] in (first, "W"):
            count += 1
        if count < 3:
            continue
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
