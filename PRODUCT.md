# SIMLog — product assessment (honest version)

## The three questions

**Why would people want it?** Anyone running an agent harness across model
releases hits negative transfer: the evolved harness starts *below* seed on
the new model (paper: 68.41 vs 73.89), and nobody remembers why half the
mechanisms exist. Teams currently pay for this in re-derived fixes and
repeated dead ends — the paper's no-SIM run spent rounds repairing deadlocks
its own inherited gate caused. SIMLog is the record that prevents that.

**Why would they use it a second time?** The prediction loop. Every run
either confirms or refutes a recorded prediction, so the log's calibration
report gets more valuable with use, and the resume brief is needed at every
model change — which now happens monthly. It is not a one-shot report.

**What do they achieve?** Faster, safer harness continuation across model
and benchmark changes, with an auditable answer to "why is this mechanism
here and does it still earn its place?" — plus a measured track record of
their optimizer's (human or LLM) hypothesis quality.

## Moat — the weak point, stated plainly

The format is trivially copyable; a weekend clone is possible, and the paper
is public. There is no data moat at v0.1 and no network effect. Defensible
positions, in order of realism:

1. **Workflow lock-in**: if the CI check ("no harness PR without a recorded
   prediction") and the MCP server land, SIMLog becomes part of the repo's
   process, and process is sticky even when format isn't.
2. **Accumulated calibration data**: a team's prediction history is theirs
   and grows more useful; switching loses the scored record.
3. **Being the reference implementation** of a named research concept
   (SIM/CRSI) while the term is fresh — distribution through the paper's
   audience before a bigger player ships it as a feature.

Realistic outcome: open-source dev tool with a paid team tier (hosted sync,
cross-repo calibration analytics, SSO) — not a standalone SaaS at v0.1.
Anyone selling this as a big standalone product today is overselling.

## Who pays, how much (hypothesis, unvalidated)

- Free: CLI + library, git-native, forever. This is the distribution.
- Team tier ~$15–25/dev/month: hosted aggregation across repos, calibration
  dashboards by proposer/model, review workflows. Only after MCP + CI land.
- No enterprise motion until a design partner asks.

## Validation gates before building more

1. **Use it ourselves**: run Briefs 5–13 (or the next harness work) on
   SIMLog; if the resume brief doesn't save real re-derivation time, stop.
2. **Ten external users**: post where harness engineers are (the paper's
   audience); gate = 10 repos with a second entry opened unprompted.
3. **One team asks for aggregation**: that request, not our roadmap,
   triggers the paid tier.

Kill criterion: if gate 1 fails — our own work doesn't benefit — the product
is a template with delusions; keep the template, drop the product.

## Roadmap

- v0.1 (done): store, CLI, immutable predictions, scoring, calibration
  report, resume brief, markdown export, tests.
- v0.2 (done 2026-12-26): MCP server, stdlib JSON-RPC over stdio, 10 tools
  (resume/open/attempt/predict/observe/verdict/review/report/unresolved/
  export); importer for existing PLAN.md/deviation logs still open.
- v0.3 (done 2026-12-26): CI check — harness diff without a new prediction
  event fails (`simlog check`, GitHub Action example, loud SIMLOG_SKIP
  escape hatch). 13 tests pass.
- v0.4 (done 2026-12-26): deviation-log importer (`simlog import`),
  verified dry-run against the real Brief 4 PLAN.md (3 bullets found).
- Paid tier only on gate 3.
