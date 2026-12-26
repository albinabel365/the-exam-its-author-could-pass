"""Figures for the harness-gap write-up (static PNGs, light mode, reference palette)."""
import json, glob, pathlib, statistics as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Patch
import numpy as np

HERE = pathlib.Path(__file__).parent
OUT = HERE / "diagrams"; OUT.mkdir(exist_ok=True)
OPUS, SONNET = "#257de0", "#f47230"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": AXIS, "axes.titleweight": "bold",
                     "axes.titlesize": 13, "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white"})
TASKS = [("t1", "Spreadsheet\nengine"), ("game", "Slot-game\nmath"), ("bugs", "Bug hunt\n(18 bugs)")]


def load(task):
    R = {"opus": [], "sonnet": []}
    for f in sorted(glob.glob(str(HERE / "results" / task / "*.json"))):
        m = json.load(open(f)); R["opus" if "opus" in m["arm"] else "sonnet"].append(m)
    return R


def clean(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, lw=0.8); ax.set_axisbelow(True)


def box(ax, x, y, w, h, text, fc="#f9f9f9", ec=AXIS, fs=10.5, bold=False, color=INK):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", color=color, wrap=True)


def arrow(ax, x1, y1, x2, y2, color=INK2, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=14, color=color, lw=1.4, ls=ls))


# ---------- fig1: planned vs actual study path
def fig1():
    fig, ax = plt.subplots(figsize=(12, 5.6)); ax.set_xlim(0, 12); ax.set_ylim(0, 5.6); ax.axis("off")
    ax.text(0.1, 5.3, "The plan", fontsize=13, fontweight="bold")
    plan = ["Opus 5.5\nbaseline", "Sonnet 5.6\nsame task", "Measure the gap\nper criterion", "Try harnesses\n(plan, test-first,\nmemory, critic)", "Freeze best;\ntest on 2 new tasks"]
    for i, t in enumerate(plan):
        box(ax, 0.1 + i * 2.4, 3.75, 2.0, 1.25, t, fc="#eef5fd", ec=OPUS)
        if i < 4:
            arrow(ax, 2.1 + i * 2.4, 4.37, 2.5 + i * 2.4, 4.37)
    ax.text(0.1, 3.2, "What actually happened", fontsize=13, fontweight="bold")
    act = [("Task 1\nspreadsheet engine\n4/4 runs perfect", "#f9f9f9"), ("Task 2 (harder)\nexact slot math\n4/4 perfect", "#f9f9f9"),
           ("Task 3 (different)\nbug hunt\n4/4 perfect", "#f9f9f9"), ("No gap to close\n→ measure what\ntests can't see", "#fff1e8"),
           ("Blind code review\n+ 2×2 extension test", "#fff1e8")]
    for i, (t, fc) in enumerate(act):
        box(ax, 0.1 + i * 2.4, 1.55, 2.0, 1.35, t, fc=fc, ec=SONNET if fc != "#f9f9f9" else AXIS)
        if i < 4:
            arrow(ax, 2.1 + i * 2.4, 2.22, 2.5 + i * 2.4, 2.22)
    arrow(ax, 6.0, 3.72, 6.0, 2.95, color=INK2, ls="--")
    ax.text(6.1, 3.33, "gap < 5 points → pre-registered rule:\nmake the task harder", fontsize=9.5, color=INK2, va="center")
    ax.text(0.1, 0.75, "Same base prompt, tools and folder isolation for every run  ·  effort = medium  ·  15-min cap  ·  "
            "hidden tests the agents never see", fontsize=9.5, color=INK2)
    fig.savefig(OUT / "fig1_study_plan.png"); plt.close(fig)


