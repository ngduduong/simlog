"""CI gate: a harness change without a recorded prediction fails.

The rule that makes SIMLog process, not paperwork: if a PR touches harness
paths, the same PR must add at least one `prediction` event to the SIM log
— written before the eval run, immutable afterwards. No prediction, no merge.

Usage (GitHub Actions / any CI):
    simlog check --base origin/main --head HEAD
    simlog check --base "$BASE_SHA" --head "$HEAD_SHA" \
        --harness-glob 'harness/**' --harness-glob 'prompts/**'

Exit codes: 0 pass (or no harness change), 1 gate failed, 2 usage/git error.
Escape hatch for genuine non-behavioral changes: SIMLOG_SKIP=<reason> in the
environment — the reason is printed in the CI log, never silent.
"""
from __future__ import annotations

import fnmatch
import json
import os
import subprocess

DEFAULT_HARNESS_GLOBS = (
    "harness/**", "**/harness/**", "prompts/**", "**/prompts/**",
    "*harness*", "**/*harness*", "agent/**", "**/agent/**",
)


def is_harness_path(path: str, globs=DEFAULT_HARNESS_GLOBS) -> bool:
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path, g.rstrip("/"))
               for g in globs)


def new_predictions_from_diff(diff_text: str) -> list[dict]:
    """Prediction events added in a unified diff of the JSONL log."""
    out = []
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            try:
                event = json.loads(line[1:])
            except json.JSONDecodeError:
                continue
            if event.get("kind") == "prediction":
                out.append(event)
    return out


def evaluate(changed_files: list[str], log_diff: str,
             globs=DEFAULT_HARNESS_GLOBS) -> dict:
    harness = [f for f in changed_files if is_harness_path(f, globs)]
    predictions = new_predictions_from_diff(log_diff)
    return {"harness_files": harness, "new_predictions": predictions,
            "passed": (not harness) or bool(predictions)}


def _git(repo: str, *args: str) -> str:
    proc = subprocess.run(["git", "-C", repo, *args],
                          capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def check(repo: str = ".", base: str = "origin/main", head: str = "HEAD",
          log_path: str = ".sim/log.jsonl", globs=DEFAULT_HARNESS_GLOBS,
          env: dict | None = None) -> tuple[int, str]:
    env = os.environ if env is None else env
    skip = env.get("SIMLOG_SKIP", "").strip()
    try:
        changed = _git(repo, "diff", "--name-only", f"{base}...{head}").splitlines()
        log_diff = _git(repo, "diff", f"{base}...{head}", "--", log_path)
    except RuntimeError as exc:
        return 2, f"simlog check: {exc}"
    result = evaluate([c for c in changed if c], log_diff, globs)
    if not result["harness_files"]:
        return 0, "simlog check: no harness files changed — pass"
    if result["passed"]:
        preds = result["new_predictions"]
        cells = [c for p in preds for c in p.get("fix", [])]
        return 0, (f"simlog check: {len(result['harness_files'])} harness "
                   f"file(s) changed with {len(preds)} new prediction(s) "
                   f"covering {cells} — pass")
    if skip:
        return 0, (f"simlog check: SKIPPED via SIMLOG_SKIP — reason: {skip} "
                   f"(harness files: {result['harness_files']})")
    return 1, (
        "simlog check: FAIL — harness change without a recorded prediction.\n"
        f"  harness files changed: {', '.join(result['harness_files'])}\n"
        "  Record what this change should fix BEFORE running the eval:\n"
        "    simlog attempt <entry> \"<change>\" --by <you>\n"
        "    simlog predict <entry> <attempt> --fix cell-a,cell-b\n"
        "  then commit the updated .sim/log.jsonl with this PR.\n"
        "  Genuinely non-behavioral? Set SIMLOG_SKIP=<reason> in CI env.")
