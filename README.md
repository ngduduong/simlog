# SIMLog

**Your agent harness has a changelog. It needs a memory of why.**

When the model changes, the benchmark changes, or you come back after a
month, an evolved harness tells the next optimizer *what* was built — not
why each edit was made, what it was expected to fix, or what actually
happened. So the optimizer repeats dead ends, tightens gates it doesn't
understand, and breaks mechanisms that were load-bearing.

SIMLog is Self-Improvement Memory for harness work, based on Yu et al. 2026,
*Self-Improvement Memory Enables Continual Recursive Self-Improvement*
(arXiv:2611.18856) — where carrying SIM across a model/benchmark change beat
harness-only continuation in all ten matched settings (+2.36 points mean in
the replicated coding study, p=0.003). SIMLog turns that research artifact
into a tool you run in your repo.

## What it does

- **Root-cause entries.** Every recurring harness problem gets an entry;
  every fix attempt is filed under the problem it addresses.
- **Immutable pre-run predictions.** Before a run, record which cells
  (tasks / games / seeds) the edit should fix. The store rejects edits and
  hindsight. Afterwards, predictions are scored against observed outcomes —
  a calibration record for your optimizer's hypotheses, human or LLM.
- **Failures included.** Rejected candidates and regressing edits are
  recorded with reasons. Coverage failures (never started, timed out) are
  never counted as evidence against a fix. Calibration runs never count
  toward a verdict.
- **Resume briefs.** One command produces the markdown context pack to hand
  an agent (or yourself) after a model change: open root causes, attempt
  history with prediction scores, unresolved loops, transfer notes, and a
  retain/revise/replace/remove checklist.
- **Git-native.** Append-only JSONL in `.sim/log.jsonl` — diffs cleanly,
  travels with the repo, no server, no account.

## Quickstart

```bash
pip install git+https://github.com/ngduduong/simlog   # or: pip install -e . from a checkout

simlog open "premature completion" \
  --symptom "agent declares done without running commands" \
  --hypothesis "no completion gate checks execution evidence"     # → P1

simlog attempt P1 "add completion interlock" --by claude --brief 4 # → 1.1
simlog predict P1 1.1 --fix task-a,task-b --risk "may deadlock"
# ... run your eval ...
simlog observe P1 1.1 --fixed task-a --missed task-b \
  --coverage task-c:timeout
simlog verdict P1 1.1 keep --transfer "recalibrate threshold per model"

simlog report     # prediction calibration, by proposer
simlog resume     # context pack for the next session / model
simlog export     # full log as markdown
```

Python API mirrors the CLI (`from simlog import SimLog`). Stdlib only.

## For agents: MCP server

Agents read/write SIM in-session over MCP (stdio, no SDK dependency):

```bash
claude mcp add simlog -- simlog-mcp --log .sim/log.jsonl
# any MCP client: command `simlog-mcp`, or `python -m simlog.mcp_server`
```

Tools: `sim_resume` (load open root causes at session start), `sim_open`,
`sim_attempt`, `sim_predict` (immutable, before the run), `sim_observe`,
`sim_verdict` (including `rejected`, so dead ends aren't retried),
`sim_review`, `sim_report`, `sim_unresolved`, `sim_export`. The intended
loop: resume → predict → run → observe → verdict, every session.

## CI gate

Make the prediction a process rule, not a habit — a PR that touches harness
paths must add a prediction event to the log, or CI fails:

```bash
simlog check --base origin/main --head HEAD
# --harness-glob 'harness/**' --harness-glob 'prompts/**'  (custom paths)
```

Drop-in GitHub Action in `examples/github-action.yml`. The only escape hatch
is `SIMLOG_SKIP=<reason>` in the CI environment — the reason is printed in
the log, never silent.

## Why not just a changelog / LangSmith / git log?

Tracing tools record what the *agent* did. Changelogs record what *changed*.
Neither records what the *optimizer predicted* before the change, scored
against what happened, grouped by the problem being fixed. That
predicted-vs-observed record is the part the paper's ablation points to:
root causes alone were mixed (−1.82 to +2.40); the full record won
everywhere. SIMLog is deliberately small enough to sit beside those tools.

## Status

v0.4 — core store, CLI, MCP server, CI prediction gate, PLAN.md
deviation-log importer (`simlog import PLAN.md [--dry-run]`, deduped by
content hash, no fabricated predictions), calibration report, resume
brief, markdown export, tests (16 passing). Roadmap: hosted team tier
only if teams ask.