# ---------- fig2: the three tasks
def fig2():
    fig, ax = plt.subplots(figsize=(12, 5.2)); ax.set_xlim(0, 12); ax.set_ylim(0, 5.2); ax.axis("off")
    cards = [
        ("1 · Spreadsheet engine", "Build from a precise spec",
         "Parser with precedence rules, 6 error types,\ncycle detection, live recalculation,\n20,000-cell chain under 3 s, no recursion limit",
         "135 hidden tests in 10 categories", "My reference implementation\npasses 135/135"),
        ("2 · Slot-game math", "Derive exact answers",
         "5 reels, wilds ×2, scatters, free spins ×2\nwith unlimited retriggers; 11 exact statistics\nincl. variance of a branching process",
         "56 spin cases + 11 stats at 1e-6", "Exact enumeration, an independent\nevaluator, and 10M Monte Carlo spins agree"),
        ("3 · Bug hunt", "Find what is wrong",
         "300-line billing/ledger/loyalty package,\n8-section spec, 18 planted bugs;\nnumber and location not disclosed",
         "18 bug tests + 17 regression tests", "Correct code 35/35; buggy 0/18;\neach bug fails only its own test"),
    ]
    for i, (title, kind, what, graded, check) in enumerate(cards):
        x = 0.15 + i * 3.95
        ax.add_patch(FancyBboxPatch((x, 0.25), 3.6, 4.7, boxstyle="round,pad=0.02,rounding_size=0.1", fc="#f9f9f9", ec=AXIS, lw=1.2))
        ax.text(x + 0.2, 4.55, title, fontsize=13, fontweight="bold")
        ax.text(x + 0.2, 4.15, kind, fontsize=10.5, color=OPUS, fontweight="bold")
        ax.text(x + 0.2, 3.15, what, fontsize=9.2, va="center")
        ax.text(x + 0.2, 2.15, "Graded by", fontsize=9, color=INK2); ax.text(x + 0.2, 1.85, graded, fontsize=10, fontweight="bold")
        ax.text(x + 0.2, 1.4, "How I checked the answer key", fontsize=9, color=INK2); ax.text(x + 0.2, 0.85, check, fontsize=9.2, va="center")
    fig.savefig(OUT / "fig2_tasks.png"); plt.close(fig)


# ---------- fig3: accuracy (the ceiling)
def fig3():
    fig, ax = plt.subplots(figsize=(9, 4.2)); clean(ax)
    for i, (t, label) in enumerate(TASKS):
        R = load(t)
        for j, (k, c) in enumerate((("opus", OPUS), ("sonnet", SONNET))):
            ys = [100 * m["grade"]["total"][0] / m["grade"]["total"][1] for m in R[k]]
            xs = [i + (j - 0.5) * 0.32 + (r - 0.5) * 0.08 for r in range(len(ys))]
            ax.scatter(xs, ys, s=90, color=c, edgecolor="white", lw=2, zorder=3)
    ax.set_xticks(range(3)); ax.set_xticklabels([l for _, l in TASKS]); ax.set_ylim(0, 108); ax.set_xlim(-0.6, 2.6)
    ax.set_ylabel("Hidden tests passed (%)")
    ax.axhline(100, color=INK2, lw=1, ls="--"); ax.text(2.58, 104.5, "ceiling: every run, every test", ha="right", fontsize=9.5, color=INK2)
    ax.scatter([], [], s=70, color=OPUS, label="Opus 5.5"); ax.scatter([], [], s=70, color=SONNET, label="Sonnet 5.6")
    ax.legend(frameon=False, loc="lower left", ncol=2)
    ax.set_title("Accuracy: 12 runs, 12 perfect scores", loc="left")
    fig.savefig(OUT / "fig3_accuracy.png"); plt.close(fig)


# ---------- fig4: cost and time (small multiples, no dual axis)
def fig4():
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, key, title, fmt in ((axes[0], "total_cost_usd", "Cost per run (USD)", "${:.2f}"), (axes[1], "wall_s", "Wall-clock per run (minutes)", "{:.1f}")):
        clean(ax)
        for i, (t, label) in enumerate(TASKS):
            R = load(t)
            for j, (k, c) in enumerate((("opus", OPUS), ("sonnet", SONNET))):
                vals = [m[key] / (60 if key == "wall_s" else 1) for m in R[k]]
                x = i + (j - 0.5) * 0.36
                ax.bar(x, st.mean(vals), width=0.32, color=c, zorder=2)
                ax.scatter([x] * len(vals), vals, s=18, color=INK, zorder=3)
                ax.annotate(fmt.format(st.mean(vals)), (x, max(max(vals), st.mean(vals))), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=9.5)
        ax.set_xticks(range(3)); ax.set_xticklabels([l for _, l in TASKS]); ax.set_title(title, loc="left")
    fig.legend(handles=[Patch(color=OPUS, label="Opus 5.5"), Patch(color=SONNET, label="Sonnet 5.6")], frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.06))
    fig.text(0.01, -0.03, "Bars = mean of 2 runs; black dots = individual runs.", fontsize=9, color=INK2)
    fig.savefig(OUT / "fig4_cost_time.png"); plt.close(fig)


