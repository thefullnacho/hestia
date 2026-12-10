"""Per-box modules (modules.py): the core plus what a household turned on, and nothing else."""
from __future__ import annotations

import pytest

import capabilities
import modules
import routing
import tools
from tools import skill


def _names(kind: str) -> list[str]:
    return [n for spec in modules.MODULES.values() for n in spec[kind]]


def test_every_tool_belongs_to_exactly_one_module():
    names = _names("tools")
    assert sorted(names) == sorted(set(names)), "a tool is claimed by two modules"
    assert set(names) == {s["function"]["name"] for s in tools.SCHEMAS}


def test_every_skill_pack_belongs_to_exactly_one_module():
    names = _names("skills")
    assert sorted(names) == sorted(set(names)), "a skill is claimed by two modules"
    assert set(names) == {s["name"] for s in skill._skills()}


def test_unset_or_all_turns_everything_on(monkeypatch):
    monkeypatch.delenv("HESTIA_MODULES", raising=False)
    assert modules.enabled() == set(modules.MODULES)
    monkeypatch.setenv("HESTIA_MODULES", "all")
    assert modules.enabled() == set(modules.MODULES)
    assert modules.off_tools() == set()


def test_a_calendar_only_box_keeps_the_core_and_the_calendar(monkeypatch):
    monkeypatch.setenv("HESTIA_MODULES", "calendar, nonsense")
    assert modules.enabled() == {"core", "calendar"}
    assert modules.tool_on("calendar") and modules.tool_on("reminder")
    assert not modules.tool_on("records") and not modules.tool_on("goals")
    assert not modules.skill_on("whelping") and not modules.skill_on("garden_bed")
    assert modules.today_on("reminders") and modules.today_on("calendar")
    assert not modules.today_on("queue") and not modules.today_on("maintenance")
    assert not modules.router_on("goals") and modules.router_on("calendar")


@pytest.fixture
def calendar_box(monkeypatch):
    monkeypatch.setenv("HESTIA_MODULES", "calendar")
    # conftest hides the box's real configuration; use the real check here.
    monkeypatch.setattr(capabilities, "unavailable_tools", capabilities._unavailable_tools)


def test_the_model_is_never_offered_a_tool_from_a_module_that_is_off(calendar_box):
    off = capabilities.unavailable_tools()
    assert {"records", "goals", "recipe", "inventory", "library", "doc"} <= off
    assert "calendar" not in off and "reminder" not in off
    for text in ("log 3 eggs from the hens", "save this recipe", "make a plan for the shed",
                 "how do I prune blueberries", "what's on the calendar this week"):
        names = {s["function"]["name"] for s in routing.request_schemas(text)}
        assert not names & off, text
    assert "calendar" in {s["function"]["name"] for s in routing.request_schemas("what's on the calendar this week")}


def test_a_tool_that_is_off_refuses_even_when_called_by_name(calendar_box):
    assert "not turned on" in tools.dispatch("records", {"action": "list"})


def test_a_skill_pack_that_is_off_never_matches(calendar_box):
    assert not [s for s in skill.matches("the puppies were whelped today, weigh the litter")
                if s["name"] == "whelping"]


def test_what_can_you_do_lists_only_what_is_on(calendar_box):
    text = capabilities.answer()
    assert "calendar" in text and "Remind you" in text
    assert "recipes" not in text and "records" not in text and "goals" not in text


def test_paths_of_a_module_that_is_off_are_not_there(monkeypatch):
    monkeypatch.setenv("HESTIA_MODULES", "calendar")
    for path in ("/queue", "/queue.json", "/queue/3/done", "/board.png", "/whelp", "/whelp/weigh",
                 "/nfc", "/nfc/log", "/identify", "/v1/identify", "/v1/feed", "/maintenance/due"):
        assert not modules.path_on(path), path
    for path in ("/today", "/app", "/health", "/queues", "/v1/chat/completions", "/calendar/house.ics"):
        assert modules.path_on(path), path
    monkeypatch.setenv("HESTIA_MODULES", "calendar,chores")
    assert modules.path_on("/queue") and not modules.path_on("/whelp")


def test_the_brain_answers_404_for_a_page_whose_module_is_off(monkeypatch):
    from fastapi.testclient import TestClient
    import hestia
    client = TestClient(hestia.app)
    monkeypatch.setenv("HESTIA_MODULES", "calendar")
    assert client.get("/queue.json").status_code == 404
    assert client.get("/whelp").status_code == 404
    monkeypatch.setenv("HESTIA_MODULES", "all")
    assert client.get("/queue.json").status_code != 404
