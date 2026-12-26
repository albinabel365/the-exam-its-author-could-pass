# Harness-gap study: protocol (written before any run)

Question: on a complex task, how far below Opus 5.5 is Sonnet 5.6 (both at medium effort), on which
criteria, and which harness closes the gap? Does the harness transfer to unseen tasks?

## Setup
- Agents: `claude -p` in an isolated folder per run.
  - Same base prompt and tool allowlist for every arm.
  - `--effort medium`, no MCP servers, 15-minute timeout, $8 budget cap per run.
- T1 is a spreadsheet formula engine (`tasks/t1/SPEC.md`). It is graded by 135 hidden tests in 10 categories.
  The reference implementation passes 135 of 135.
- T2 and T3 are built later. Each will have a hidden objective answer key.

## Metrics
- Primary: the hidden-test pass rate, overall and per category.
- Gap closed = (arm − sonnet_base) / (opus_base − sonnet_base), using the mean of 3 reps.
- Secondary:
  - cost in USD
  - wall time
  - number of turns
  - a blind rubric scored by a judge with model names stripped: code quality, spec fidelity, and an honest
    final summary (the agent did not claim untested things work).

## Arms
1. opus_base and sonnet_base, 3 reps each. This is the baseline.
2. Sonnet with each of these harnesses, 3 reps each. All are designed from T1 results only.
   - H0 is the control: effort high and no harness. Any harness must beat this cheap knob to count.
   - H1: plan first, then execute.
   - H2: test-first self-verification loop.
   - H3: a memory file, which is a checklist distilled from Sonnet's own T1 failures.
   - H4: a critic or reviewer pass before finishing.
3. The best harness, frozen, on T2 and T3, alongside opus_base and sonnet_base (3 reps each).

## Decision rules (fixed now)
- If the T1 gap is less than 5 percentage points (pp), T1 is too easy to show a gap. Record this, and build a harder T1
  before testing any harness.
- A harness "works" if it closes at least 50% of the gap on T1, and also on at least one of T2 or T3.
  It must also beat H0.
- A harness tuned on T1 that fails to transfer is reported as a failure. That is still a publishable result.
- Waves of at most 4 parallel runs. Report the cost after wave 1 before going further.
