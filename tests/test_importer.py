from simlog import SimLog
from simlog.importer import import_plan, parse_deviations

PLAN = """# Brief plan

## Metric
- 2026-01-01: this bullet is not in a deviation section, ignore it.

## Changes to this plan
None at commit time.
- 2026-12-09 (plan written): initial commit.
- 2026-12-09 (after calibration): budgets are checked between lives;
  overshoot is at most one restart window.

## Deviation log
- 2026-12-10 (Nguyen's decision): the seed-7 pair is skipped. The driver
  died silently three times during run 13.
- 2026-12-10 (Nguyen's decision): execution moves to GitHub Actions.
  No protocol element changes.
"""


def test_parse_only_deviation_sections_and_skips_initial():
    items = parse_deviations(PLAN)
    assert len(items) == 3
    assert items[0]["date"] == "2026-12-09"
    assert items[1]["note"] == "Nguyen's decision"
    assert "seed-7" in items[1]["text"] and "run 13" in items[1]["text"]


def test_import_no_fabricated_predictions_and_dedupes(tmp_path):
    log = SimLog(tmp_path / "log.jsonl")
    results = import_plan(log, PLAN)
    assert [r["action"] for r in results] == ["imported"] * 3
    for entry in log.entries.values():
        attempt = entry.attempts[0]
        assert not attempt.has_prediction  # honesty rule
        assert attempt.verdict == "keep"
        assert attempt.provenance["import_hash"]
    again = import_plan(log, PLAN)
    assert [r["action"] for r in again] == ["skipped-duplicate"] * 3
    assert len(log.entries) == 3


def test_dry_run_writes_nothing(tmp_path):
    log = SimLog(tmp_path / "log.jsonl")
    results = import_plan(log, PLAN, dry_run=True)
    assert [r["action"] for r in results] == ["would-import"] * 3
    assert log.entries == {}
