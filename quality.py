"""Objective code-quality metrics (stdlib ast only) for every run's deliverable.
usage: python quality.py  -> results/quality.json + printed table"""
import os
import ast, json, pathlib, re, difflib, hashlib, statistics as st

RUNS = pathlib.Path(os.environ.get("HG_RUNS", pathlib.Path(__file__).resolve().parent / "hg_runs"))
HERE = pathlib.Path(__file__).parent
DELIV = {"t1": ["engine.py"], "game": ["slot.py"], "bugs": None}


def complexity(fn):
    c = 1
    for n in ast.walk(fn):
        if isinstance(n, (ast.If, ast.For, ast.While, ast.IfExp, ast.ExceptHandler, ast.With, ast.Assert, ast.comprehension)):
            c += 1
        elif isinstance(n, ast.BoolOp):
            c += len(n.values) - 1
        elif isinstance(n, ast.match_case):
            c += 1
    return c


def depth(node, d=0):
    best = d
    for ch in ast.iter_child_nodes(node):
        inc = isinstance(ch, (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.match_case))
        best = max(best, depth(ch, d + inc))
    return best


def metrics(src):
    tree = ast.parse(src)
    lines = src.splitlines()
    code = [l for l in lines if l.strip() and not l.strip().startswith("#")]
    fns = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    lens = [n.end_lineno - n.lineno + 1 for n in fns] or [0]
    cx = [complexity(f) for f in fns] or [0]
    ann = [f for f in fns if f.returns or any(a.annotation for a in f.args.args)]
    doc = [f for f in fns if ast.get_docstring(f)]
    # duplication: share of normalised 4-line windows that occur more than once
    norm = [re.sub(r"\s+", " ", l.strip()) for l in code]
    win = [hashlib.md5("\n".join(norm[i:i + 4]).encode()).hexdigest() for i in range(max(0, len(norm) - 3))]
    cnt = {}
    for w in win:
        cnt[w] = cnt.get(w, 0) + 1
    dup = sum(1 for w in win if cnt[w] > 1) / max(1, len(win))
    # dispatch style: string-equality if-chains on a name (if name == "SUM": ...) vs dict registries
    ifchain = len(re.findall(r'(?:if|elif)\s+\w+\s*(?:==|in)\s*[\(\[]?["\'][A-Z]{2,}', src))
    dict_dispatch = len(re.findall(r'["\'][A-Z]{2,}["\']\s*:\s*[\w\.]+', src))
    return {"loc": len(code), "functions": len(fns), "classes": sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree)),
            "fn_len_mean": round(st.mean(lens), 1), "fn_len_max": max(lens), "fn_over_50": sum(l > 50 for l in lens),
            "cx_mean": round(st.mean(cx), 1), "cx_max": max(cx), "cx_over_15": sum(c > 15 for c in cx),
            "max_nesting": depth(tree), "docstring_pct": round(100 * len(doc) / max(1, len(fns))),
            "typehint_pct": round(100 * len(ann) / max(1, len(fns))),
            "comment_pct": round(100 * sum(l.strip().startswith("#") for l in lines) / max(1, len(lines))),
            "dup_pct": round(100 * dup, 1), "ifchain_dispatch": ifchain, "dict_dispatch": dict_dispatch}


def bugs_diff(rd):
    shipped = HERE / "tasks" / "bugs" / "public" / "ledgerly"
    changed = added = removed = files = 0
    for f in sorted(shipped.glob("*.py")):
        a = f.read_text().splitlines(); b = (rd / "ledgerly" / f.name).read_text().splitlines()
        d = [l for l in difflib.unified_diff(a, b, lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
        if d:
            files += 1
        added += sum(l.startswith("+") for l in d); removed += sum(l.startswith("-") for l in d)
    new_files = [p.name for p in (rd / "ledgerly").glob("*.py") if not (shipped / p.name).exists()]
    extra = [p.name for p in rd.glob("*.py")]
    return {"files_touched": files, "lines_added": added, "lines_removed": removed,
            "new_pkg_files": new_files, "extra_files_in_dir": extra}


def main():
    out = {}
    for task, files in DELIV.items():
        for rd in sorted((RUNS / task).glob("*_r*")):
            if not (rd / "_meta.json").exists():
                continue
            key = f"{task}/{rd.name}"
            if task == "bugs":
                out[key] = bugs_diff(rd)
            else:
                src = "\n".join((rd / f).read_text(encoding="utf-8") for f in files if (rd / f).exists())
                out[key] = metrics(src)
                tests = [p for p in rd.glob("test*.py")]
                out[key]["own_test_files"] = len(tests)
                out[key]["own_test_count"] = sum(len(re.findall(r"^\s*def test_", p.read_text(encoding="utf-8"), re.M)) for p in tests)
                out[key]["other_py_files"] = [p.name for p in rd.glob("*.py") if p.name not in files and p not in tests]
    (HERE / "results" / "quality.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    main()
