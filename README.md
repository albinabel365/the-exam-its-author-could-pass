# The Exam Its Author Could Pass

This repository holds the code and data for a small, pre-registered experiment. It asked:

- Can a harness lift Claude Sonnet 5.6 to Claude Opus 5.5 on agentic coding tasks?
- When no gap appeared, can an AI examiner write tasks hard enough to separate two strong models at all?

Companion article on Medium: *The Exam Its Author Could Pass* (link to be added).

## Result in one table

| Task | Opus 5.5 (2 runs) | Sonnet 5.6 (2 runs) | Cost per run, Opus vs Sonnet |
|---|---|---|---|
| Spreadsheet formula engine (135 hidden tests) | 135/135, 135/135 | 135/135, 135/135 | $1.08 vs $0.51 |
| Exact slot-game mathematics (67 checks at 1e-6) | 67/67, 67/67 | 67/67, 67/67 | $0.41 vs $0.20 |
| Bug hunt, 18 planted bugs (35 tests) | 35/35, 35/35 | 35/35, 35/35 | $0.48 vs $0.26 |

The code-review and extension measurements behind the main conclusions:

- **Blind code review.** Two AI judges, one Opus and one Sonnet, scored the four spreadsheet engines. Both ranked the two Sonnet solutions first and second.
- **Extension test.** In a 2×2 design, each model extended its own spreadsheet engine and the other model's. The new spec added a `%` operator, named ranges, and `IFERROR`, `SUMIF` and `COUNTIF`. All 8 extensions were correct, and the change footprint was similar: about 9 to 10 existing functions modified each time.
- **Main finding.** The finding is about the method, not the models. Tasks that an AI examiner designs, solves and verifies in one sitting sit inside its own competence, and so they do not separate models near its level.

This is a pilot: 2 runs per cell, medium effort only, and synthetic tasks. See the limitations in the article.

## Layout

```
PROTOCOL.md          pre-registered design and decision rules
run_arm.py           run one model on one task (claude -p) and grade it with the hidden tests
run_ext.py           extension experiment: a model extends an existing solution; grade it and measure the diff
judge.py             blind code review: shuffle and relabel the solutions, then ask a judge model for rubric scores
quality.py           static code metrics (Python ast; no LLM involved)
gen_figures.py       every figure, regenerated from results/
tasks/
  t1/                spreadsheet engine: SPEC.md, EXT_SPEC.md, hidden_tests.py, ext_tests.py, ref/, ref_ext/
  game/              slot maths: SPEC.md, public/game.json, make_game.py, make_hidden.py, hidden_tests.py,
                     ref/reference.py (exact enumeration, branching-process moments, Monte Carlo check)
  bugs/              bug hunt: SPEC.md, ref/ (correct code), public/ (buggy code), make_buggy.py (the 18 bugs),
                     hidden_tests.py, validate_isolation.py (each bug fails only its own test)
solutions/           what each agent left behind (code, its own tests, and _meta.json with score, cost and final summary)
results/             per-run grades, cost, tokens and final summaries; judge scores; static metrics
diagrams/            the figures used in the article
```

## Reproduce

Requirements: Python 3.12, `numpy` and `matplotlib`, and the Claude Code CLI (`claude`) logged in. Runs are
written to `./hg_runs`, or to the folder named by the `HG_RUNS` environment variable.

```bash
python run_arm.py --task t1   --arm opus_base   --model claude-opus-5-5   --rep 1
python run_arm.py --task t1   --arm sonnet_base --model claude-sonnet-5-6 --rep 1
python run_arm.py --task game --arm sonnet_base --model claude-sonnet-5-6 --rep 1
python run_arm.py --task bugs --arm sonnet_base --model claude-sonnet-5-6 --rep 1
python run_ext.py --author sonnet_base_r1 --extender claude-opus-5-5 --tag opus
python judge.py   --judge claude-opus-5-5 --tag opus_judge --seed 11
python quality.py
python gen_figures.py
```

Check the answer keys yourself:

```bash
python tasks/t1/hidden_tests.py tasks/t1/ref                 # 135/135
python tasks/t1/ext_tests.py tasks/t1/ref_ext                # 40/40
python tasks/game/ref/reference.py --mc                      # exact answers plus a Monte Carlo cross-check
python tasks/bugs/hidden_tests.py tasks/bugs/ref             # 35/35
python tasks/bugs/hidden_tests.py tasks/bugs/public          # 0/18 bug tests (the shipped bugs)
cd tasks/bugs && python validate_isolation.py                # each bug fails exactly its own test
```

Model IDs and prices are those available in December 2026. Costs are the CLI's reported `total_cost_usd`.

## Licence

MIT
