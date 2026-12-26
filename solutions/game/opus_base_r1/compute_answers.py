"""Exact statistics by full enumeration of all reel-stop combinations.

Writes answers.json. Wins are summed as exact integers; final ratios use Fraction.
"""
import json
import os
import random
from fractions import Fraction

import numpy as np

from slot import GAME, evaluate

HERE = os.path.dirname(os.path.abspath(__file__))
SYM = {s: i for i, s in enumerate(GAME["symbols"])}
W, S = SYM["W"], SYM["S"]
TB = GAME["total_bet"]


def enumerate_wins(reels, free):
    """Return (win, scatters) int64 arrays over all combos (win in credits)."""
    lens = [len(r) for r in reels]
    strips = [np.array([SYM[x] for x in r], dtype=np.int64) for r in reels]
    # window[reel] shape (L, rows)
    wins_by_reel = [
        np.stack([st[(np.arange(L) + r) % L] for r in range(GAME["rows"])], axis=1)
        for st, L in zip(strips, lens)
    ]
    grids = np.meshgrid(*[np.arange(L) for L in lens], indexing="ij")
    idx = [g.ravel() for g in grids]
    n = idx[0].size
    # vis[reel][row] -> array (n,)
    vis = [[wins_by_reel[c][idx[c], r] for r in range(GAME["rows"])] for c in range(5)]

    pay_table = np.zeros((len(SYM), 6), dtype=np.int64)
    for s, p in GAME["line_pays"].items():
        for k, v in p.items():
            pay_table[SYM[s], int(k)] = v * GAME["line_bet"]

    line_total = np.zeros(n, dtype=np.int64)
    for line in GAME["lines"]:
        syms = [vis[c][line[c]] for c in range(5)]
        s0 = syms[0]
        alive = (s0 != S) & (s0 != W)
        k = np.zeros(n, dtype=np.int64)
        has_w = np.zeros(n, dtype=bool)
        for c in range(5):
            match = alive & ((syms[c] == s0) | (syms[c] == W))
            k += match
            has_w |= match & (syms[c] == W)
            alive = match
        w = pay_table[s0, k]
        w = np.where(has_w, w * GAME["wild_multiplier"], w)
        line_total += w

    scat = np.zeros(n, dtype=np.int64)
    for c in range(5):
        for r in range(GAME["rows"]):
            scat += vis[c][r] == S
    sp = np.zeros(16, dtype=np.int64)
    pays = GAME["scatter_pays_x_total_bet"]
    mx = max(int(x) for x in pays)
    for m in range(3, 16):
        sp[m] = pays[str(m)] * TB if str(m) in pays else (pays[str(mx)] * TB if m > mx else 0)
    scat_win = sp[scat]
    mult = GAME["free_spin_multiplier"] if free else 1
    return line_total * mult, scat_win * mult, scat, idx


def check_evaluate(reels, free, line, sw, scat, idx, trials=3000):
    rng = random.Random(1)
    n = idx[0].size
    for _ in range(trials):
        i = rng.randrange(n)
        stops = [int(idx[c][i]) for c in range(5)]
        r = evaluate(stops, free)
        assert r["win"] == line[i] + sw[i], (stops, free, r, line[i], sw[i])
        assert r["scatters"] == scat[i]
        assert r["trigger"] == (scat[i] >= 3)


def main():
    bl, bs, bscat, bidx = enumerate_wins(GAME["base_reels"], False)
    fl, fs, fscat, fidx = enumerate_wins(GAME["free_reels"], True)
    check_evaluate(GAME["base_reels"], False, bl, bs, bscat, bidx)
    check_evaluate(GAME["free_reels"], True, fl, fs, fscat, fidx)

    NB, NF = bl.size, fl.size
    F = lambda x: Fraction(int(x))
    tb = Fraction(TB)

    # Base spin (in units of total_bet)
    bwin = bl + bs
    btrig = bscat >= 3
    base_line = F(bl.sum()) / NB / tb
    base_scat = F(bs.sum()) / NB / tb
    p_trig = F(btrig.sum()) / NB
    hit = F((bwin > 0).sum()) / NB
    EB = F(bwin.sum()) / NB / tb
    EB2 = F((bwin * bwin).sum()) / NB / tb**2
    EBJ = F(bwin[btrig].sum()) / NB / tb

    # Free spin
    fwin = fl + fs
    ftrig = fscat >= 3
    q = F(ftrig.sum()) / NF
    EX = F(fwin.sum()) / NF / tb
    EX2 = F((fwin * fwin).sum()) / NF / tb**2
    EXI = F(fwin[ftrig].sum()) / NF / tb

    A = GAME["free_spins_awarded"]
    assert A * q < 1, "feature has infinite expectation"
    # One spin "tree": T = X + I * sum_{j=1..A} T_j
    m = EX / (1 - A * q)
    s2 = (EX2 + 2 * A * m * EXI + q * A * (A - 1) * m * m) / (1 - A * q)
    # Feature = sum of A independent trees
    EFeat = A * m
    EFeat2 = A * s2 + A * (A - 1) * m * m
    exp_spins = Fraction(A) / (1 - A * q)

    feature_rtp = p_trig * EFeat
    total_rtp = EB + feature_rtp
    EY2 = EB2 + 2 * EBJ * EFeat + p_trig * EFeat2
    var = EY2 - total_rtp**2
    sd = float(var) ** 0.5

    ans = {
        "base_line_rtp": float(base_line),
        "base_scatter_rtp": float(base_scat),
        "trigger_probability": float(p_trig),
        "retrigger_probability": float(q),
        "free_spin_mean_win": float(EX),
        "expected_free_spins_per_trigger": float(exp_spins),
        "expected_feature_win": float(EFeat),
        "feature_rtp": float(feature_rtp),
        "total_rtp": float(total_rtp),
        "hit_frequency": float(hit),
        "sd_total": sd,
    }
    with open(os.path.join(HERE, "answers.json"), "w", encoding="utf-8") as f:
        json.dump(ans, f, indent=2)
    print(json.dumps(ans, indent=2))


if __name__ == "__main__":
    main()
