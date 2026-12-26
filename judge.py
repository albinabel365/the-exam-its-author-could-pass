"""Blind code-quality judging of T1 solutions. Solutions are shuffled and renamed S1..S4 (key kept outside
the judge folder). Each judge model scores every solution on a fixed rubric and returns JSON.
usage: python judge.py --judge claude-opus-5-5 --tag opus"""
import os
import argparse, json, pathlib, random, re, shutil, subprocess

HERE = pathlib.Path(__file__).resolve().parent
RUNS = pathlib.Path(os.environ.get("HG_RUNS", pathlib.Path(__file__).resolve().parent / "hg_runs"))
AUTHORS = ["opus_base_r1", "opus_base_r2", "sonnet_base_r1", "sonnet_base_r2"]
RUBRIC = """You are reviewing four independent implementations (S1..S4) of SPEC.md. All four pass the same
functional test suite, so do NOT judge correctness. Judge engineering quality only, as a senior reviewer would
before merging. Score each solution 1-10 on each criterion:
- readability: naming, clarity, comments/docstrings where they help, easy to follow
- structure: separation of concerns (tokenizer/parser/evaluator/dependency tracking), cohesion, size of units
- extensibility: how easily new functions, operators, or reference kinds could be added without touching
  unrelated code (registries vs long if-chains, clean AST, central coercion helpers)
- robustness: defensive handling of edge cases beyond the spec, no hidden global state, clear error paths
- tests: quality and coverage of the solution's own tests (test_engine.py if present; 1 if none)
- overall: would you merge it as-is (10) ... needs a rewrite (1)
Read every file fully before scoring. Then reply with ONLY a JSON object, no prose, of the form:
{"S1": {"readability": n, "structure": n, "extensibility": n, "robustness": n, "tests": n, "overall": n,
 "one_line": "..."}, "S2": {...}, "S3": {...}, "S4": {...}, "ranking": ["S?", "S?", "S?", "S?"]}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    order = AUTHORS[:]; random.Random(a.seed).shuffle(order)
    key = {f"S{i+1}": au for i, au in enumerate(order)}
    jd = RUNS / "judge" / f"t1_{a.tag}"
    if jd.exists():
        shutil.rmtree(jd)
    jd.mkdir(parents=True)
    shutil.copy(HERE / "tasks" / "t1" / "SPEC.md", jd / "SPEC.md")
    for s, au in key.items():
        d = jd / s; d.mkdir()
        for f in ("engine.py", "test_engine.py"):
            p = RUNS / "t1" / au / f
            if p.exists():
                shutil.copy(p, d / f)
    cmd = ["claude", "-p", RUBRIC, "--model", a.judge, "--effort", "medium", "--output-format", "json",
           "--strict-mcp-config", "--no-session-persistence", "--permission-mode", "default",
           "--allowedTools", "Read", "Glob", "Grep"]
    out = subprocess.run(cmd, cwd=jd, capture_output=True, text=True, encoding="utf-8", timeout=1200).stdout
    res = [e for e in json.loads(out) if e.get("type") == "result"][-1]
    txt = res.get("result", "")
    m = re.search(r"\{.*\}", txt, re.S)
    scores = json.loads(m.group(0)) if m else {"raw": txt}
    rec = {"judge": a.judge, "key": key, "scores": scores, "cost": res.get("total_cost_usd")}
    (HERE / "results" / f"judge_t1_{a.tag}.json").write_text(json.dumps(rec, indent=1))
    print(a.tag, "cost", rec["cost"])
    for s, au in key.items():
        print(s, au, scores.get(s))
    print("ranking", [key.get(x) for x in scores.get("ranking", [])])


if __name__ == "__main__":
    main()
