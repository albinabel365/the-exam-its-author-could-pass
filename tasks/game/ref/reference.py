"""Exact reference for the game-math task: full enumeration (numpy) + branching-process moments,
then a Monte Carlo cross-check of the whole game including retriggers."""
import json, pathlib, sys, itertools
import numpy as np

G = json.loads((pathlib.Path(__file__).parents[1] / "public" / "game.json").read_text())
SY = {s: i for i, s in enumerate(G["symbols"])}
W, S = SY["W"], SY["S"]
PAYT = np.zeros((len(SY), 6))
for s, d in G["line_pays"].items():
    for k, v in d.items():
        PAYT[SY[s], int(k)] = v
SCAT = {int(k): v for k, v in G["scatter_pays_x_total_bet"].items()}
TB, FS, FM, WM = G["total_bet"], G["free_spins_awarded"], G["free_spin_multiplier"], G["wild_multiplier"]


def windows(reels):
    out = []
    for r in reels:
        a = np.array([SY[x] for x in r]); L = len(a)
        out.append(np.stack([a[(np.arange(L) + k) % L] for k in range(3)], 1))  # (L,3) rows top..bottom
    return out


def evaluate_grid(grid, mult):
    """grid: (N,5,3) symbol ids -> (win, scatter_count). Vectorised."""
    N = grid.shape[0]
    win = np.zeros(N)
    for line in G["lines"]:
        sym = np.stack([grid[:, i, line[i]] for i in range(5)], 1)  # (N,5)
        first = sym[:, 0]
        ok = (first != S) & (first != W)
        k = np.ones(N, int); alive = ok.copy(); haswild = np.zeros(N, bool)
        for i in range(1, 5):
            m = alive & ((sym[:, i] == first) | (sym[:, i] == W))
            haswild |= m & (sym[:, i] == W)
            k += m; alive = m
        pay = np.where(ok & (k >= 3), PAYT[first, np.minimum(k, 5)], 0.0)
        pay = pay * np.where(haswild, WM, 1)
        win += pay * G["line_bet"]
    sc = (grid == S).sum((1, 2))
    win += np.vectorize(lambda c: SCAT.get(int(c), 0))(sc) * TB if False else np.select([sc == 3, sc == 4, sc >= 5], [SCAT[3], SCAT[4], SCAT[5]], 0) * TB
    return win * mult, sc


def enumerate_mode(reels, mult):
    wins = windows(reels); Ls = [len(w) for w in wins]
    idx = np.indices(Ls).reshape(5, -1)  # all stop combos
    tot = {"n": 0, "x": 0.0, "x2": 0.0, "r": 0.0, "xr": 0.0, "hit": 0.0, "line": 0.0, "scat": 0.0}
    CH = 400000
    for a in range(0, idx.shape[1], CH):
        st = idx[:, a:a + CH]
        grid = np.stack([wins[i][st[i]] for i in range(5)], 1)  # (n,5,3)
        x, sc = evaluate_grid(grid, mult)
        sp = np.select([sc == 3, sc == 4, sc >= 5], [SCAT[3], SCAT[4], SCAT[5]], 0) * TB * mult
        r = (sc >= 3).astype(float)
        tot["n"] += len(x); tot["x"] += x.sum(); tot["x2"] += (x * x).sum(); tot["r"] += r.sum()
        tot["xr"] += (x * r).sum(); tot["hit"] += (x > 0).sum(); tot["scat"] += sp.sum(); tot["line"] += (x - sp).sum()
    n = tot["n"]
    return {k: (v / n if k != "n" else v) for k, v in tot.items()}


def main():
    b = enumerate_mode(G["base_reels"], 1)
    f = enumerate_mode(G["free_reels"], FM)
    q = f["r"]; assert FS * q < 1
    m = f["x"] / (1 - FS * q)                       # E[W1]: one free spin + all its descendants
    s2 = (f["x2"] + 2 * FS * m * f["xr"] + FS * (FS - 1) * q * m * m) / (1 - FS * q)  # E[W1^2]
    EF = FS * m
    EF2 = FS * s2 + FS * (FS - 1) * m * m
    ET = b["x"] + b["r"] * EF
    ET2 = b["x2"] + 2 * b["xr"] * EF + b["r"] * EF2
    ans = {
        "base_line_rtp": b["line"] / TB,
        "base_scatter_rtp": b["scat"] / TB,
        "trigger_probability": b["r"],
        "retrigger_probability": q,
        "free_spin_mean_win": f["x"] / TB,
        "expected_free_spins_per_trigger": FS / (1 - FS * q),
        "expected_feature_win": EF / TB,
        "feature_rtp": b["r"] * EF / TB,
        "total_rtp": ET / TB,
        "hit_frequency": b["hit"],
        "sd_total": float(np.sqrt(ET2 - ET * ET)) / TB,
    }
    print(json.dumps(ans, indent=1))
    (pathlib.Path(__file__).parent / "answers_key.json").write_text(json.dumps(ans, indent=1))
    return ans, b, f


def monte_carlo(n, seed=1):
    rng = np.random.default_rng(seed)
    wb, wf = windows(G["base_reels"]), windows(G["free_reels"])
    def spin(wins, k):
        st = [rng.integers(0, len(w), k) for w in wins]
        return np.stack([wins[i][st[i]] for i in range(5)], 1)
    xb, sc = evaluate_grid(spin(wb, n), 1)
    tot = xb.copy()
    pending = np.where(sc >= 3, FS, 0)  # free spins owed per base spin
    while pending.sum():
        who = np.repeat(np.arange(n), pending)
        x, s = evaluate_grid(spin(wf, len(who)), FM)
        np.add.at(tot, who, x)
        pending = np.bincount(who, weights=(s >= 3) * FS, minlength=n).astype(int)
    return tot.mean() / TB, tot.std() / TB, (xb > 0).mean()


if __name__ == "__main__":
    ans, b, f = main()
    if "--mc" in sys.argv:
        means, sds = [], []
        for s in range(5):
            mu, sd, hf = monte_carlo(2_000_000, s); means.append(mu); sds.append(sd)
        print("MC rtp %.5f ± %.5f (exact %.5f) | MC sd %.4f (exact %.4f) | hit %.5f" % (
            np.mean(means), np.std(means) / np.sqrt(len(means)), ans["total_rtp"], np.mean(sds), ans["sd_total"], hf))
