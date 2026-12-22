"""Place tags (here.py): one pick per visit, chosen by code, and an honest score."""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

import board
import config
import goals_store
import here

NOW = dt.datetime(2026, 12, 22, 14, 0)


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BOARD_REVIEW_STATE", tmp_path / "review.json")
    monkeypatch.setattr(config, "BOARD_LATER_STATE", tmp_path / "later.json")
    path = tmp_path / "queue.md"
    monkeypatch.setattr(board, "BOARD_QUEUE", path)

    def write(*rows):
        path.write_text("## Open\n\n| Added | Project | Item | Days | Done |\n|---|---|---|---|---|\n"
                        + "".join(f"| {added} | home | {item} | 1 |  |\n" for added, item in rows))
    write()
    return write


def test_picks_the_oldest_item_labelled_for_the_place(queue):
    queue(("2026-12-18", "**Reprint the bed 3 stake** @printer"),
          ("2026-12-10", "**Tighten the extruder** soon @Printer"),
          ("2026-11-01", "**Print the tax form**"),
          ("2026-11-02", "**Mail bob@printer.example** about parts"))
    t = here.tap("printer", NOW)
    assert (t["title"], t["age_days"], t["open_count"]) == ("Tighten the extruder", 12, 2)


def test_the_label_never_shows_in_the_title(queue):
    queue(("2026-12-10", "Tighten the extruder @printer"))
    assert here.tap("printer", NOW)["title"] == "Tighten the extruder"


def test_goal_steps_count_only_while_active_and_undone(queue):
    g = goals_store.propose("Workshop", [{"text": "Level the bed @printer"}, {"text": "Sweep"}])
    assert here.open_items("printer", NOW)[0] == []
    g = goals_store.approve(g["id"], g["title"], g["steps"])
    assert [i["title"] for i in here.open_items("printer", NOW)[0]] == ["Level the bed"]
    goals_store.mark_done(g["steps"][0]["id"])
    assert here.open_items("printer", NOW)[0] == []


@pytest.mark.parametrize("name,aliases,attrs", [
    ("3D Printer", [], {}), ("Model X", ["printer"], {}), ("Model X", [], {"place": "Printer"})])
def test_maintenance_for_a_machine_at_the_place(db, queue, name, aliases, attrs):
    db.upsert_entity("asset", name, aliases=aliases, attrs={**attrs, "interval_days": 30})
    db.upsert_entity("asset", "Furnace", attrs={"interval_days": 30})
    db.log_event("service", subject=name, subject_kind="asset", ts="2026-11-12T10:00:00")
    items, _ = here.open_items("printer", NOW)
    assert [(i["source"], i["age"]) for i in items] == [("maintenance", 10)]


def test_an_inventory_item_is_not_a_machine(db, queue):
    db.upsert_entity("thing", "Printer", attrs={"interval_days": 1})
    assert here.machines("printer") == set()
    assert "No machine in records" in here.tap_page("printer", "t", NOW)[0]


def test_one_pick_per_visit_even_after_an_answer(queue):
    queue(("2026-12-10", "**First** @printer"), ("2026-12-11", "**Second** @printer"))
    t = here.tap("printer", NOW)
    here.answer(t["id"], "useful", NOW)
    again = here.tap("printer", NOW + dt.timedelta(minutes=10))
    assert again["id"] == t["id"]
    page, _ = here.tap_page("printer", "t", NOW + dt.timedelta(minutes=10))
    assert "all for this visit" in page and "Second" not in page
    assert here.tap("printer", NOW + dt.timedelta(minutes=16))["title"] == "Second"


def test_an_answer_rests_an_item_and_wrong_retires_it(queue):
    queue(("2026-12-10", "**First** @printer"))
    here.answer(here.tap("printer", NOW)["id"], "not_now", NOW)
    assert here.tap("printer", NOW + dt.timedelta(days=1))["item_key"] is None
    t = here.tap("printer", NOW + dt.timedelta(days=4))
    assert t["title"] == "First"
    here.answer(t["id"], "wrong", NOW + dt.timedelta(days=4))
    assert here.tap("printer", NOW + dt.timedelta(days=60))["item_key"] is None


def test_a_row_waved_past_on_the_board_stays_quiet(queue):
    queue(("2026-12-10", "**First** @printer"))
    qid = board.read_queue(NOW.date())[0]["id"]
    board.later_row(qid, NOW.date())
    assert here.open_items("printer", NOW)[0] == []


def test_nothing_open_does_not_hold_the_visit(queue):
    assert here.tap("printer", NOW)["item_key"] is None
    queue(("2026-12-10", "**First** @printer"))
    assert here.tap("printer", NOW + dt.timedelta(minutes=1))["title"] == "First"


def test_a_source_that_fails_is_named_not_hidden(queue, monkeypatch):
    def broken(*a):
        raise OSError("gone")
    monkeypatch.setitem(here._SOURCES, "goals", ("goals", broken))
    assert "Could not read goals" in here.tap_page("printer", "t", NOW)[0]


@pytest.mark.parametrize("answers,passed", [
    (["useful"] * 7 + ["not_now"] * 2 + ["wrong"], True),
    (["useful"] * 6 + ["not_now"] * 4, False),
    (["useful"] * 8 + ["wrong"] * 2, False),
    (["useful"] * 9, False),
    (["wrong"] * 4 + ["useful"] * 6 + ["useful"] * 10, False)])   # later answers don't rescue it
def test_the_score_is_the_first_ten_answers(queue, answers, passed):
    queue(*((f"2026-11-{i + 1:02d}", f"**Job {i}** @printer") for i in range(len(answers))))
    for i, a in enumerate(answers):
        when = NOW + dt.timedelta(hours=i)
        here.answer(here.tap("printer", when)["id"], a, when)
    assert here.score("printer")["passed"] is passed


def test_the_pages(queue, monkeypatch):
    import hestia
    monkeypatch.setattr(hestia, "NFC_TOKEN", "tok")
    client = TestClient(hestia.app)
    queue(("2026-12-10", "**<b>Tighten</b> it** @printer"))
    assert client.get("/here?p=printer").status_code == 401
    assert client.get("/here?token=tok").status_code == 400
    page = client.get("/here?token=tok&p=printer")
    assert page.status_code == 200 and "&lt;b&gt;Tighten" in page.text and "<b>Tighten" not in page.text
    assert client.post("/here/answer", data={"tap": "1", "answer": "useful"}).status_code == 401
    form = {"token": "tok", "tap": "1", "answer": "useful"}
    assert client.post("/here/answer", data={**form, "answer": "maybe"}).status_code == 400
    assert client.post("/here/answer", data={**form, "tap": "99"}).status_code == 404
    assert "1 of 1 useful" in client.post("/here/answer", data=form).text
    monkeypatch.setenv("HESTIA_MODULES", "chores")
    assert client.get("/here?token=tok&p=printer").status_code == 404
