"""Calendar alerts in the phone reminder sync: whose phones, what they say, when they fire across
daylight saving, and what a phone gets after an event moved since it last synced."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

import calendar_store as store
import phone
import push
import tools.calendar as calendar

D = dt.datetime
NY = ZoneInfo("America/New_York")


@pytest.fixture(autouse=True)
def house(db, monkeypatch):
    """Alex's phone untied (the default phone), Dawn's tied to dawn, Matt's tied to matt."""
    monkeypatch.setenv("HESTIA_TZ", "America/New_York")
    for name, person in (("alex-17pro", None), ("dawn-15", "dawn"), ("matt-se", "matt")):
        phone.add_device(name)
        if person:
            phone.tie(name, person)


def synced(device, now=D(2026, 12, 7, 12, tzinfo=NY), days=14):
    return phone.reminders_for(device, days, now)


def cal_rows(body):
    return [r for r in body["reminders"] if r["id"].startswith("cal-")]


def test_a_persons_event_reaches_their_phone_and_a_house_event_every_phone():
    store.add("Practice", D(2026, 12, 8, 15, 30), D(2026, 12, 8, 16, 30), people=["matt"])
    store.add("Trash out", D(2026, 12, 9), D(2026, 12, 10), all_day=True)
    assert [r["text"] for r in cal_rows(synced("matt-se"))] == ["Practice (Matt) at 3:30pm", "Trash out, today"]
    assert [r["text"] for r in cal_rows(synced("dawn-15"))] == ["Trash out, today"]
    assert [r["text"] for r in cal_rows(synced("alex-17pro"))] == ["Trash out, today"]


def test_a_follower_hears_about_the_people_they_follow(monkeypatch):
    store.add("Practice", D(2026, 12, 8, 15, 30), D(2026, 12, 8, 16, 30), people=["matt"])
    monkeypatch.setenv("HESTIA_PERSON", "dawn")
    out = calendar.execute("follow", people=["Matt"])
    assert out.startswith("Following: Dawn now also gets the alerts for Matt's events")
    assert [r["text"] for r in cal_rows(synced("dawn-15"))] == ["Practice (Matt) at 3:30pm"]
    assert cal_rows(synced("alex-17pro")) == []


def test_someone_with_no_phone_lands_on_the_default_phone():
    store.add("Vet", D(2026, 12, 8, 10), D(2026, 12, 8, 11), people=["lily"])
    assert [r["text"] for r in cal_rows(synced("alex-17pro"))] == ["Vet (Lily) at 10am"]
    assert cal_rows(synced("dawn-15")) == []


def test_an_all_day_alert_fires_at_8_and_never_names_a_clock_time():
    store.add("Camp", D(2026, 12, 10), D(2026, 12, 13), all_day=True, people=["matt"])
    (row,) = cal_rows(synced("matt-se"))
    assert row["due_at"] == "2026-12-10T08:00:00-05:00"
    assert row["text"] == "Camp (Matt), today" and not any(ch.isdigit() for ch in row["text"])


def test_alerts_follow_the_wall_clock_across_daylight_saving():
    store.add("Practice", D(2026, 10, 27, 15, 30), D(2026, 10, 27, 16, 30), rrule="FREQ=WEEKLY", people=["matt"])
    rows = cal_rows(synced("matt-se", now=D(2026, 10, 26, 12, tzinfo=NY)))
    assert [r["due_at"] for r in rows] == ["2026-10-27T14:30:00-04:00", "2026-11-03T14:30:00-05:00"]


def test_a_cancelled_occurrence_has_no_alert_and_custom_alerts_apply():
    eid = store.add("Practice", D(2026, 12, 8, 15, 30), D(2026, 12, 8, 16, 30), rrule="FREQ=WEEKLY",
                    people=["matt"], alerts=[15, 24 * 60])["id"]
    store.cancel_occurrence(eid, D(2026, 12, 15, 15, 30))
    rows = cal_rows(synced("matt-se"))   # through Mon Dec 21 noon
    assert [(r["due_at"], r["text"]) for r in rows] == [
        ("2026-12-07T15:30:00-05:00", "Practice (Matt) tomorrow at 3:30pm"),
        ("2026-12-08T15:15:00-05:00", "Practice (Matt) at 3:30pm"),
    ]   # nothing for the cancelled 15th; the 22nd's day-before alert is past the horizon
    later = cal_rows(synced("matt-se", now=D(2026, 12, 13, 12, tzinfo=NY), days=10))
    assert [r["due_at"][:10] for r in later] == ["2026-12-21", "2026-12-22"]


def test_an_event_moved_after_the_phone_synced_replaces_its_alert():
    eid = store.add("Dentist", D(2026, 12, 9, 10), D(2026, 12, 9, 11), people=["matt"])["id"]
    first = synced("matt-se")
    (old,) = cal_rows(first)
    store.change_series(eid, start=D(2026, 12, 9, 14))
    second = synced("matt-se")
    (new,) = cal_rows(second)
    assert second["sync"] != first["sync"] and new["id"] != old["id"]
    assert (old["due_at"], new["due_at"]) == ("2026-12-09T09:00:00-05:00", "2026-12-09T13:00:00-05:00")


def test_a_change_from_another_window_pings_the_events_phones(monkeypatch):
    pinged = []
    monkeypatch.setattr(push, "active", lambda: True)
    monkeypatch.setattr(push, "notify_later", lambda reason, every_device=False, only=None:
                        pinged.append((reason, every_device, only)))
    eid = store.add("Practice", D(2026, 12, 8, 15, 30), D(2026, 12, 8, 16, 30), people=["matt"])["id"]
    store.cancel_occurrence(eid, D(2026, 12, 8, 15, 30), who="dawn")
    assert pinged == [("reminder", True, {"matt-se"})] * 2
    pinged.clear()
    store.add("Trash out", D(2026, 12, 9), D(2026, 12, 10), all_day=True)
    assert pinged == [("reminder", True, {"alex-17pro", "dawn-15", "matt-se"})]


def test_an_alert_before_a_3am_start_on_the_spring_forward_day_is_a_real_hour_early():
    # 2am does not exist on Mar 14 2027; the alert is an hour before 3am EDT, at 1am EST.
    store.add("Feed the puppies", D(2027, 3, 14, 3), D(2027, 3, 14, 3, 30), people=["matt"])
    (row,) = cal_rows(synced("matt-se", now=D(2027, 3, 13, 12, tzinfo=NY)))
    assert row["due_at"] == "2027-03-14T01:00:00-05:00"
    store.add("Camp", D(2027, 3, 14), D(2027, 3, 15), all_day=True, people=["matt"])
    assert "2027-03-14T08:00:00-04:00" in [r["due_at"] for r in cal_rows(synced("matt-se", now=D(2027, 3, 13, 12, tzinfo=NY)))]