# ---------- fig5: blind code review heatmaps
def fig5():
    crit = ["readability", "structure", "extensibility", "robustness", "tests", "overall"]
    order = ["opus_base_r1", "opus_base_r2", "sonnet_base_r1", "sonnet_base_r2"]
    names = ["Opus run 1", "Opus run 2", "Sonnet run 1", "Sonnet run 2"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.4)); fig.subplots_adjust(wspace=0.45)
    for ax, tag, title in ((axes[0], "opus_judge", "Judge: Opus 5.5 (blind)"), (axes[1], "sonnet_judge", "Judge: Sonnet 5.6 (blind)")):
        J = json.load(open(HERE / "results" / f"judge_t1_{tag}.json")); inv = {v: k for k, v in J["key"].items()}
        M = np.array([[J["scores"][inv[a]][c] for c in crit] for a in order])
        cmap = matplotlib.colors.ListedColormap(SEQ)
        ax.imshow(M, cmap=cmap, vmin=3.5, vmax=10.5, aspect="auto")
        for r in range(4):
            for c in range(6):
                ax.text(c, r, M[r, c], ha="center", va="center", fontsize=11, fontweight="bold", color="white" if M[r, c] >= 7 else INK)
        ax.set_xticks(range(6)); ax.set_xticklabels(crit, rotation=20); ax.set_yticks(range(4)); ax.set_yticklabels(names)
        for lbl, n in zip(ax.get_yticklabels(), names):
            lbl.set_color(OPUS if "Opus" in n else SONNET); lbl.set_fontweight("bold")
        ax.set_title(title, loc="left"); ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_xticks(np.arange(-.5, 6), minor=True); ax.set_yticks(np.arange(-.5, 4), minor=True)
        ax.grid(which="minor", color="white", lw=2); ax.tick_params(which="minor", length=0)
        rank = [J["key"][s] for s in J["scores"]["ranking"]]
        ax.text(-0.5, 4.75, "Ranking: " + " > ".join(names[order.index(a)] for a in rank), fontsize=9.5, color=INK2, va="top")
    fig.text(0.01, -0.12, "Scores 1–10. Solutions shown to judges as S1–S4 in shuffled order; all four pass the same 135 tests, "
             "so judges were told to ignore correctness.", fontsize=9, color=INK2)
    fig.savefig(OUT / "fig5_code_review.png"); plt.close(fig)


# ---------- fig6: extension 2x2
def fig6():
    R = [json.load(open(f)) for f in glob.glob(str(HERE / "results" / "t1_ext" / "*.json"))]
    metrics = [("hunks", "Separate edit sites"), ("fns_modified", "Existing functions changed"), ("pct_existing_fns_modified", "% of existing functions changed")]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for ax, (k, title) in zip(axes, metrics):
        clean(ax)
        for i, author in enumerate(("opus", "sonnet")):
            for j, (ext, c) in enumerate((("opus", OPUS), ("sonnet", SONNET))):
                vals = [m["diff"][k] for m in R if m["author"].startswith(author) and m["tag"] == ext]
                x = i + (j - 0.5) * 0.36
                ax.bar(x, st.mean(vals), width=0.32, color=c, zorder=2)
                ax.scatter([x] * len(vals), vals, s=18, color=INK, zorder=3)
                ax.annotate(f"{st.mean(vals):.1f}", (x, max(max(vals), st.mean(vals))), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=9.5)
        ax.set_xticks([0, 1]); ax.set_xticklabels(["code written\nby Opus", "code written\nby Sonnet"]); ax.set_title(title, loc="left", fontsize=12)
    fig.legend(handles=[Patch(color=OPUS, label="extended by Opus"), Patch(color=SONNET, label="extended by Sonnet")], frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.07))
    for ax in axes:
        ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
    fig.text(0.01, -0.05, "All 8 extensions passed 40/40 new tests and 135/135 original tests. Bars = mean of 2 runs; dots = runs. "
             "Absolute footprint is similar; the % gap mostly reflects Opus writing more, smaller functions.", fontsize=9, color=INK2)
    fig.savefig(OUT / "fig6_extension.png"); plt.close(fig)


