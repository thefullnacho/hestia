"""The calendar as iCalendar: feeds that a phone can subscribe to, and one-time imports that keep
UIDs, repeats and their exceptions, and list what they cannot read instead of guessing."""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

import calendar_ics as ics
import calendar_store as store

D = dt.datetime

FAMILY_ICS = """BEGIN:VCALENDAR\r
VERSION:2.0\r
PRODID:-//Apple Inc.//macOS//EN\r
BEGIN:VEVENT\r
UID:practice-1@icloud\r
DTSTART;TZID=America/New_York:20261201T153000\r
DTEND;TZID=America/New_York:20261201T163000\r
RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20270301T045959Z\r
EXDATE;TZID=America/New_York:20261208T153000\r
SUMMARY:Soccer practice\r
LOCATION:Field 2\\, Elm St\r
DESCRIPTION:Bring cleats\\nand water\r
BEGIN:VALARM\r
TRIGGER:-PT30M\r
ACTION:DISPLAY\r
END:VALARM\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:practice-1@icloud\r
RECURRENCE-ID;TZID=America/New_York:20261215T153000\r
DTSTART;TZID=America/New_York:20261216T170000\r
DTEND;TZID=America/New_York:20261216T180000\r
SUMMARY:Soccer practice\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:practice-1@icloud\r
RECURRENCE-ID;TZID=America/New_York:20261222T153000\r
DTSTART;TZID=America/New_York:20261222T153000\r
DTEND;TZID=America/New_York:20261222T163000\r
STATUS:CANCELLED\r
SUMMARY:Soccer practice\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:bday@icloud\r
DTSTART;VALUE=DATE:20261209\r
DTEND;VALUE=DATE:20261210\r
RRULE:FREQ=YEARLY\r
SUMMARY:Pop's birthday\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:bday@icloud\r
DTSTART;VALUE=DATE:20261209\r
SUMMARY:Pop's birthday (copy)\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:dentist@icloud\r
DTSTART:20261210T150000Z\r
DURATION:PT45M\r
SUMMARY:Dentist for a very long title that will need folding when it is written back out to a\r
  feed line\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:hourly@icloud\r
DTSTART:20261210T080000\r
DTEND:20261210T081000\r
RRULE:FREQ=HOURLY;INTERVAL=2\r
SUMMARY:Feed the puppies\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:garbage@icloud\r
DTSTART:20261210T080000\r
DTEND:20261210T090000\r
RRULE:FREQ=WEEKLY;BYDAY=XX\r
SUMMARY:Strange rule\r
END:VEVENT\r
END:VCALENDAR\r
"""


@pytest.fixture(autouse=True)
def house(db, monkeypatch):
    monkeypatch.setenv("HESTIA_TZ", "America/New_York")


def titles(lo, hi, **kw):
    return [(o["title"], o["start"]) for o in store.occurrences(lo, hi, **kw)]


# ---------- import ----------

def test_an_import_keeps_repeats_exceptions_and_uids_and_lists_what_it_cannot_read():
    report = ics.import_ics(FAMILY_ICS, person=None)
    assert sorted(report["added"]) == sorted(["Soccer practice", "Pop's birthday",
                                              "Dentist for a very long title that will need folding when "
                                              "it is written back out to a feed line"])
    assert report["duplicates"] == [{"title": "Pop's birthday (copy)", "uid": "bday@icloud"}]
    unread = {u["title"]: u["why"] for u in report["unreadable"]}
    assert set(unread) == {"Feed the puppies", "Strange rule"}
    assert "more often than daily" in unread["Feed the puppies"] and "BYDAY=XX" in unread["Strange rule"]
    practices = [s for t, s in titles(D(2026, 12, 1), D(2027, 1, 1)) if t == "Soccer practice"]
    # 8th skipped (EXDATE), 15th moved to the 16th at 5, 22nd cancelled by its override.
    assert practices == [D(2026, 12, 1, 15, 30), D(2026, 12, 16, 17), D(2026, 12, 29, 15, 30)]
    ev = store.by_uid("practice-1@icloud")
    assert ev["location"] == "Field 2, Elm St" and ev["notes"] == "Bring cleats\nand water"
    assert ev["rrule"].endswith("UNTIL=20270228T235959")    # the UTC end on the house clock
    dentist = store.by_uid("dentist@icloud")
    assert (dentist["start"], dentist["end"]) == ("2026-12-10T10:00:00", "2026-12-10T10:45:00")
    assert store.by_uid("bday@icloud")["all_day"]
    text = ics.describe_report(report)
    assert "Imported 3 event(s)." in text and "Could not read: Strange rule" in text


def test_importing_the_same_file_twice_adds_nothing():
    ics.import_ics(FAMILY_ICS)
    before = store.events(include_ended=True)
    again = ics.import_ics(FAMILY_ICS)
    assert again["added"] == [] and again["already_here"] == 3
    assert store.events(include_ended=True) == before


