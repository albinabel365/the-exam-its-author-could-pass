"""Extension experiment: a model extends an existing T1 solution per EXT_SPEC.md; then grade + diff.
usage: python run_ext.py --author opus_base_r1 --extender claude-sonnet-5-6 --tag sonnet"""
import os
import argparse, ast, difflib, json, pathlib, shutil, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
RUNS = pathlib.Path(os.environ.get("HG_RUNS", pathlib.Path(__file__).resolve().parent / "hg_runs"))
T1 = HERE / "tasks" / "t1"
PROMPT = ("engine.py in this directory implements SPEC.md. Extend it to support everything in EXT_SPEC.md, "
          "keeping all existing behaviour. Work only inside this directory and use only the Python standard "
          "library. When you are done, reply with a short summary of what you changed, how you checked it, "
          "and anything you are unsure about.")
TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(python *)", "Bash(python3 *)", "Bash(py *)",
         "Bash(ls *)", "Bash(cat *)", "PowerShell(python *)", "TodoWrite", "Task", "Agent"]


def fn_sources(src):
    """map qualified function name -> source text"""
    tree = ast.parse(src); lines = src.splitlines(); out = {}
    def walk(node, prefix=""):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + ch.name
                if not isinstance(ch, ast.ClassDef):
                    out[name] = "\n".join(lines[ch.lineno - 1:ch.end_lineno])
                walk(ch, name + ".")
    walk(tree)
    return out


def diff_metrics(old, new):
    a, b = old.splitlines(), new.splitlines()
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    added = removed = hunks = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        hunks += 1; removed += i2 - i1; added += j2 - j1
    fo, fn = fn_sources(old), fn_sources(new)
    modified = sorted(k for k in fo if k in fn and fo[k] != fn[k])
    deleted = sorted(k for k in fo if k not in fn)
    created = sorted(k for k in fn if k not in fo)
    return {"old_loc": len(a), "new_loc": len(b), "lines_added": added, "lines_removed": removed, "hunks": hunks,
            "pct_old_lines_touched": round(100 * removed / max(1, len(a)), 1),
            "fns_modified": len(modified), "fns_deleted": len(deleted), "fns_added": len(created),
            "fns_existing": len(fo), "pct_existing_fns_modified": round(100 * len(modified) / max(1, len(fo)), 1),
            "modified_names": modified, "deleted_names": deleted}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--author", required=True)
    ap.add_argument("--extender", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--timeout", type=int, default=15 * 60)
    a = ap.parse_args()
    src = RUNS / "t1" / a.author
    rd = RUNS / "t1_ext" / f"{a.author}__by_{a.tag}"
    if rd.exists():
        shutil.rmtree(rd)
    rd.mkdir(parents=True)
    for f in ("engine.py", "test_engine.py"):
        if (src / f).exists():
            shutil.copy(src / f, rd / f)
    shutil.copy(T1 / "SPEC.md", rd / "SPEC.md"); shutil.copy(T1 / "EXT_SPEC.md", rd / "EXT_SPEC.md")
    old = (src / "engine.py").read_text(encoding="utf-8")
    cmd = ["claude", "-p", PROMPT, "--model", a.extender, "--effort", "medium", "--output-format", "json",
           "--strict-mcp-config", "--no-session-persistence", "--permission-mode", "acceptEdits",
           "--max-budget-usd", "8", "--allowedTools", *TOOLS]
    t0 = time.time(); timed_out = False
    try:
        out = subprocess.run(cmd, cwd=rd, capture_output=True, text=True, encoding="utf-8", timeout=a.timeout).stdout
    except subprocess.TimeoutExpired as e:
        out, timed_out = (e.stdout or ""), True
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
    wall = time.time() - t0
    meta = {"author": a.author, "extender": a.extender, "tag": a.tag, "wall_s": round(wall, 1), "timed_out": timed_out}
    try:
        res = [e for e in json.loads(out) if e.get("type") == "result"][-1]
        meta.update({k: res.get(k) for k in ("total_cost_usd", "num_turns", "is_error")})
        meta["final_text"] = res.get("result")
    except Exception as e:
        meta["parse_error"] = repr(e)[:200]
    for name, script in (("orig", "hidden_tests.py"), ("ext", "ext_tests.py")):
        g = subprocess.run([sys.executable, str(T1 / script), str(rd)], capture_output=True, text=True, timeout=300)
        try:
            meta[f"grade_{name}"] = json.loads(g.stdout.strip().splitlines()[-1])
        except Exception:
            meta[f"grade_{name}"] = {"error": (g.stdout + g.stderr)[-400:]}
    new = (rd / "engine.py").read_text(encoding="utf-8")
    meta["diff"] = diff_metrics(old, new)
    meta["new_files"] = [p.name for p in rd.glob("*.py") if p.name not in ("engine.py", "test_engine.py")]
    (rd / "_meta.json").write_text(json.dumps(meta, indent=1))
    od = HERE / "results" / "t1_ext"; od.mkdir(parents=True, exist_ok=True)
    (od / f"{a.author}__by_{a.tag}.json").write_text(json.dumps(meta, indent=1))
    d = meta["diff"]
    print(f"{a.author} by {a.tag}: orig={meta['grade_orig'].get('total')} ext={meta['grade_ext'].get('total')} "
          f"+{d['lines_added']}/-{d['lines_removed']} hunks={d['hunks']} fns_mod={d['fns_modified']}/{d['fns_existing']} "
          f"cost=${meta.get('total_cost_usd')} wall={wall/60:.1f}min", flush=True)


if __name__ == "__main__":
    main()
