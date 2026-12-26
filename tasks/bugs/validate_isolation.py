import subprocess, json, shutil, pathlib, sys, tempfile
import make_buggy as M
groups = {}
for b in M.BUGS:
    g = b[0].split("_")[0].rstrip("b"); groups.setdefault(g, []).append(b)
bad = 0
for g, bugs in groups.items():
    tmp = pathlib.Path(tempfile.mkdtemp()); dst = tmp / "ledgerly"
    shutil.copytree(M.SRC, dst, ignore=shutil.ignore_patterns("__pycache__"))
    for bid, f, old, new in bugs:
        s = (dst / f).read_text(); (dst / f).write_text(s.replace(old, new))
    d = json.loads(subprocess.run([sys.executable, "hidden_tests.py", str(tmp)], capture_output=True, text=True).stdout)
    fails = [x.split()[0] for x in d["failed"]]
    ok = len(fails) == 1 and fails[0].startswith(f"bug/{g}_")
    bad += not ok
    print(("OK  " if ok else "BAD ") + g, fails)
print("isolation problems:", bad)
