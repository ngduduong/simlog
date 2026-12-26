import json
import subprocess

from simlog.ci import check, evaluate, is_harness_path


def test_harness_path_matching():
    assert is_harness_path("harness/runner.py")
    assert is_harness_path("src/harness/agent.py")
    assert is_harness_path("prompts/system.md")
    assert not is_harness_path("docs/readme.md")
    assert not is_harness_path("tests/test_runner.py")


def test_evaluate_gate():
    pred = "+" + json.dumps({"kind": "prediction", "fix": ["task-a"]})
    assert evaluate(["docs/x.md"], "")["passed"]
    assert not evaluate(["harness/runner.py"], "")["passed"]
    assert evaluate(["harness/runner.py"], pred)["passed"]
    # a verdict added without a prediction does not satisfy the gate
    verdict = "+" + json.dumps({"kind": "verdict", "verdict": "keep"})
    assert not evaluate(["harness/runner.py"], verdict)["passed"]


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True, text=True)


def _repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@t.t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "harness").mkdir()
    (tmp_path / "harness" / "runner.py").write_text("v1\n")
    _git(tmp_path, "add", "-A"); _git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_check_integration_fail_then_pass(tmp_path):
    repo = _repo(tmp_path)
    (repo / "harness" / "runner.py").write_text("v2\n")
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "harness change")
    code, msg = check(repo=str(repo), base="HEAD~1", head="HEAD", env={})
    assert code == 1 and "FAIL" in msg
    # add the prediction in a follow-up commit on the same PR range
    (repo / ".sim").mkdir()
    (repo / ".sim" / "log.jsonl").write_text(
        json.dumps({"kind": "prediction", "entry_id": "P1",
                    "attempt_id": "1.1", "fix": ["task-a"]}) + "\n")
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "prediction")
    code, msg = check(repo=str(repo), base="HEAD~2", head="HEAD", env={})
    assert code == 0 and "pass" in msg


def test_check_skip_requires_reason_and_is_loud(tmp_path):
    repo = _repo(tmp_path)
    (repo / "harness" / "runner.py").write_text("v2\n")
    _git(repo, "add", "-A"); _git(repo, "commit", "-qm", "fmt only")
    code, msg = check(repo=str(repo), base="HEAD~1", head="HEAD",
                      env={"SIMLOG_SKIP": "formatting only"})
    assert code == 0 and "SKIPPED" in msg and "formatting only" in msg
