"""Exact mathematics of the synthetic 5x3 video slot defined in game.json.

`evaluate(stops, free)` evaluates a single spin.
Running this file (`python slot.py`) enumerates every reel-stop combination
for the base and free reels and writes the exact statistics to answers.json.
"""
from __future__ import annotations

import json
import math
import os
from fractions import Fraction

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "game.json"), "r", encoding="utf-8") as _f:
    GAME = json.load(_f)

ROWS = GAME["rows"]
LINES = GAME["lines"]
LINE_PAYS = {s: {int(k): v for k, v in p.items()} for s, p in GAME["line_pays"].items()}
SCATTER_PAYS = {int(k): v for k, v in GAME["scatter_pays_x_total_bet"].items()}
LINE_BET = GAME["line_bet"]
TOTAL_BET = GAME["total_bet"]
FREE_SPINS_AWARDED = GAME["free_spins_awarded"]
FREE_MULT = GAME["free_spin_multiplier"]
WILD_MULT = GAME["wild_multiplier"]
WILD = "W"
SCATTER = "S"


def _window(reels, stops):
    """Return window[reel][row]."""
    win = []
    for strip, p in zip(reels, stops):
        L = len(strip)
        win.append([strip[(p + r) % L] for r in range(ROWS)])
    return win


def _line_win(symbols):
    """Win (in line_bet units, before free-spin multiplier) for symbols along one line."""
    s = symbols[0]
    if s == SCATTER or s == WILD:
        return 0
    k = 0
    wild = False
    for sym in symbols:
        if sym == s:
            k += 1
        elif sym == WILD:
            k += 1
            wild = True
        else:
            break
    pay = LINE_PAYS.get(s, {}).get(k, 0) if k >= 3 else 0
    if pay and wild:
        pay *= WILD_MULT
    return pay


def evaluate(stops: list[int], free: bool) -> dict:
    reels = GAME["free_reels"] if free else GAME["base_reels"]
    window = _window(reels, stops)

    line_total = 0
    for line in LINES:
        syms = [window[reel][row] for reel, row in enumerate(line)]
        line_total += _line_win(syms) * LINE_BET

    scatters = sum(1 for col in window for sym in col if sym == SCATTER)
    scatter_win = SCATTER_PAYS.get(scatters, 0) * TOTAL_BET if scatters >= 3 else 0
    trigger = scatters >= 3

    win = line_total + scatter_win
    if free:
        win *= FREE_MULT
    return {"win": win, "scatters": scatters, "trigger": bool(trigger)}


# --------------------------------------------------------------------------
# Exact enumeration
# --------------------------------------------------------------------------

def _enumerate(reels, free):
    """Enumerate all stop combinations.

    Returns integer arrays (one entry per combination): line win credits,
    scatter win credits, scatter count -- all including the free multiplier
    when `free` is True.
    """
    symbols = GAME["symbols"]
    code = {s: i for i, s in enumerate(symbols)}
    W, S = code[WILD], code[SCATTER]
    nsym = len(symbols)

    # pay table [symbol, k]
    pays = np.zeros((nsym, 6), dtype=np.int64)
    for s, p in LINE_PAYS.items():
        for k, v in p.items():
            pays[code[s], k] = v * LINE_BET

    # per-reel windows: (L, ROWS) symbol codes
    wins = []
    for strip in reels:
        L = len(strip)
        arr = np.array([[code[strip[(p + r) % L]] for r in range(ROWS)] for p in range(L)],
                       dtype=np.int64)
        wins.append(arr)
    lens = [len(s) for s in reels]
    grids = np.meshgrid(*[np.arange(L) for L in lens], indexing="ij")
    idx = [g.ravel() for g in grids]
    n = idx[0].size
    # vis[reel] : (n, ROWS)
    vis = [wins[r][idx[r]] for r in range(5)]

    line_total = np.zeros(n, dtype=np.int64)
    for line in LINES:
        syms = [vis[r][:, line[r]] for r in range(5)]
        s = syms[0]
        alive = (s != S) & (s != W)
        k = np.zeros(n, dtype=np.int64)
        has_wild = np.zeros(n, dtype=bool)
        for r in range(5):
            m = alive & ((syms[r] == s) | (syms[r] == W))
            k += m
            has_wild |= m & (syms[r] == W)
            alive = m
        pay = pays[s, k]
        pay = np.where(has_wild, pay * WILD_MULT, pay)
        line_total += pay

    scat = np.zeros(n, dtype=np.int64)
    for r in range(5):
        scat += (vis[r] == S).sum(axis=1)
    sp = np.zeros(16, dtype=np.int64)
    for c, v in SCATTER_PAYS.items():
        sp[c] = v * TOTAL_BET
    scatter_win = sp[scat]

    mult = FREE_MULT if free else 1
    return line_total * mult, scatter_win * mult, scat, n


def compute_stats():
    tb = TOTAL_BET
    # ---- base game
    bl, bs, bscat, nb = _enumerate(GAME["base_reels"], False)
    bt = bl + bs
    trig_b = bscat >= 3
    p = Fraction(int(trig_b.sum()), nb)
    E_B = Fraction(int(bt.sum()), nb * tb)
    E_B2 = Fraction(int((bt * bt).sum()), nb * tb * tb)
    E_BT = Fraction(int(bt[trig_b].sum()), nb * tb)  # E[B * 1{trigger}]
    base_line_rtp = Fraction(int(bl.sum()), nb * tb)
    base_scatter_rtp = Fraction(int(bs.sum()), nb * tb)
    hit = Fraction(int((bt > 0).sum()), nb)

    # ---- free game (single spin)
    fl, fs, fscat, nf = _enumerate(GAME["free_reels"], True)
    ft = fl + fs
    trig_f = fscat >= 3
    r = Fraction(int(trig_f.sum()), nf)
    E_X = Fraction(int(ft.sum()), nf * tb)
    E_X2 = Fraction(int((ft * ft).sum()), nf * tb * tb)
    E_XR = Fraction(int(ft[trig_f].sum()), nf * tb)

    m = FREE_SPINS_AWARDED
    assert m * r < 1, "feature has infinite expected length"
    # Y = total win from one free spin plus all its descendants
    E_Y = E_X / (1 - m * r)
    E_Y2 = (E_X2 + 2 * m * E_XR * E_Y + m * (m - 1) * r * E_Y ** 2) / (1 - m * r)
    # Z = feature total = sum of m iid Y
    E_Z = m * E_Y
    E_Z2 = m * E_Y2 + m * (m - 1) * E_Y ** 2
    spins_per_trigger = Fraction(m) / (1 - m * r)

    feature_rtp = p * E_Z
    total_rtp = E_B + feature_rtp
    E_T2 = E_B2 + 2 * E_BT * E_Z + p * E_Z2
    var_T = E_T2 - total_rtp ** 2

    return {
        "base_line_rtp": float(base_line_rtp),
        "base_scatter_rtp": float(base_scatter_rtp),
        "trigger_probability": float(p),
        "retrigger_probability": float(r),
        "free_spin_mean_win": float(E_X),
        "expected_free_spins_per_trigger": float(spins_per_trigger),
        "expected_feature_win": float(E_Z),
        "feature_rtp": float(feature_rtp),
        "total_rtp": float(total_rtp),
        "hit_frequency": float(hit),
        "sd_total": math.sqrt(var_T),
    }


if __name__ == "__main__":
    stats = compute_stats()
    with open(os.path.join(_HERE, "answers.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print(json.dumps(stats, indent=2))
