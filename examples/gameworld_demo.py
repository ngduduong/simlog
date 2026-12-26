"""Seed a SIM log with real GameWorld Brief 3 history and print the resume brief.

Run: python examples/gameworld_demo.py [path-to-log]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from simlog import SimLog  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else "examples/.sim/log.jsonl"
log = SimLog(path)
if log.entries:
    print(log.resume_brief())
    raise SystemExit

e = log.open_entry(
    "death-frame drift breaks replay at fine step sizes",
    symptom="Snake deaths [342,341,342] @16ms, identical origins",
    hypothesis="game tick phase at restart differs per life")
a = log.add_attempt(
    e, "harness/phase.py: align restart phase before input",
    rationale="if drift is phase, aligning removes it without tolerance",
    provenance={"proposed_by": "Muse", "brief": "3",
                "branch": "brief3-measurement-zeros"})
log.predict(e, a, fix=["snake-s1-16ms", "pos_phase-control"],
            no_change=["50ms-results"],
            risk="Breakout may be quantization, not phase")
log.observe(e, a, fixed=["snake-s1-16ms", "pos_phase-control"],
            missed=[], regressed=[],
            coverage_only=["vex3:never_compared", "whg2:never_compared"])
log.verdict(e, a, "keep",
            reason="Snake r=1; pos_phase 5/5 vs 0/5; Breakout split to P2",
            transfer_note="assumes dominant periodic tick; re-verify per game")

e2 = log.open_entry(
    "Breakout ±1 death frame despite matched phase",
    symptom="deaths [182,183,183], frame-0 phases matched at 0.667ms",
    hypothesis="dt-trajectory quantization in setInterval loop")
a2 = log.add_attempt(e2, "±1-frame tolerance in scoring",
                     provenance={"proposed_by": "Muse", "brief": "3"})
log.verdict(e2, a2, "rejected",
            reason="tolerance would mask real drift; protocol forbids it")

print(log.resume_brief())
print(log.export_markdown())
