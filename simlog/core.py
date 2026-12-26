"""SIMLog core: append-only Self-Improvement Memory for agent-harness work.

Adapted from Yu et al. 2026 (arXiv:2611.18856), with three deliberate
departures: rejected candidates are recorded, coverage failures are never
evidence against a fix, and calibration runs never count toward a verdict.

Storage is an append-only JSONL event log (default ``.sim/log.jsonl``) so it
diffs cleanly in git and survives model/brief changes. Predictions are
immutable once written: the store rejects a second prediction for an attempt.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

VERDICTS = ("keep", "revise", "revert", "rejected")
REVIEWS = ("retain", "revise", "replace", "remove")
STATUSES = ("open", "resolved", "parked")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SimError(Exception):
    pass


@dataclass
class Attempt:
    entry_id: str
    attempt_id: str
    change: str = ""
    rationale: str = ""
    provenance: dict = field(default_factory=dict)
    predicted_fix: list = field(default_factory=list)
    predicted_no_change: list = field(default_factory=list)
    predicted_risk: str = ""
    has_prediction: bool = False
    fixed: list = field(default_factory=list)
    missed: list = field(default_factory=list)
    regressed: list = field(default_factory=list)
    coverage_only: list = field(default_factory=list)
    has_observation: bool = False
    calibration: bool = False
    verdict: str = ""
    verdict_reason: str = ""
    transfer_note: str = ""

    @property
    def prediction_score(self) -> dict | None:
        """Score the pre-run prediction against observed outcomes.

        Returns None until both a prediction and a (non-calibration)
        observation exist. Coverage-only cells are excluded from scoring:
        a cell that never reached comparison is not evidence.
        """
        if not self.has_prediction or not self.has_observation or self.calibration:
            return None
        predicted = set(self.predicted_fix)
        fixed, missed = set(self.fixed), set(self.missed)
        coverage = {c.split(":")[0].strip() for c in self.coverage_only}
        scored = predicted - coverage
        hits = scored & fixed
        return {
            "predicted": len(scored),
            "hits": len(hits),
            "misses": len(scored & missed),
            "unscored_coverage": len(predicted & coverage),
            "precision": (len(hits) / len(scored)) if scored else None,
            "regressions": len(self.regressed),
            "unexpected_fixes": len(fixed - predicted),
        }


@dataclass
class Entry:
    entry_id: str
    title: str
    symptom: str = ""
    hypothesis: str = ""
    status: str = "open"
    opened: str = ""
    attempts: list = field(default_factory=list)
    reviews: list = field(default_factory=list)


class SimLog:
    def __init__(self, path: str | Path = ".sim/log.jsonl"):
        self.path = Path(path)
        self.entries: dict[str, Entry] = {}
        self._load()

    # ---------- storage ----------
    def _load(self) -> None:
        if not self.path.exists():
            return
        for line in self.path.read_text().splitlines():
            if line.strip():
                self._apply(json.loads(line))

    def _append(self, event: dict) -> dict:
        event.setdefault("ts", _now())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._apply(event)
        return event

    def _apply(self, e: dict) -> None:
        kind = e["kind"]
        if kind == "entry_opened":
            self.entries[e["entry_id"]] = Entry(
                entry_id=e["entry_id"], title=e["title"],
                symptom=e.get("symptom", ""), hypothesis=e.get("hypothesis", ""),
                opened=e.get("ts", ""))
        elif kind == "entry_status":
            self._entry(e["entry_id"]).status = e["status"]
        elif kind == "attempt":
            entry = self._entry(e["entry_id"])
            entry.attempts.append(Attempt(
                entry_id=e["entry_id"], attempt_id=e["attempt_id"],
                change=e.get("change", ""), rationale=e.get("rationale", ""),
                provenance=e.get("provenance", {}),
                calibration=bool(e.get("calibration", False))))
        elif kind == "prediction":
            a = self._attempt(e["entry_id"], e["attempt_id"])
            a.predicted_fix = e.get("fix", [])
            a.predicted_no_change = e.get("no_change", [])
            a.predicted_risk = e.get("risk", "")
            a.has_prediction = True
        elif kind == "observation":
            a = self._attempt(e["entry_id"], e["attempt_id"])
            a.fixed, a.missed = e.get("fixed", []), e.get("missed", [])
            a.regressed = e.get("regressed", [])
            a.coverage_only = e.get("coverage_only", [])
            a.has_observation = True
        elif kind == "verdict":
            a = self._attempt(e["entry_id"], e["attempt_id"])
            a.verdict, a.verdict_reason = e["verdict"], e.get("reason", "")
            a.transfer_note = e.get("transfer_note", "")
        elif kind == "review":
            self._entry(e["entry_id"]).reviews.append(e)
        else:
            raise SimError(f"unknown event kind: {kind}")

    def _entry(self, entry_id: str) -> Entry:
        if entry_id not in self.entries:
            raise SimError(f"no such entry: {entry_id}")
        return self.entries[entry_id]

    def _attempt(self, entry_id: str, attempt_id: str) -> Attempt:
        for a in self._entry(entry_id).attempts:
            if a.attempt_id == attempt_id:
                return a
        raise SimError(f"no such attempt: {entry_id}/{attempt_id}")

    # ---------- write API ----------
    def open_entry(self, title: str, symptom: str = "", hypothesis: str = "") -> str:
        entry_id = f"P{len(self.entries) + 1}"
        self._append({"kind": "entry_opened", "entry_id": entry_id,
                      "title": title, "symptom": symptom, "hypothesis": hypothesis})
        return entry_id

    def set_status(self, entry_id: str, status: str) -> None:
        if status not in STATUSES:
            raise SimError(f"status must be one of {STATUSES}")
        self._entry(entry_id)
        self._append({"kind": "entry_status", "entry_id": entry_id, "status": status})

    def add_attempt(self, entry_id: str, change: str, rationale: str = "",
                    provenance: dict | None = None, calibration: bool = False) -> str:
        entry = self._entry(entry_id)
        attempt_id = f"{entry_id[1:]}.{len(entry.attempts) + 1}"
        self._append({"kind": "attempt", "entry_id": entry_id,
                      "attempt_id": attempt_id, "change": change,
                      "rationale": rationale, "provenance": provenance or {},
                      "calibration": calibration})
        return attempt_id

    def predict(self, entry_id: str, attempt_id: str, fix: list,
                no_change: list | None = None, risk: str = "") -> None:
        a = self._attempt(entry_id, attempt_id)
        if a.has_prediction:
            raise SimError("prediction already recorded; predictions are immutable")
        if a.has_observation:
            raise SimError("cannot predict after observing; that is hindsight")
        self._append({"kind": "prediction", "entry_id": entry_id,
                      "attempt_id": attempt_id, "fix": fix,
                      "no_change": no_change or [], "risk": risk})

    def observe(self, entry_id: str, attempt_id: str, fixed: list | None = None,
                missed: list | None = None, regressed: list | None = None,
                coverage_only: list | None = None) -> None:
        self._attempt(entry_id, attempt_id)
        self._append({"kind": "observation", "entry_id": entry_id,
                      "attempt_id": attempt_id, "fixed": fixed or [],
                      "missed": missed or [], "regressed": regressed or [],
                      "coverage_only": coverage_only or []})

    def verdict(self, entry_id: str, attempt_id: str, verdict: str,
                reason: str = "", transfer_note: str = "") -> None:
        if verdict not in VERDICTS:
            raise SimError(f"verdict must be one of {VERDICTS}")
        a = self._attempt(entry_id, attempt_id)
        if a.calibration and verdict == "keep":
            raise SimError("calibration runs never count toward a keep verdict")
        self._append({"kind": "verdict", "entry_id": entry_id,
                      "attempt_id": attempt_id, "verdict": verdict,
                      "reason": reason, "transfer_note": transfer_note})

    def review(self, entry_id: str, mechanism: str, decision: str,
               justification: str = "") -> None:
        """Resume-time transfer review: retain/revise/replace/remove."""
        if decision not in REVIEWS:
            raise SimError(f"decision must be one of {REVIEWS}")
        self._entry(entry_id)
        self._append({"kind": "review", "entry_id": entry_id,
                      "mechanism": mechanism, "decision": decision,
                      "justification": justification})

    # ---------- read API ----------
    def calibration_report(self) -> dict:
        """Prediction quality across all scored attempts, by proposer."""
        rows, by_proposer = [], {}
        for entry in self.entries.values():
            for a in entry.attempts:
                s = a.prediction_score
                if s is None:
                    continue
                proposer = a.provenance.get("proposed_by", "unknown")
                rows.append({"entry": entry.entry_id, "attempt": a.attempt_id,
                             "proposer": proposer, **s})
                agg = by_proposer.setdefault(
                    proposer, {"predicted": 0, "hits": 0, "regressions": 0})
                agg["predicted"] += s["predicted"]
                agg["hits"] += s["hits"]
                agg["regressions"] += s["regressions"]
        for agg in by_proposer.values():
            agg["precision"] = (agg["hits"] / agg["predicted"]) if agg["predicted"] else None
        total_pred = sum(r["predicted"] for r in rows)
        total_hits = sum(r["hits"] for r in rows)
        return {"attempts": rows, "by_proposer": by_proposer,
                "overall_precision": (total_hits / total_pred) if total_pred else None}

    def unresolved(self) -> list[dict]:
        """Predictions with no observation, and attempts with no verdict."""
        out = []
        for entry in self.entries.values():
            for a in entry.attempts:
                if a.has_prediction and not a.has_observation:
                    out.append({"entry": entry.entry_id, "attempt": a.attempt_id,
                                "issue": "prediction awaiting observation",
                                "predicted_fix": a.predicted_fix})
                elif a.has_observation and not a.verdict:
                    out.append({"entry": entry.entry_id, "attempt": a.attempt_id,
                                "issue": "observation awaiting verdict"})
        return out

    def resume_brief(self) -> str:
        """Markdown context pack to hand an agent (or yourself) on resume
        after a model change, new brief, or long pause."""
        lines = ["# SIM resume brief", ""]
        open_entries = [e for e in self.entries.values() if e.status == "open"]
        lines.append(f"## Open root causes ({len(open_entries)})")
        for e in open_entries:
            lines.append(f"\n### {e.entry_id} — {e.title}")
            if e.symptom:
                lines.append(f"- symptom: {e.symptom}")
            if e.hypothesis:
                lines.append(f"- hypothesis: {e.hypothesis}")
            for a in e.attempts:
                s = a.prediction_score
                score = (f" · prediction {s['hits']}/{s['predicted']} hit"
                         if s else "")
                lines.append(f"- attempt {a.attempt_id}: {a.change} "
                             f"→ verdict: {a.verdict or 'pending'}{score}")
                if a.transfer_note:
                    lines.append(f"  - transfer: {a.transfer_note}")
            for r in e.reviews:
                lines.append(f"- review: {r['mechanism']} → {r['decision']}"
                             f" ({r.get('justification','')})")
        un = self.unresolved()
        lines.append(f"\n## Unresolved ({len(un)})")
        for u in un:
            lines.append(f"- {u['entry']}/{u['attempt']}: {u['issue']}")
        rep = self.calibration_report()
        lines.append("\n## Prediction calibration")
        if rep["overall_precision"] is None:
            lines.append("- no scored predictions yet")
        else:
            lines.append(f"- overall precision: {rep['overall_precision']:.2f} "
                         f"over {len(rep['attempts'])} scored attempts")
            for proposer, agg in sorted(rep["by_proposer"].items()):
                p = agg["precision"]
                lines.append(f"- {proposer}: {agg['hits']}/{agg['predicted']} "
                             f"({p:.2f})" if p is not None else f"- {proposer}: n/a")
        lines.append("\n## Resume checklist")
        lines += ["- [ ] Probe one cell per open entry before assuming the "
                  "symptom still occurs in the new setting",
                  "- [ ] Mark each inherited mechanism retain/revise/replace/"
                  "remove, citing its entry; no entry → re-derive or drop",
                  "- [ ] Recalibrate constants (tolerances, budgets, thresholds)",
                  "- [ ] Write predictions before the first run"]
        return "\n".join(lines) + "\n"

    def export_markdown(self) -> str:
        lines = ["# SIM Log", ""]
        for e in self.entries.values():
            lines.append(f"### {e.entry_id} — {e.title}")
            lines.append(f"- opened: {e.opened} · status: {e.status}")
            if e.symptom:
                lines.append(f"- symptom: {e.symptom}")
            if e.hypothesis:
                lines.append(f"- hypothesis: {e.hypothesis}")
            for a in e.attempts:
                lines.append(f"\n#### Attempt {a.attempt_id}"
                             f"{' (calibration)' if a.calibration else ''}")
                if a.provenance:
                    lines.append("- provenance: " + " · ".join(
                        f"{k} {v}" for k, v in a.provenance.items()))
                lines.append(f"- change: {a.change}")
                if a.rationale:
                    lines.append(f"- rationale: {a.rationale}")
                if a.has_prediction:
                    lines.append(f"- predicted (pre-run): fixes {a.predicted_fix}; "
                                 f"no change {a.predicted_no_change}; "
                                 f"risk: {a.predicted_risk}")
                if a.has_observation:
                    lines.append(f"- observed: fixed {a.fixed}; missed {a.missed}; "
                                 f"regressed {a.regressed}; "
                                 f"coverage-only {a.coverage_only}")
                if a.verdict:
                    lines.append(f"- verdict: {a.verdict}"
                                 f"{' — ' + a.verdict_reason if a.verdict_reason else ''}")
                if a.transfer_note:
                    lines.append(f"- transfer note: {a.transfer_note}")
            lines.append("")
        return "\n".join(lines)
