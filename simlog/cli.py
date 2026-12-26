"""simlog CLI. Cells are comma-separated identifiers (game/seed, task id…)."""
from __future__ import annotations

import argparse
import json
import sys

from .core import SimError, SimLog


def _cells(s: str | None) -> list:
    return [c.strip() for c in (s or "").split(",") if c.strip()]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="simlog", description=__doc__)
    p.add_argument("--log", default=".sim/log.jsonl", help="event log path")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("open", help="open a root-cause entry")
    s.add_argument("title"); s.add_argument("--symptom", default="")
    s.add_argument("--hypothesis", default="")

    s = sub.add_parser("attempt", help="record an attempt under an entry")
    s.add_argument("entry"); s.add_argument("change")
    s.add_argument("--rationale", default=""); s.add_argument("--by", default="")
    s.add_argument("--brief", default=""); s.add_argument("--branch", default="")
    s.add_argument("--calibration", action="store_true")

    s = sub.add_parser("predict", help="record immutable pre-run prediction")
    s.add_argument("entry"); s.add_argument("attempt")
    s.add_argument("--fix", required=True, help="comma-separated cells")
    s.add_argument("--no-change", default=""); s.add_argument("--risk", default="")

    s = sub.add_parser("observe", help="record observed outcomes")
    s.add_argument("entry"); s.add_argument("attempt")
    s.add_argument("--fixed", default=""); s.add_argument("--missed", default="")
    s.add_argument("--regressed", default=""); s.add_argument("--coverage", default="",
                   help="cells that never reached comparison, as cell:reason")

    s = sub.add_parser("verdict", help="keep / revise / revert / rejected")
    s.add_argument("entry"); s.add_argument("attempt"); s.add_argument("verdict")
    s.add_argument("--reason", default=""); s.add_argument("--transfer", default="")

    s = sub.add_parser("review", help="resume-time transfer review of a mechanism")
    s.add_argument("entry"); s.add_argument("mechanism"); s.add_argument("decision")
    s.add_argument("--why", default="")

    s = sub.add_parser("status", help="set entry status")
    s.add_argument("entry"); s.add_argument("status")

    s = sub.add_parser("check", help="CI gate: harness change needs a prediction")
    s.add_argument("--base", default="origin/main")
    s.add_argument("--head", default="HEAD")
    s.add_argument("--repo", default=".")
    s.add_argument("--harness-glob", action="append", dest="harness_globs",
                   help="repeatable; replaces the default harness globs")

    s = sub.add_parser("import", help="import PLAN.md deviation log as SIM entries")
    s.add_argument("plan")
    s.add_argument("--dry-run", action="store_true")

    sub.add_parser("report", help="prediction calibration report (JSON)")
    sub.add_parser("resume", help="markdown resume brief for agent/self")
    sub.add_parser("export", help="render the full log as markdown")
    sub.add_parser("unresolved", help="predictions/observations awaiting closure")

    args = p.parse_args(argv)
    if args.cmd == "check":
        from .ci import DEFAULT_HARNESS_GLOBS, check
        code, message = check(repo=args.repo, base=args.base, head=args.head,
                              log_path=args.log,
                              globs=tuple(args.harness_globs)
                              if args.harness_globs else DEFAULT_HARNESS_GLOBS)
        print(message)
        return code
    log = SimLog(args.log)
    try:
        if args.cmd == "open":
            print(log.open_entry(args.title, args.symptom, args.hypothesis))
        elif args.cmd == "attempt":
            prov = {k: v for k, v in
                    [("proposed_by", args.by), ("brief", args.brief),
                     ("branch", args.branch)] if v}
            print(log.add_attempt(args.entry, args.change, args.rationale,
                                  prov, args.calibration))
        elif args.cmd == "predict":
            log.predict(args.entry, args.attempt, _cells(args.fix),
                        _cells(args.no_change), args.risk)
            print("prediction recorded (immutable)")
        elif args.cmd == "observe":
            log.observe(args.entry, args.attempt, _cells(args.fixed),
                        _cells(args.missed), _cells(args.regressed),
                        _cells(args.coverage))
            print("observation recorded")
        elif args.cmd == "verdict":
            log.verdict(args.entry, args.attempt, args.verdict,
                        args.reason, args.transfer)
            print("verdict recorded")
        elif args.cmd == "review":
            log.review(args.entry, args.mechanism, args.decision, args.why)
            print("review recorded")
        elif args.cmd == "status":
            log.set_status(args.entry, args.status)
            print("status updated")
        elif args.cmd == "import":
            from pathlib import Path

            from .importer import import_plan
            results = import_plan(log, Path(args.plan).read_text(),
                                  source=Path(args.plan).name,
                                  dry_run=args.dry_run)
            for r in results:
                print(f"{r['action']}: {r['date']} {r.get('title') or r['text'][:80]}")
            if not results:
                print("no dated deviation bullets found")
        elif args.cmd == "report":
            print(json.dumps(log.calibration_report(), indent=2))
        elif args.cmd == "resume":
            print(log.resume_brief(), end="")
        elif args.cmd == "export":
            print(log.export_markdown(), end="")
        elif args.cmd == "unresolved":
            print(json.dumps(log.unresolved(), indent=2))
    except SimError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