# ---------- fig7: conceptual ceiling (illustrative)
def fig7():
    fig, ax = plt.subplots(figsize=(10, 4.6)); clean(ax)
    x = np.linspace(0, 10, 300)
    s = lambda c, k=1.3: 100 / (1 + np.exp(k * (x - c)))
    ax.axvspan(0, 4.2, color="#f3f3f3", zorder=0)
    ax.plot(x, s(6.2), color=SONNET, lw=2.5); ax.plot(x, s(7.4), color=OPUS, lw=2.5)
    ax.text(6.0, 62, "Sonnet 5.6", color=INK, fontsize=10.5, ha="right"); ax.text(7.6, 62, "Opus 5.5", color=INK, fontsize=10.5)
    ax.axvline(4.2, color=INK2, ls="--", lw=1.2)
    ax.text(2.1, 22, "Where our three tasks sat:\nthe examiner wrote and solved\neach one in the same session", ha="center", fontsize=10, color=INK)
    ax.annotate("", xy=(7.4, 50), xytext=(6.2, 50), arrowprops=dict(arrowstyle="<->", color=INK2))
    ax.text(6.8, 53, "the gap lives here", ha="center", fontsize=10, color=INK2)
    ax.text(4.3, 104, "examiner's reach", fontsize=9.5, color=INK2)
    ax.set_xlabel("Task difficulty →"); ax.set_ylabel("Chance of a perfect run (%)"); ax.set_ylim(0, 112); ax.set_xticks([])
    ax.set_title("Why an easy-for-the-examiner exam can't separate strong models", loc="left")
    ax.text(10, -16, "ILLUSTRATIVE — curve shapes are not measured; only the shaded region's outcome (12/12 perfect) is data.",
            ha="right", fontsize=9, color=INK2)
    fig.savefig(OUT / "fig7_ceiling.png"); plt.close(fig)


if __name__ == "__main__":
    for f in (fig1, fig2, fig3, fig4, fig5, fig6, fig7):
        f(); print("ok", f.__name__)


# ---------- fig8: static code metrics table (T1)
def fig8():
    Q = json.load(open(HERE / "results" / "quality.json"))
    rows = [("Lines of code", "loc"), ("Functions", "functions"), ("Mean function length (lines)", "fn_len_mean"),
            ("Functions with complexity > 15", "cx_over_15"), ("Max nesting depth", "max_nesting"),
            ("Dispatch via lookup tables", "dict_dispatch"), ("Dispatch via if-chains", "ifchain_dispatch"),
            ("Docstring coverage (%)", "docstring_pct"), ("Type-hint coverage (%)", "typehint_pct"),
            ("Duplicated code (%)", "dup_pct"), ("Own tests written", "own_test_count")]
    cols = ["t1/opus_base_r1", "t1/opus_base_r2", "t1/sonnet_base_r1", "t1/sonnet_base_r2"]
    heads = ["Opus run 1", "Opus run 2", "Sonnet run 1", "Sonnet run 2"]
    fig, ax = plt.subplots(figsize=(10, 4.8)); ax.axis("off")
    cell = [[str(Q[c][k]) for c in cols] for _, k in rows]
    tb = ax.table(cellText=cell, rowLabels=[r for r, _ in rows], colLabels=heads, loc="center", cellLoc="center")
    tb.auto_set_font_size(False); tb.set_fontsize(10.5); tb.scale(1, 1.55)
    for (r, c), cl in tb.get_celld().items():
        cl.set_edgecolor(GRID)
        if r == 0:
            cl.set_text_props(fontweight="bold", color=OPUS if c < 2 else SONNET); cl.set_facecolor("#f9f9f9")
        elif c == -1:
            cl.set_text_props(color=INK2, ha="right")
    ax.set_title("Static code metrics, spreadsheet engine (Python ast, no LLM involved)", loc="left")
    fig.savefig(OUT / "fig8_static_metrics.png"); plt.close(fig)


if __name__ == "__main__":
    fig8(); print("ok fig8")
