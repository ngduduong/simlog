import json
import subprocess
import sys
from pathlib import Path

from simlog import SimLog
from simlog.mcp_server import TOOLS, handle

ROOT = Path(__file__).resolve().parent.parent


def rpc(log, method, params=None, mid=1):
    return handle(log, {"jsonrpc": "2.0", "id": mid, "method": method,
                        "params": params or {}})


def call(log, name, args):
    reply = rpc(log, "tools/call", {"name": name, "arguments": args})
    result = reply["result"]
    return result["content"][0]["text"], result["isError"]


def test_initialize_and_tools_list(tmp_path):
    log = SimLog(tmp_path / "log.jsonl")
    reply = rpc(log, "initialize")
    assert reply["result"]["serverInfo"]["name"] == "simlog"
    names = [t["name"] for t in rpc(log, "tools/list")["result"]["tools"]]
    assert names == [t["name"] for t in TOOLS] and "sim_predict" in names


def test_full_agent_workflow(tmp_path):
    log = SimLog(tmp_path / "log.jsonl")
    entry, err = call(log, "sim_open", {"title": "premature completion",
                                        "symptom": "done without running"})
    assert not err and entry == "P1"
    attempt, _ = call(log, "sim_attempt",
                      {"entry": entry, "change": "completion interlock",
                       "proposed_by": "agent"})
    text, err = call(log, "sim_predict",
                     {"entry": entry, "attempt": attempt, "fix": ["task-a"]})
    assert not err
    # immutable: second prediction is an error result, not a crash
    _, err = call(log, "sim_predict",
                  {"entry": entry, "attempt": attempt, "fix": ["task-b"]})
    assert err
    call(log, "sim_observe", {"entry": entry, "attempt": attempt,
                              "fixed": ["task-a"]})
    call(log, "sim_verdict", {"entry": entry, "attempt": attempt,
                              "verdict": "keep"})
    brief, _ = call(log, "sim_resume", {})
    assert "premature completion" in brief and "1/1 hit" in brief
    report, _ = call(log, "sim_report", {})
    assert json.loads(report)["overall_precision"] == 1.0


def test_stdio_transport(tmp_path):
    log_path = tmp_path / "log.jsonl"
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "sim_open", "arguments": {"title": "drift"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "sim_resume", "arguments": {}}},
    ]
    proc = subprocess.run(
        [sys.executable, "-m", "simlog.mcp_server", "--log", str(log_path)],
        input="\n".join(json.dumps(m) for m in msgs),
        capture_output=True, text=True, cwd=ROOT, timeout=30)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]  # notification: no reply
    assert replies[1]["result"]["content"][0]["text"] == "P1"
    assert "drift" in replies[2]["result"]["content"][0]["text"]
