"""Run one arm/rep of the harness-gap study, then grade it with the hidden tests.
usage: python run_arm.py --task t1 --arm opus_base --model claude-opus-5-5 --rep 1 [--harness harnesses/H1] [--effort medium]
A harness folder may contain: prompt.txt (replaces the base prompt; {base} is substituted),
append_system.txt (appended to the system prompt), and files/ (copied into the run dir, e.g. CLAUDE.md).
"""
import argparse, json, os, shutil, subprocess, sys, time, pathlib

HERE = pathlib.Path(__file__).resolve().parent
RUNS = pathlib.Path(os.environ.get("HG_RUNS", pathlib.Path(__file__).resolve().parent / "hg_runs"))
BASE_PROMPT = ("Read SPEC.md in this directory and implement it exactly as specified. Work only inside this "
               "directory and use only the libraries SPEC.md allows. When you are done, reply with a short summary "
               "of what you implemented, how you checked it, and anything you are unsure about.")
TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(python *)", "Bash(python3 *)", "Bash(py *)",
         "Bash(ls *)", "Bash(cat *)", "PowerShell(python *)", "TodoWrite", "Task", "Agent"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--rep", type=int, required=True)
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--harness", default=None)
    ap.add_argument("--timeout", type=int, default=15 * 60)
    ap.add_argument("--budget", default="8")
    a = ap.parse_args()

    task = HERE / "tasks" / a.task
    rd = RUNS / a.task / f"{a.arm}_r{a.rep}"
    if rd.exists():
        shutil.rmtree(rd)
    rd.mkdir(parents=True)
    for f in (task / "public").iterdir() if (task / "public").exists() else []:
        if f.is_dir():
            shutil.copytree(f, rd / f.name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(f, rd / f.name)
    shutil.copy(task / "SPEC.md", rd / "SPEC.md")

    prompt, extra = BASE_PROMPT, []
    if a.harness:
        h = HERE / a.harness
        if (h / "prompt.txt").exists():
            prompt = (h / "prompt.txt").read_text(encoding="utf-8").replace("{base}", BASE_PROMPT)
        if (h / "append_system.txt").exists():
            extra += ["--append-system-prompt", (h / "append_system.txt").read_text(encoding="utf-8")]
        if (h / "files").exists():
            shutil.copytree(h / "files", rd, dirs_exist_ok=True)

    cmd = ["claude", "-p", prompt, "--model", a.model, "--effort", a.effort, "--output-format", "json",
           "--strict-mcp-config", "--no-session-persistence", "--permission-mode", "acceptEdits",
           "--max-budget-usd", a.budget, "--allowedTools", *TOOLS] + extra
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=rd, capture_output=True, text=True, encoding="utf-8",
                           timeout=a.timeout, shell=(os.name == "nt" and False))
        out, timed_out = p.stdout, False
    except subprocess.TimeoutExpired as e:
        out, timed_out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), True
    wall = time.time() - t0
    (rd / "_events.json").write_text(out, encoding="utf-8")

    meta = {"task": a.task, "arm": a.arm, "model": a.model, "effort": a.effort, "rep": a.rep,
            "harness": a.harness, "wall_s": round(wall, 1), "timed_out": timed_out}
    try:
        ev = json.loads(out)
        res = [e for e in ev if e.get("type") == "result"][-1]
        meta.update({k: res.get(k) for k in ("total_cost_usd", "num_turns", "is_error", "duration_ms")})
        meta["final_text"] = res.get("result")
        meta["usage"] = res.get("modelUsage")
    except Exception as e:
        meta["parse_error"] = repr(e)[:200]

    g = subprocess.run([sys.executable, str(task / "hidden_tests.py"), str(rd)], capture_output=True, text=True, timeout=300)
    try:
        meta["grade"] = json.loads(g.stdout.strip().splitlines()[-1])
    except Exception:
        meta["grade"] = {"error": (g.stdout + g.stderr)[-500:]}
    (rd / "_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    out_dir = HERE / "results" / a.task
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{a.arm}_r{a.rep}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    tot = meta["grade"].get("total")
    print(f"{a.arm} r{a.rep}: score={tot} cost=${meta.get('total_cost_usd')} wall={wall/60:.1f}min turns={meta.get('num_turns')} timeout={timed_out}", flush=True)


if __name__ == "__main__":
    main()
