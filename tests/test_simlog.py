import pytest

from simlog import SimError, SimLog


@pytest.fixture()
def log(tmp_path):
    return SimLog(tmp_path / ".sim" / "log.jsonl")


def seed(log):
    e = log.open_entry("death-frame drift", symptom="deaths [342,341,342]",
                       hypothesis="tick phase differs per life")
    a = log.add_attempt(e, "phase alignment", rationale="align restart phase",
                        provenance={"proposed_by": "Muse", "brief": "3"})
    return e, a


def test_prediction_immutable_and_no_hindsight(log):
    e, a = seed(log)
    log.predict(e, a, fix=["snake-s1"])
    with pytest.raises(SimError):
        log.predict(e, a, fix=["other"])
    e2 = log.open_entry("x")
    a2 = log.add_attempt(e2, "y")
    log.observe(e2, a2, fixed=["c1"])
    with pytest.raises(SimError):
        log.predict(e2, a2, fix=["c1"])


def test_scoring_excludes_coverage(log):
    e, a = seed(log)
    log.predict(e, a, fix=["snake-s1", "breakout-s1", "vex3-s1"])
    log.observe(e, a, fixed=["snake-s1"], missed=["breakout-s1"],
                coverage_only=["vex3-s1:never_started"])
    score = log.entries[e].attempts[0].prediction_score
    assert score["predicted"] == 2 and score["hits"] == 1
    assert score["precision"] == 0.5 and score["unscored_coverage"] == 1


def test_calibration_never_keeps_or_scores(log):
    e = log.open_entry("cal")
    a = log.add_attempt(e, "smoke", calibration=True)
    log.predict(e, a, fix=["c1"])
    log.observe(e, a, fixed=["c1"])
    assert log.entries[e].attempts[0].prediction_score is None
    with pytest.raises(SimError):
        log.verdict(e, a, "keep")


def test_rejected_candidates_recorded(log):
    e, a = seed(log)
    log.verdict(e, a, "rejected", reason="post-restart stepping moved deaths")
    assert log.entries[e].attempts[0].verdict == "rejected"


def test_persistence_and_resume_brief(log, tmp_path):
    e, a = seed(log)
    log.predict(e, a, fix=["snake-s1"], risk="breakout unchanged")
    log.observe(e, a, fixed=["snake-s1"])
    log.verdict(e, a, "keep", transfer_note="re-verify per game")
    log.review(e, "phase alignment", "retain", "P1 attempt 1.1")
    reopened = SimLog(tmp_path / ".sim" / "log.jsonl")
    brief = reopened.resume_brief()
    assert "death-frame drift" in brief and "1/1 hit" in brief
    assert "retain" in brief and "Resume checklist" in brief
    assert reopened.calibration_report()["overall_precision"] == 1.0
    assert reopened.unresolved() == []


def test_unresolved_tracks_open_loops(log):
    e, a = seed(log)
    log.predict(e, a, fix=["snake-s1"])
    assert log.unresolved()[0]["issue"].startswith("prediction awaiting")
    log.observe(e, a, fixed=["snake-s1"])
    assert log.unresolved()[0]["issue"].startswith("observation awaiting")
