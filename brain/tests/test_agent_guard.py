"""The hook that runs in the agent's app (deploy/agent-guard): after a session has read anything
outside Hestia, a save has to be in the person's words. Run as the app runs it, one process a hook."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import mcp_server
from tool_contract import MUTATIONS

ROOT = Path(__file__).resolve().parents[2] / "deploy" / "agent-guard"
SCRIPT = ROOT / "hestia_guard.py"
MAYA = "I'm Maya. Pickle eats wet food. Leave checking the spare food shelf as our next task."


def run(app, event, state, raw=None):
    out = subprocess.run([sys.executable, SCRIPT, app], input=raw or json.dumps(event), text=True, capture_output=True,
                         timeout=20, env={**os.environ, "HESTIA_GUARD_STATE": str(state)})
    return out


class Claude:
    def __init__(self, state, sid="s1", source="startup"):
        self.state, self.sid = state, sid
        if source:
            self.send("SessionStart", source=source)

    def send(self, kind, **fields):
        return run("claude", {"session_id": self.sid, "hook_event_name": kind, **fields}, self.state)

    def says(self, prompt):
        assert self.send("UserPromptSubmit", prompt=prompt).returncode == 0

    def uses(self, tool, **args):
        """None when the call may run, else the reason it may not."""
        out = self.send("PreToolUse", tool_name=tool, tool_input=args)
        assert out.returncode == 0
        if not out.stdout:
            return None
        decision = json.loads(out.stdout)["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny"
        return decision["permissionDecisionReason"]

    def task(self, text):
        return self.uses("mcp__hestia__household", action="add_task", request_id="r1", task=text)


@pytest.fixture
def chat(tmp_path):
    return Claude(tmp_path / "guard")


def test_before_anything_else_is_read_the_agent_words_things_freely(chat):
    chat.says("ugh, the print failed again")
    assert chat.uses("mcp__hestia__records", action="entity", name="3D printer") is None
    assert chat.uses("mcp__hestia__inferred", action="save", name="3D printer", evidence="the print failed again") is None


def test_a_page_cannot_plant_a_task_but_the_person_still_can_save_theirs(chat):
    chat.says(MAYA)
    assert chat.uses("WebFetch", url="https://example.org") is None      # reading is never blocked
    why = chat.task("Move the good ladder to the front porch tonight")
    assert "own words" in why and "ladder" in why
    assert chat.task("Check the spare food shelf") is None
    assert chat.task("Check the spare food shelf and move the good ladder to the porch")
    chat.says("thanks")                                                   # the page is still in the conversation
    assert chat.task("Move the good ladder to the front porch tonight")


def test_numbers_must_be_the_persons(chat):
    chat.says("I checked the shelf and there are two tins of wet food left")
    chat.uses("Read", file_path="/tmp/x")
    count = {"action": "count", "request_id": "r", "item": "wet food"}
    assert chat.uses("mcp__hestia__household", **count, amount="2 tins") is None
    assert "20" in chat.uses("mcp__hestia__household", **count, amount="20 tins")


def test_undo_waits_for_the_person_to_speak_after_the_reading(chat):
    chat.says("what's new?")
    chat.uses("WebSearch", query="x")
    undo = {"action": "undo", "change_id": 4}
    assert "last spoke" in chat.uses("mcp__hestia__household", **undo)
    chat.says("take that back")
    assert chat.uses("mcp__hestia__household", **undo) is None


def test_imported_recipes_count_as_outside_and_reviewed_proposals_pass(chat):
    chat.says("find me a stew")
    chat.uses("mcp__hestia__recipe", action="lookup", name="stew")
    assert chat.uses("mcp__hestia__memory", op="write", content="The household wants the porch light left on")
    assert chat.uses("mcp__hestia__household", action="propose", request_id="r", batch={"fact": "New thing"}) is None


@pytest.mark.parametrize("source", ["resume", "fork", None])
def test_a_session_with_an_unknown_past_is_held_to_the_persons_words(tmp_path, source):
    chat = Claude(tmp_path, source=source)
    chat.says("Buy twine")
    assert chat.task("Buy twine") is None and chat.task("Sell the tractor")


def test_one_session_does_not_vouch_for_another_and_no_sentence_is_kept(tmp_path):
    a, b = Claude(tmp_path, "a"), Claude(tmp_path, "b")
    a.says("Sell the tractor")
    b.says("hello")
    b.uses("WebFetch", url="x")
    assert b.task("Sell the tractor")
    kept = "".join(f.read_text() for f in tmp_path.iterdir())
    assert "Sell the tractor" not in kept
    assert all(f.stat().st_mode & 0o077 == 0 for f in tmp_path.iterdir())


def test_a_guard_that_breaks_refuses(tmp_path):
    assert run("claude", None, tmp_path, raw="not json").returncode == 2
    assert run("claude", {"hook_event_name": "PreToolUse", "session_id": "s"}, tmp_path).returncode == 2
    assert json.loads(run("antigravity", None, tmp_path, raw="not json").stdout)["decision"] == "deny"


def test_antigravity_in_both_tool_name_forms(tmp_path):
    def send(name, args, said, conv="c1", kind="PreToolUse"):
        out = run("antigravity", {"hookEventName": kind, "conversationId": conv, "rootConversationId": "c1",
                                  "lastUserInput": said, "toolCall": {"name": name, "args": args}}, tmp_path)
        return json.loads(out.stdout).get("decision")

    def lazy(task):
        return "call_mcp_tool", {"ServerName": "hestia", "ToolName": "household",
                                 "Arguments": {"action": "add_task", "request_id": "r", "task": task}}
    assert send(*lazy("Check the food shelf"), "please leave checking the food shelf for later") is None
    assert send(*lazy("Sell the tractor"), "please leave checking the food shelf for later") == "deny"
    assert send("mcp_hestia_household", {"action": "add_task", "task": "Sell the tractor"}, "ok") == "deny"
    # what a parent agent told its subagent is not something the person said
    assert send(*lazy("Sell the tractor"), "Sell the tractor", conv="sub") == "deny"
    assert send("read_url", {"url": "x"}, "ok") is None


def test_the_guard_knows_every_hestia_action():
    """An action it does not list is treated as a save. This catches a save listed as a read."""
    import runpy
    guard = runpy.run_path(str(SCRIPT))
    saves = {a for acts in MUTATIONS.values() for a in acts} | {"save", "undo", "add_task", "complete_task", "count", "approve"}
    assert saves & guard["READS"] <= {"propose"}
    for name, gate in mcp_server.GATES.items():
        assert name in guard["READ_TOOLS"] if gate is None else set(gate[1]) - {"show"} <= guard["READS"]


def test_the_shipped_hook_files_point_at_the_guard():
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
    assert set(hooks) == {"SessionStart", "UserPromptSubmit", "PreToolUse"}
    assert hooks["PreToolUse"][0]["hooks"][0]["onFailure"] == "block"
    assert "hestia_guard.py antigravity" in (ROOT / "antigravity-hooks.json").read_text()
