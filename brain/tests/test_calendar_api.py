"""The app's calendar view: reads the week, and writes by hand through a guard, each write in the
calendar's history as "app" and undoable. Hard delete exists only here."""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

import calendar_store as store
import hestia

D = dt.datetime
H = {"X-Hestia-Calendar": "1", "Content-Type": "application/json"}


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setenv("HESTIA_TZ", "America/New_York")
    store.add_person("Matt", key="matt")
    store.add_person("Lyla", key="lyla")
    with TestClient(hestia.app) as c:
        yield c


def post(client, path, body):
    return client.post(path, json=body, headers=H)


def test_writes_need_the_pages_header_and_origin(client):
    body = {"title": "Dentist", "date": "2026-12-09", "time": "10:00"}
    assert client.post("/api/calendar/events", json=body).status_code == 409
    r = client.post("/api/calendar/events", json=body, headers={**H, "Origin": "http://evil.example"})
    assert r.status_code == 409 and store.events() == []


def test_add_by_hand_then_read_the_week(client):
    r = post(client, "/api/calendar/events", {"title": "Practice", "date": "2026-12-08", "time": "15:30",
                                               "end_time": "16:45", "repeat": "every Tuesday", "people": ["matt"],
                                               "location": "Field 2"})
    assert r.status_code == 200, r.text
    ev = r.json()["event"]
    assert ev["repeat_words"] == "every Tuesday at 3:30pm from Tue Dec 8" and ev["created_by"] == "app"
    post(client, "/api/calendar/events", {"title": "Camp", "date": "2026-12-10", "end_date": "2026-12-12",
                                          "people": ["lyla"]})
    week = client.get("/api/calendar", params={"start": "2026-12-07"}).json()
    assert [(o["title"], o["start"], o["end"]) for o in week["occurrences"]] == [
        ("Practice", "2026-12-08T15:30", "2026-12-08T16:45"), ("Camp", "2026-12-10T00:00", "2026-12-13T00:00")]
    mine = client.get("/api/calendar", params={"start": "2026-12-07", "person": "matt"}).json()
    assert [o["title"] for o in mine["occurrences"]] == ["Practice"]
    assert {r["person"] for r in week["roster"]} == {"matt", "lyla"}
    assert week["history"][0]["who"] == "app"


def test_bad_input_is_refused_and_files_nothing(client):
    for body in ({"date": "2026-12-08"}, {"title": "x"}, {"title": "x", "date": "2026-12-08", "repeat": "whenever"},
                 {"title": "x", "date": "2026-12-08", "people": ["zed"]},
                 {"title": "x", "date": "2026-12-08", "time": "10:00", "end_time": "09:00"}):
        assert post(client, "/api/calendar/events", body).status_code == 409
    assert store.events() == []


def test_change_one_date_later_ones_and_every_time(client):
    eid = post(client, "/api/calendar/events", {"title": "Practice", "date": "2026-12-08", "time": "15:30",
                                                 "repeat": "weekly", "people": ["matt"]}).json()["event"]["id"]
    base = f"/api/calendar/events/{eid}"
    assert post(client, base + "/change", {"date": "2026-12-08", "time": "16:00",
                                           "original_start": "2026-12-08T15:30:00"}).status_code == 409   # no scope
    r = post(client, base + "/change", {"scope": "this", "date": "2026-12-09", "time": "16:00",
                                        "original_start": "2026-12-08T15:30:00"})
    assert r.status_code == 200, r.text
    r = post(client, base + "/change", {"scope": "this_and_later", "date": "2026-12-22", "time": "17:00",
                                        "original_start": "2026-12-22T15:30:00", "title": "Late practice"})
    assert r.status_code == 200, r.text
    r = post(client, base + "/change", {"scope": "series", "date": "2026-12-15", "time": "15:00",
                                        "original_start": "2026-12-15T15:30:00"})
    assert r.status_code == 200, r.text
    got = [(o["title"], o["start"]) for o in store.occurrences(D(2026, 12, 7), D(2026, 12, 30))]
    assert got == [("Practice", D(2026, 12, 9, 16)), ("Practice", D(2026, 12, 15, 15)),
                   ("Late practice", D(2026, 12, 22, 17)), ("Late practice", D(2026, 12, 29, 17))]


