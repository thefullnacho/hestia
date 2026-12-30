import json
import os
import subprocess
import sys
from pathlib import Path

import household
import mcp_server
import pytest

BATCH = {
    "entities": [{"name": "Maya", "kind": "person"}, {"name": "Pickle", "kind": "pet"}],
    "links": [{"subject": "Maya", "relation": "cares for", "object": "Pickle"}],
    "fact": "Pickle eats wet food.",
    "next_step": "Check the spare food shelf.",
}


def test_cold_handoff_across_real_processes(tmp_path):
    launcher = Path(__file__).resolve().parents[1] / "handoff_trial.py"

    def run(*args, stdin=""):
        return subprocess.run(
            [sys.executable, launcher, *args],
            input=stdin,
            text=True,
            timeout=20,
            check=True,
            capture_output=True,
            cwd=tmp_path,
            env={
                **os.environ,
                "TMPDIR": str(tmp_path),
                "HESTIA_DB": str(tmp_path / "wrong.db"),
                "HESTIA_MCP_WRITES": "1",
            },
        ).stdout

    root = run("new").strip()

    def fresh(mode, action, **fields):
        messages = [
            {"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "tools/list"},
            {
                "method": "tools/call",
                "params": {
                    "name": "household",
                    "arguments": {"action": action, **fields},
                },
            },
        ]
        lines = run(
            mode,
            root,
            stdin="".join(
                json.dumps(dict(m, id=i, jsonrpc="2.0")) + "\n"
                for i, m in enumerate(messages)
            ),
        ).splitlines()
        hello, listing, reply = [json.loads(line)["result"] for line in lines]
        assert "overview" in hello["instructions"]
        assert [t["name"] for t in listing["tools"]] == ["household"]
        if reply["isError"]:
            return reply["content"][0]["text"]
        assert reply["structuredContent"] == json.loads(reply["content"][0]["text"])
        return reply["structuredContent"]

    assert fresh("read", "overview")["state"] == "uninitialized"
    assert not (Path(root) / "data").exists()
    assert fresh("read", "propose", batch=BATCH, request_id="first").startswith("Error")
    receipt = fresh("propose", "propose", batch=BATCH, request_id="first")
    assert receipt["status"] == "pending"
    assert fresh("propose", "propose", batch=BATCH, request_id="first") == receipt
    assert not fresh("read", "directory")["items"]
    assert "Approved." in run("review", root, stdin="approve\n")
    fresh(
        "propose",
        "propose",
        batch={"fact": "Food delivery is Friday."},
        request_id="delivery",
    )
    overview = fresh("read", "overview")
    assert [r["name"] for r in overview["directory"]["items"]] == ["Maya", "Pickle"]
    assert overview["links"]["items"][0]["relation"] == "cares for"
    assert overview["approved"]["items"][0]["batch"]["fact"] == BATCH["fact"]
    assert overview["pending"]["items"][0]["request_id"] == "delivery"
    work = overview["open"]["items"][0]
    assert work["batch"]["next_step"] == BATCH["next_step"]
    fresh(
        "propose",
        "propose",
        request_id="finish",
        batch={"closes": work["id"], "fact": "Two tins remain."},
    )
    assert "Rejected." in run("review", root, stdin="approve\nreject\n")
    assert fresh("read", "open")["items"] == []
    assert fresh("read", "rejected")["items"][0]["request_id"] == "delivery"
    assert (
        fresh("propose", "propose", batch=BATCH, request_id="first")["status"]
        == "approved"
    )
    assert not (tmp_path / "wrong.db").exists()


def test_fail_closed(monkeypatch, tmp_path, db):
    monkeypatch.setenv("HESTIA_MCP_HANDOFF", "propose")
    monkeypatch.setenv("HESTIA_MCP_WRITES", "1")
    monkeypatch.setattr(mcp_server, "AUDIT", tmp_path)
    args = {"action": "propose", "batch": BATCH, "request_id": "one"}
    for name, fields in [
        ("memory", {"op": "write", "content": "oops"}),
        ("household", {"action": "approve"}),
        ("household", dict(args, caller="operator")),
        ("household", dict(args, batch={"closes": True})),
    ]:
        assert mcp_server._call(name, fields)[1]
    assert "audit" in mcp_server._call("household", args)[0]
    monkeypatch.setenv("HESTIA_PERSON", "")
    assert mcp_server._call("household", {"action": "overview"})[1]
    monkeypatch.setenv("HESTIA_MODULES", "calendar")
    assert not mcp_server._tool_list()
    assert not db.DB_PATH.exists()


def test_atomicity_and_stale_decisions(db):
    household.propose("a", "one", BATCH)
    with pytest.raises(ValueError):
        household.propose("a", "one", {"fact": "different"})
    item = household.read("pending")["items"][0]
    with pytest.raises(ValueError):
        household.decide(dict(item, batch={"fact": "changed"}), True)
    household.decide(item, True)
    with pytest.raises(ValueError):
        household.decide(item, True)
    assert db.entity_profile("Pickle")["relations"][0]["other"] == "Maya"
    for name in ("one", "two"):
        household.propose(
            "b",
            name,
            {"closes": item["id"], "entities": [{"name": name, "kind": "place"}]},
        )
    first, second = household.read("pending")["items"]
    household.decide(first, True)
    with pytest.raises(ValueError):
        household.decide(second, True)
    assert not db.resolve("one", kind="place")


def test_directory_pages_without_private_attributes(db):
    for i in range(21):
        db.upsert_entity("asset", f"Machine {i}", attrs={"private": "hidden"})
    page = household.read("directory")
    assert "hidden" not in str(page)
    assert len(page["items"]) == 20
    assert (
        household.read("directory", page["next_offset"])["items"][0]["name"]
        == "Machine 20"
    )


def test_read_only_profile_overrides_operator_writes(db, monkeypatch):
    monkeypatch.setenv("HESTIA_MCP_HANDOFF", "read")
    monkeypatch.setenv("HESTIA_MCP_WRITES", "1")
    monkeypatch.delenv("HESTIA_PERSON", raising=False)
    assert not mcp_server.writes_enabled()
    assert (
        "propose"
        not in mcp_server._tool_list()[0]["inputSchema"]["properties"]["action"]["enum"]
    )
    assert mcp_server._call(
        "household", {"action": "propose", "batch": BATCH, "request_id": "r"}
    )[1]
    db.DB_PATH.write_bytes(b"unreadable store data")
    text, failed = mcp_server._call("household", {"action": "overview"})
    assert failed and "unavailable" in text


def test_handoff_continues_without_copying_names_or_links(db):
    for key in ("first", "other"):
        household.propose("a", key, dict(BATCH, fact=key))
        household.decide(household.read("pending")["items"][0], True)
    assert len(household.read("links")["items"]) == 1
    assert len(household.read("directory")["items"]) == 2


def test_duplicate_open_batch_under_another_caller(db):
    household.propose("a", "one", BATCH)
    with pytest.raises(ValueError, match="Already proposed"):
        household.propose("b", "two", BATCH)
    household.decide(household.read("pending")["items"][0], True)
    with pytest.raises(ValueError, match="Already proposed"):
        household.propose("b", "three", BATCH)
    assert len(household.read("open")["items"]) == 1
