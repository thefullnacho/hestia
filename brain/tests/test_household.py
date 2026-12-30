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


# --- save mode: tasks and counts without review, each undoable -----------------------------------


@pytest.fixture
def saver(db, monkeypatch, tmp_path):
    monkeypatch.setenv("HESTIA_MCP_HANDOFF", "save")
    monkeypatch.setattr(mcp_server, "AUDIT", tmp_path / "audit.jsonl")
    ids = iter(range(1000))

    def call(action, **fields):
        if action in ("add_task", "complete_task", "count", "propose"):
            fields.setdefault("request_id", f"r{next(ids)}")
        text, failed = mcp_server._call("household", {"action": action, **fields})
        return text if failed else json.loads(text)

    return call


def on_hand(name):
    import inventory_store

    return inventory_store.lookup(name)


def test_a_task_is_saved_finished_with_a_count_and_undone(saver):
    task = saver("add_task", task="Check the spare food shelf.")
    assert task["status"] == "saved"
    work = saver("open")["items"]
    assert [(w["id"], w["reviewed"]) for w in work] == [(task["id"], False)]
    done = saver("complete_task", task_id=task["id"], outcome="Shelf checked.", item="wet cat food", amount="two tins")
    assert saver("open")["items"] == [] and "2" in on_hand("wet cat food")
    assert saver("overview")["pending"]["items"] == []            # nothing for a person to do
    assert "finished by" in saver("undo", change_id=task["id"])   # newest first
    assert saver("undo", change_id=done["id"], request_id="harmless")["status"] == "undone"
    assert [w["id"] for w in saver("open")["items"]] == [task["id"]]
    assert "Nothing called" in on_hand("wet cat food")
    assert "Only a saved change" in saver("undo", change_id=done["id"])
    saver("undo", change_id=task["id"])
    assert saver("open")["items"] == [] and saver("saved")["items"] == []


def test_undoing_a_wrong_count_keeps_what_was_logged_around_it(saver):
    import inventory_store

    inventory_store.bought("Neem oil", "3 bottles")
    wrong = saver("count", item="neem", amount="30 bottles")
    assert wrong["saved"]["count"]["item"] == "Neem oil"          # says which item it landed on
    inventory_store.used("Neem oil", "1 bottle")
    assert "29" in on_hand("Neem oil")
    saver("undo", change_id=wrong["id"])
    assert "2 bottles" in on_hand("Neem oil")


def test_a_failed_completion_saves_no_count(saver):
    assert "not open" in saver("complete_task", task_id=7, item="twine", amount="3 rolls")
    assert "Nothing called" in on_hand("twine")


def test_retries_are_one_change_and_an_open_task_is_not_doubled(saver):
    first = saver("count", item="twine", amount="3 rolls", request_id="same")
    assert saver("count", item="twine", amount="3 rolls", request_id="same") == first
    assert "different change" in saver("count", item="twine", amount="4 rolls", request_id="same")
    saver("count", item="twine", amount="3 rolls")                # a later identical count is real
    assert len(saver("saved")["items"]) == 2
    saver("add_task", task="Buy twine")
    assert "Already there" in saver("add_task", task="buy twine")


def test_saving_directly_never_reaches_past_tasks_and_counts(saver, db):
    for bad in (
        saver("add_task", task="Give Juniper her medication"),
        saver("count", item="ibuprofen", amount="12"),
        saver("add_task", task="x", outcome="y"),
        saver("complete_task", task_id=1, item="twine"),
        saver("count", item="twine", amount="3", request_id="bad id!"),
    ):
        assert bad.startswith("Error")
    assert saver("propose", batch=BATCH)["status"] == "pending"   # people, links and facts wait
    assert saver("directory")["items"] == []
    approved = saver("pending")["items"][0]
    household.decide(approved, True)
    assert "Only a saved change" in saver("undo", change_id=approved["id"])
    saver("complete_task", task_id=approved["id"], outcome="done")   # it may finish a reviewed task


def test_only_save_mode_saves_directly(saver, monkeypatch):
    for mode in ("propose", "read"):
        monkeypatch.setenv("HESTIA_MCP_HANDOFF", mode)
        assert saver("add_task", task="Sweep").startswith("Error")
        assert saver("undo", change_id=1).startswith("Error")
        assert "add_task" not in json.dumps(mcp_server._tool_list())
    monkeypatch.setenv("HESTIA_MCP_HANDOFF", "save")
    monkeypatch.setenv("HESTIA_MODULES", "records")               # no inventory on this box
    assert saver("count", item="twine", amount="3").startswith("Error")
    assert "recognized" in saver("complete_task", task_id=1, item="twine", amount="3")


def test_no_audit_line_no_save(saver, monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "AUDIT", tmp_path)
    assert "audit" in saver("add_task", task="Sweep") and "audit" in saver("undo", change_id=1)
    assert saver("open")["items"] == []


def test_the_reviewer_can_leave_one_pending_and_reach_the_next(db, monkeypatch, capsys):
    import review_household

    household.propose("a", "one", {"fact": "first"})
    household.propose("a", "two", {"fact": "second"})
    answers = iter(["", "approve"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    review_household.main()
    assert household.read("approved")["items"][0]["batch"]["fact"] == "first"
    assert household.read("pending")["items"][0]["batch"]["fact"] == "second"