def test_an_import_for_one_person_files_every_event_under_them():
    store.add_person("Matt", key="matt")
    ics.import_ics(FAMILY_ICS, person="matt")
    assert all(ev["people"] == ["matt"] for ev in store.events())


def test_an_import_is_in_history_and_undoable():
    ics.import_ics(FAMILY_ICS)
    rows = store.history()
    assert {r["action"] for r in rows} == {"import"} and all(r["who"] == "import:ics" for r in rows)
    store.undo(rows[0]["id"])
    assert len(store.events()) == 2


def test_the_cli_imports_a_file(tmp_path, capsys):
    path = tmp_path / "export.ics"
    path.write_text(FAMILY_ICS)
    assert ics.main(["import", str(path), "--source", "ha"]) == 0
    assert "Imported 3 event(s)." in capsys.readouterr().out
    assert {ev["source"] for ev in store.events()} == {"ha"}


def test_ha_api_events_come_over_as_single_dates():
    raw = [{"start": "2026-12-09", "end": "2026-12-10", "summary": "Trash"},
           {"start": "2026-12-10T08:00:00-05:00", "end": "2026-12-10T12:00:00-05:00",
            "summary": "Fridge repair", "location": "Home"},
           {"start": "nonsense", "end": "x", "summary": "Bad"}]
    report = ics.import_ha_events(raw)
    assert report["added"] == ["Trash", "Fridge repair"] and report["unreadable"][0]["title"] == "Bad"
    assert "single dates" in report["notes"][0]
    assert titles(D(2026, 12, 9), D(2026, 12, 11)) == [("Trash", D(2026, 12, 9)), ("Fridge repair", D(2026, 12, 10, 8))]
    assert ics.import_ha_events(raw)["already_here"] == 2


# ---------- feeds ----------

def _family():
    store.add_person("Matt", key="matt")
    store.add_person("Lyla", key="lyla")
    eid = store.add("Practice", D(2026, 12, 1, 15, 30), D(2026, 12, 1, 16, 30), rrule="FREQ=WEEKLY;BYDAY=TU",
                    people=["matt"], notes="cleats")["id"]
    store.cancel_occurrence(eid, D(2026, 12, 8, 15, 30))
    store.move_occurrence(eid, D(2026, 12, 15, 15, 30), D(2026, 12, 16, 17), D(2026, 12, 16, 18))
    store.add("Piano", D(2026, 12, 2, 16), D(2026, 12, 2, 17), people=["lyla"])
    store.add("Trash out", D(2026, 12, 9), D(2026, 12, 10), all_day=True, rrule="FREQ=WEEKLY")
    return eid


def test_the_house_feed_carries_rules_exceptions_and_overrides():
    _family()
    text = ics.feed()
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;TZID=America/New_York:20261201T153000" in text
    assert "RRULE:FREQ=WEEKLY;BYDAY=TU" in text
    assert "EXDATE;TZID=America/New_York:20261208T153000" in text
    assert "RECURRENCE-ID;TZID=America/New_York:20261215T153000" in text
    assert "DTSTART;VALUE=DATE:20261209" in text and "DESCRIPTION:cleats\\nFor: Matt" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))


def test_a_persons_feed_has_their_events_and_the_houses_only():
    _family()
    text = ics.feed("matt")
    assert "SUMMARY:Practice" in text and "SUMMARY:Trash out" in text and "Piano" not in text


def test_a_feed_round_trips_through_an_import(tmp_path, monkeypatch):
    _family()
    lo, hi = D(2026, 12, 1), D(2027, 1, 15)
    before = titles(lo, hi)
    text = ics.feed()
    import config
    import records_store
    fresh = tmp_path / "fresh.db"
    monkeypatch.setattr(records_store, "DB_PATH", fresh)
    monkeypatch.setattr(config, "DB_PATH", fresh)
    report = ics.import_ics(text)
    assert len(report["added"]) == 3 and report["unreadable"] == []
    assert titles(lo, hi) == before


def test_a_long_line_folds_without_splitting_a_character():
    store.add("Café " * 30, D(2026, 12, 10, 9), D(2026, 12, 10, 10))
    text = ics.feed()
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    events, _ = ics.parse(text)
    assert events[0]["title"] == ("Café " * 30).strip()


def test_the_feeds_are_served_and_unknown_people_are_not():
    import hestia
    _family()
    with TestClient(hestia.app) as client:
        r = client.get("/calendar/house.ics")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
        assert "SUMMARY:Piano" in r.text
        r = client.get("/calendar/matt.ics")
        assert r.status_code == 200 and "Piano" not in r.text
        assert client.get("/calendar/nobody.ics").status_code == 404
        assert client.get("/calendar/..%2Fsecrets.ics").status_code == 404
