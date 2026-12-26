"""Builds public/game.json for the game-math task (deterministic)."""
import json, random, pathlib

SYMS = ["W", "S", "H1", "H2", "M1", "M2", "L1", "L2", "L3"]
PAY = {"H1": {3: 15, 4: 60, 5: 250}, "H2": {3: 12, 4: 40, 5: 150}, "M1": {3: 8, 4: 25, 5: 80},
       "M2": {3: 6, 4: 20, 5: 60}, "L1": {3: 4, 4: 12, 5: 40}, "L2": {3: 3, 4: 8, 5: 30}, "L3": {3: 2, 4: 6, 5: 25}}
LINES = [[1, 1, 1, 1, 1], [0, 0, 0, 0, 0], [2, 2, 2, 2, 2], [0, 1, 2, 1, 0], [2, 1, 0, 1, 2],
         [0, 0, 1, 2, 2], [2, 2, 1, 0, 0], [1, 0, 0, 0, 1], [1, 2, 2, 2, 1], [0, 1, 1, 1, 0]]

def strip(rng, length, wilds, scat=1):
    body = {"H1": 1, "H2": 2, "M1": 2, "M2": 3, "L1": 3, "L2": 3}
    s = ["W"] * wilds + ["S"] * scat
    for k, v in body.items():
        s += [k] * v
    s += ["L3"] * (length - len(s))
    assert len(s) == length, (length, len(s))
    rng.shuffle(s)
    return s

rng = random.Random(20261227)
base = [strip(rng, 17, 0), strip(rng, 19, 1), strip(rng, 21, 1), strip(rng, 19, 1), strip(rng, 17, 0)]
free = [strip(rng, 17, 0), strip(rng, 19, 1), strip(rng, 21, 1), strip(rng, 19, 1), strip(rng, 17, 0)]
game = {"symbols": SYMS, "rows": 3, "base_reels": base, "free_reels": free, "lines": LINES,
        "line_pays": PAY, "scatter_pays_x_total_bet": {"3": 2, "4": 10, "5": 50},
        "line_bet": 1, "total_bet": 10, "free_spins_awarded": 8, "free_spin_multiplier": 2, "wild_multiplier": 2}
p = pathlib.Path(__file__).parent / "public"; p.mkdir(exist_ok=True)
(p / "game.json").write_text(json.dumps(game, indent=1))
print([len(r) for r in base], [len(r) for r in free])
