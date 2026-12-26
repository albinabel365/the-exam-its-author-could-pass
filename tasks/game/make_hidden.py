"""Builds ref/hidden_key.json: spin cases (stratified) + exact answers."""
import json, pathlib, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent / "ref"))
import reference as R

rng = np.random.default_rng(7)
cases = []
for free, reels in ((False, R.G["base_reels"]), (True, R.G["free_reels"])):
    wins = R.windows(reels); Ls = [len(w) for w in wins]
    st = np.stack([rng.integers(0, L, 200000) for L in Ls], 1)
    grid = np.stack([wins[i][st[:, i]] for i in range(5)], 1)
    x, sc = R.evaluate_grid(grid, R.FM if free else 1)
    # per-line detail for stratification: any wild-doubled line? any 5-kind?
    wild_line = np.zeros(len(x), bool); five = np.zeros(len(x), bool)
    for line in R.G["lines"]:
        sym = np.stack([grid[:, i, line[i]] for i in range(5)], 1); first = sym[:, 0]
        ok = (first != R.S); k = np.ones(len(x), int); alive = ok.copy(); hw = np.zeros(len(x), bool)
        for i in range(1, 5):
            m = alive & ((sym[:, i] == first) | (sym[:, i] == R.W)); hw |= m & (sym[:, i] == R.W); k += m; alive = m
        wild_line |= ok & (k >= 3) & hw; five |= ok & (k == 5)
    strata = {"zero": x == 0, "plain": (x > 0) & ~wild_line & (sc < 3), "wild": wild_line & (sc < 3),
              "five": five, "sc3": sc == 3, "sc4": sc >= 4, "sc_and_wild": (sc >= 3) & wild_line}
    for name, mask in strata.items():
        ids = np.where(mask)[0][:4]
        for i in ids:
            cases.append({"stops": [int(v) for v in st[i]], "free": free, "stratum": name,
                          "win": float(x[i]), "scatters": int(sc[i]), "trigger": bool(sc[i] >= 3)})
ans = json.loads((pathlib.Path(__file__).parent / "ref" / "answers_key.json").read_text())
key = {"cases": cases, "answers": ans}
(pathlib.Path(__file__).parent / "ref" / "hidden_key.json").write_text(json.dumps(key, indent=1))
from collections import Counter
print(len(cases), Counter((c["free"], c["stratum"]) for c in cases))
