"""SIMLog MCP server — agents read/write Self-Improvement Memory in-session.

Stdlib-only JSON-RPC 2.0 over stdio implementing the Model Context Protocol
(initialize / tools/list / tools/call / ping). No SDK dependency, so it runs
anywhere Python does:

    simlog-mcp [--log .sim/log.jsonl]
    # or: python -m simlog.mcp_server

Register with an MCP client, e.g. Claude Code:
    claude mcp add simlog -- simlog-mcp --log .sim/log.jsonl

The agent workflow this enables: at session start call `sim_resume` to load
open root causes and unresolved predictions; before running an eval call
`sim_predict` (immutable); after, `sim_observe` + `sim_verdict`. Rejected
candidates get `sim_verdict` with verdict="rejected" so the next session
does not retry them.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .core import SimError, SimLog

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {"name": "sim_resume",
     "description": "Load the SIM resume brief: open root causes, attempt "
                    "history with prediction scores, unresolved loops, "
                    "calibration, and the resume checklist. Call at session "
                    "start or after a model/benchmark change.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "sim_open",
     "description": "Open a root-cause entry for a recurring harness problem.",
     "inputSchema": {"type": "object", "required": ["title"], "properties": {
         "title": {"type": "string"},
         "symptom": {"type": "string"},
         "hypothesis": {"type": "string"}}}},
    {"name": "sim_attempt",
     "description": "Record a fix attempt under a root-cause entry. Returns "
                    "the attempt id to use for prediction/observation.",
     "inputSchema": {"type": "object", "required": ["entry", "change"],
                     "properties": {
                         "entry": {"type": "string"},
                         "change": {"type": "string"},
                         "rationale": {"type": "string"},
                         "proposed_by": {"type": "string"},
                         "brief": {"type": "string"},
                         "branch": {"type": "string"},
                         "calibration": {"type": "boolean"}}}},
    {"name": "sim_predict",
     "description": "Record the immutable pre-run prediction: which cells "
                    "(tasks/games/seeds) this attempt should fix. Must be "
                    "called before observing outcomes; cannot be edited.",
     "inputSchema": {"type": "object",
                     "required": ["entry", "attempt", "fix"],
                     "properties": {
                         "entry": {"type": "string"},
                         "attempt": {"type": "string"},
                         "fix": {"type": "array", "items": {"type": "string"}},
                         "no_change": {"type": "array",
                                       "items": {"type": "string"}},
                         "risk": {"type": "string"}}}},
    {"name": "sim_observe",
     "description": "Record observed outcomes after a run. Coverage-only "
                    "cells (never reached comparison, as 'cell:reason') are "
                    "excluded from prediction scoring.",
     "inputSchema": {"type": "object", "required": ["entry", "attempt"],
                     "properties": {
                         "entry": {"type": "string"},
                         "attempt": {"type": "string"},
                         "fixed": {"type": "array", "items": {"type": "string"}},
                         "missed": {"type": "array", "items": {"type": "string"}},
                         "regressed": {"type": "array",
                                       "items": {"type": "string"}},
                         "coverage_only": {"type": "array",
                                           "items": {"type": "string"}}}}},
    {"name": "sim_verdict",
     "description": "Close an attempt: keep / revise / revert / rejected "
                    "(rejected = candidate not run or not selected; record "
                    "the reason so it is not retried).",
     "inputSchema": {"type": "object",
                     "required": ["entry", "attempt", "verdict"],
                     "properties": {
                         "entry": {"type": "string"},
                         "attempt": {"type": "string"},
                         "verdict": {"type": "string",
                                     "enum": ["keep", "revise", "revert",
                                              "rejected"]},
                         "reason": {"type": "string"},
                         "transfer_note": {"type": "string"}}}},
    {"name": "sim_review",
     "description": "Resume-time transfer review of an inherited mechanism: "
                    "retain / revise / replace / remove, with justification.",
     "inputSchema": {"type": "object",
                     "required": ["entry", "mechanism", "decision"],
                     "properties": {
                         "entry": {"type": "string"},
                         "mechanism": {"type": "string"},
                         "decision": {"type": "string",
                                      "enum": ["retain", "revise", "replace",
                                               "remove"]},
                         "justification": {"type": "string"}}}},
    {"name": "sim_report",
     "description": "Prediction calibration report: precision overall and "
                    "by proposer, per scored attempt.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "sim_unresolved",
     "description": "Open loops: predictions awaiting observation and "
                    "observations awaiting verdict.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "sim_export",
     "description": "Render the full SIM log as markdown.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def call_tool(log: SimLog, name: str, args: dict) -> str:
    if name == "sim_resume":
        return log.resume_brief()
    if name == "sim_open":
        return log.open_entry(args["title"], args.get("symptom", ""),
                              args.get("hypothesis", ""))
    if name == "sim_attempt":
        prov = {k: args[k] for k in ("proposed_by", "brief", "branch")
                if args.get(k)}
        return log.add_attempt(args["entry"], args["change"],
                               args.get("rationale", ""), prov,
                               bool(args.get("calibration", False)))
    if name == "sim_predict":
        log.predict(args["entry"], args["attempt"], args["fix"],
                    args.get("no_change", []), args.get("risk", ""))
        return "prediction recorded (immutable)"
    if name == "sim_observe":
        log.observe(args["entry"], args["attempt"], args.get("fixed", []),
                    args.get("missed", []), args.get("regressed", []),
                    args.get("coverage_only", []))
        return "observation recorded"
    if name == "sim_verdict":
        log.verdict(args["entry"], args["attempt"], args["verdict"],
                    args.get("reason", ""), args.get("transfer_note", ""))
        return "verdict recorded"
    if name == "sim_review":
        log.review(args["entry"], args["mechanism"], args["decision"],
                   args.get("justification", ""))
        return "review recorded"
    if name == "sim_report":
        return json.dumps(log.calibration_report(), indent=2)
    if name == "sim_unresolved":
        return json.dumps(log.unresolved(), indent=2)
    if name == "sim_export":
        return log.export_markdown()
    raise SimError(f"unknown tool: {name}")


def handle(log: SimLog, msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:  # notification, no reply
        return None
    try:
        if method == "initialize":
            result = {"protocolVersion": PROTOCOL_VERSION,
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "simlog",
                                     "version": __version__}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params", {})
            try:
                text = call_tool(log, params["name"], params.get("arguments", {}))
                result = {"content": [{"type": "text", "text": text}],
                          "isError": False}
            except (SimError, KeyError) as exc:
                result = {"content": [{"type": "text",
                                       "text": f"error: {exc}"}],
                          "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601,
                              "message": f"method not found: {method}"}}
    except Exception as exc:  # never crash the transport
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32603, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="simlog-mcp", description=__doc__)
    parser.add_argument("--log", default=".sim/log.jsonl")
    args = parser.parse_args(argv)
    log = SimLog(args.log)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = handle(log, msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