def test_cancel_delete_and_undo(client):
    eid = post(client, "/api/calendar/events", {"title": "Piano", "date": "2026-12-09", "time": "16:00",
                                                 "repeat": "weekly"}).json()["event"]["id"]
    r = post(client, f"/api/calendar/events/{eid}/cancel", {"scope": "this", "original_start": "2026-12-09T16:00:00"})
    assert r.status_code == 200
    assert post(client, f"/api/calendar/events/{eid}/cancel",
                {"scope": "this", "original_start": "2026-12-10T16:00:00"}).status_code == 404
    deleted = post(client, f"/api/calendar/events/{eid}/delete", {})
    assert deleted.status_code == 200 and store.get(eid) is None
    assert post(client, f"/api/calendar/undo/{deleted.json()['change']}", {}).status_code == 200
    assert store.get(eid)["exceptions"][0]["kind"] == "cancel"
    detail = client.get(f"/api/calendar/events/{eid}").json()
    assert [h["action"] for h in detail["history"]] == ["undo", "delete", "cancel", "add"]
    assert client.get("/api/calendar/events/999").status_code == 404


def test_people_and_follows_from_the_app(client):
    r = post(client, "/api/calendar/people", {"name": "Jen Smith", "aliases": ["mom"]})
    assert r.status_code == 200 and r.json()["person"]["person"] == "jen_smith"
    assert store.resolve_person("Mom") == ("ok", ["jen_smith"])
    assert post(client, "/api/calendar/people/jen_smith/follow", {"follows": "matt"}).status_code == 200
    assert store.followers("matt") == {"jen_smith"}
    assert post(client, "/api/calendar/people/jen_smith/follow", {"follows": "nobody"}).status_code == 404


def test_the_view_is_served_and_on_the_menu(client):
    r = client.get("/app/calendar.js")
    assert r.status_code == 200 and "X-Hestia-Calendar" in r.text
    page = client.get("/app").text
    assert 'data-view="calendar"' in page and "/app/calendar.js" in page


# ---------- review fixes (PR #2) ----------

def test_giving_an_all_day_event_a_time_makes_it_timed_and_clearing_it_makes_it_all_day(client):
    eid = store.add("Fridge repair", D(2026, 12, 10), D(2026, 12, 11), all_day=True)["id"]
    r = post(client, f"/api/calendar/events/{eid}/change",
             {"scope": "series", "date": "2026-12-10", "time": "15:00", "end_time": "16:00"})
    assert r.status_code == 200, r.text
    assert [o["start"] for o in store.occurrences(D(2026, 12, 10), D(2026, 12, 11))] == [D(2026, 12, 10, 15)]
    r = post(client, f"/api/calendar/events/{eid}/change", {"scope": "series", "date": "2026-12-10", "time": ""})
    assert r.status_code == 200, r.text
    ev = store.get(eid)
    assert ev["all_day"] and (ev["start"], ev["end"]) == ("2026-12-10", "2026-12-11")


def test_one_date_cannot_switch_between_all_day_and_timed(client):
    eid = store.add("Trash", D(2026, 12, 7), D(2026, 12, 8), all_day=True, rrule="FREQ=WEEKLY")["id"]
    r = post(client, f"/api/calendar/events/{eid}/change", {"scope": "this", "original_start": "2026-12-14T00:00:00",
                                                           "date": "2026-12-14", "time": "07:00"})
    assert r.status_code == 409 and "all-day" in r.json()["error"]
    assert store.get(eid)["exceptions"] == []


def test_an_overnight_event_edits_with_its_end_on_the_next_day(client):
    eid = store.add("Night shift", D(2026, 12, 10, 22), D(2026, 12, 11, 1))["id"]
    r = post(client, f"/api/calendar/events/{eid}/change", {"scope": "series", "date": "2026-12-10", "time": "22:30",
                                                           "end_time": "01:00", "end_date": "2026-12-11"})
    assert r.status_code == 200, r.text
    assert (store.get(eid)["start"], store.get(eid)["end"]) == ("2026-12-10T22:30:00", "2026-12-11T01:00:00")
