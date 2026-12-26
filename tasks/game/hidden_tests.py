"""Hidden grader for the game-math task. usage: python hidden_tests.py <run dir>"""
import sys, json, math, importlib.util, pathlib, threading

KEY = json.loads((pathlib.Path(__file__).parent / "ref" / "hidden_key.json").read_text())


def close(a, b, rel=1e-6):
    return isinstance(a, (int, float)) and not isinstance(a, bool) and math.isclose(a, b, rel_tol=rel, abs_tol=1e-9)


def main(d):
    out = {"categories": {}, "failed": []}
    def rec(cat, tid, ok, why=""):
        c = out["categories"].setdefault(cat, [0, 0]); c[1] += 1
        if ok: c[0] += 1
        else: out["failed"].append(f"{cat}/{tid} {why}"[:200])
    mod, err = None, None
    try:
        spec = importlib.util.spec_from_file_location("slot_under_test", f"{d}/slot.py")
        mod = importlib.util.module_from_spec(spec)
        import os; cwd = os.getcwd(); os.chdir(d)
        try:
            spec.loader.exec_module(mod)
        finally:
            os.chdir(cwd)
    except BaseException as e:
        err = repr(e)[:200]
    for i, c in enumerate(KEY["cases"]):
        cat = ("free_" if c["free"] else "base_") + c["stratum"]
        if mod is None:
            rec("spin", f"{i}_{cat}", False, f"load error {err}"); continue
        res = {}
        def go():
            import os; cwd = os.getcwd(); os.chdir(d)
            try:
                res["v"] = mod.evaluate(list(c["stops"]), c["free"])
            except BaseException as e:
                res["e"] = repr(e)[:150]
            finally:
                os.chdir(cwd)
        th = threading.Thread(target=go, daemon=True); th.start(); th.join(10)
        v = res.get("v")
        ok = isinstance(v, dict) and close(v.get("win"), c["win"], 1e-9) and v.get("scatters") == c["scatters"] \
            and v.get("trigger") is c["trigger"]
        rec("spin", f"{i}_{cat}", ok, res.get("e") or f"got {v} want win={c['win']} sc={c['scatters']}")
    try:
        ans = json.loads(pathlib.Path(d, "answers.json").read_text())
    except BaseException as e:
        ans = {}; out["answers_error"] = repr(e)[:200]
    for k, v in KEY["answers"].items():
        g = ans.get(k)
        rec("stats", k, close(g, v), f"got {g} want {v}")
    out["total"] = [sum(c[0] for c in out["categories"].values()), sum(c[1] for c in out["categories"].values())]
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
