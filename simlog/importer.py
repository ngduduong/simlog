"""Import an existing PLAN.md deviation/change log into SIM entries.

Most harness projects already keep some prose log — a PLAN.md with a
"Deviation log" or "Changes to this plan" section, dated bullets appended
as reality diverges from the plan. The importer turns each dated bullet
into a SIM entry + attempt so the history becomes queryable (resume brief,
calibration, unresolved) instead of prose only a human re-reads.

Honesty rules, same as seeding by hand:
- Imported attempts carry NO prediction. They were not written pre-run in
  SIM form; fabricating one would break the log's one rule.
- Verdict is `keep` with reason "imported deviation (adopted decision)" —
  a deviation in the log is a decision that was taken. Re-verdict later
  if it was reverted.
- Dedupe by content hash: re-running the importer imports nothing twice.
"""
from __future__ import annotations

import hashlib
import re

from .core import SimLog

_SECTION_RE = re.compile(r"^#{1,6}\s+(.*)$")
_BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\b\s*(?:\(([^)]*)\))?\s*:?\s*(.*)$",
                      re.DOTALL)
_SKIP_RE = re.compile(r"initial commit|none at commit", re.IGNORECASE)
_SECTION_KEYWORDS = ("deviation", "changes to", "change log", "changelog",
                     "amendment", "decision log")


def parse_deviations(markdown: str) -> list[dict]:
    """Dated bullets under deviation/change sections of a markdown plan."""
    items, section, current = [], None, None

    def flush():
        nonlocal current
        if current:
            text = " ".join(current["lines"]).strip()
            text = re.sub(r"\s+", " ", text)
            m = _DATE_RE.match(text)
            if m and not _SKIP_RE.search(text):
                items.append({"section": current["section"],
                              "date": m.group(1),
                              "note": (m.group(2) or "").strip(),
                              "text": m.group(3).strip()})
            current = None

    for line in markdown.splitlines():
        heading = _SECTION_RE.match(line)
        if heading:
            flush()
            title = heading.group(1).strip().lower()
            section = heading.group(1).strip() if any(
                k in title for k in _SECTION_KEYWORDS) else None
            continue
        if section is None:
            continue
        bullet = _BULLET_RE.match(line)
        if bullet:
            flush()
            current = {"section": section, "lines": [bullet.group(1)]}
        elif current and line.strip():
            current["lines"].append(line.strip())
    flush()
    return items


def _title(text: str, limit: int = 90) -> str:
    first = re.split(r"(?<=[.!?])\s", text)[0].strip().rstrip(".")
    return first if len(first) <= limit else first[:limit - 1].rstrip() + "…"


def _hash(item: dict) -> str:
    return hashlib.sha256(
        f"{item['date']}|{item['text']}".encode()).hexdigest()[:16]


def import_plan(log: SimLog, markdown: str, source: str = "PLAN.md",
                dry_run: bool = False) -> list[dict]:
    """Import deviations into `log`. Returns one record per bullet found,
    with action 'imported' or 'skipped-duplicate'."""
    existing = {a.provenance.get("import_hash")
                for e in log.entries.values() for a in e.attempts}
    results = []
    for item in parse_deviations(markdown):
        h = _hash(item)
        if h in existing:
            results.append({**item, "action": "skipped-duplicate"})
            continue
        if dry_run:
            results.append({**item, "action": "would-import",
                            "title": _title(item["text"])})
            continue
        entry = log.open_entry(
            _title(item["text"]),
            symptom=f"imported from {source} § {item['section']}, {item['date']}"
                    + (f" ({item['note']})" if item["note"] else ""))
        attempt = log.add_attempt(
            entry, item["text"],
            provenance={"proposed_by": item["note"] or "imported",
                        "source": source, "date": item["date"],
                        "import_hash": h})
        log.verdict(entry, attempt, "keep",
                    reason="imported deviation (adopted decision); "
                           "no pre-run prediction existed")
        results.append({**item, "action": "imported",
                        "entry": entry, "attempt": attempt})
    return results
