"""calendar_store: wall times across daylight saving, repeats expanded on read, exceptions that
survive series changes, the roster, and undo that restores the exact prior state."""
from __future__ import annotations

import datetime as dt
import json

import pytest

import calendar_store as cal

D = dt.datetime
TZ = "America/New_York"   # DST ends Sun Nov 1 2026, begins Sun Mar 14 2027


@pytest.fixture(autouse=True)
def house(db, monkeypatch):
    monkeypatch.setenv("HESTIA_TZ", TZ)
    return cal


def weekly(title="Practice", start=D(2026, 10, 20, 15, 30), people=("matt",), **kw):
    return cal.add(title, start, start + dt.timedelta(hours=1), rrule="FREQ=WEEKLY;BYDAY=TU",
                   people=list(people), **kw)["id"]


def starts(lo, hi, **kw):
    return [o["start"] for o in cal.occurrences(lo, hi, **kw)]


def state(eid):
    with cal._conn() as c:
        return cal._snapshot(c, eid)


# ---------- time ----------

def test_a_weekly_3_30_stays_at_3_30_local_across_both_dst_changes():
    weekly()
    fall = starts(D(2026, 10, 25), D(2026, 11, 8))
    assert fall == [D(2026, 10, 27, 15, 30), D(2026, 11, 3, 15, 30)]
    spring = starts(D(2027, 3, 7), D(2027, 3, 21))
    assert spring == [D(2027, 3, 9, 15, 30), D(2027, 3, 16, 15, 30)]
    # The instants differ by the offset change, which is the point: wall time held, UTC moved.
    before, after = (cal.aware(d, TZ) for d in fall)
    assert before.utcoffset() == dt.timedelta(hours=-4) and after.utcoffset() == dt.timedelta(hours=-5)


def test_an_event_in_another_zone_is_shown_on_the_house_clock():
    cal.add("Call grandma", D(2026, 12, 8, 18, 0), D(2026, 12, 8, 18, 30), tz="Europe/Paris")
    assert starts(D(2026, 12, 8), D(2026, 12, 9)) == [D(2026, 12, 8, 12, 0)]


def test_all_day_and_multi_day_events_overlap_every_day_they_cover():
    cal.add("Camp", D(2026, 12, 10), D(2026, 12, 13), all_day=True)
    for day in (10, 11, 12):
        occ = cal.occurrences(D(2026, 12, day), D(2026, 12, day + 1))
        assert [o["title"] for o in occ] == ["Camp"] and occ[0]["all_day"]
    assert cal.occurrences(D(2026, 12, 13), D(2026, 12, 14)) == []
    ev = cal.get(cal.events()[0]["id"])
    assert ev["start"] == "2026-12-10" and ev["end"] == "2026-12-13" and ev["alerts"] == [cal.ALL_DAY_ALERT]


def test_an_all_day_end_before_its_start_is_one_day():
    eid = cal.add("Birthday", D(2026, 12, 10, 9), D(2026, 12, 10, 9), all_day=True)["id"]
    assert cal.get(eid)["end"] == "2026-12-11"


def test_a_timed_event_must_end_after_it_starts_and_a_bad_rule_is_refused():
    with pytest.raises(ValueError):
        cal.add("x", D(2026, 12, 10, 9), D(2026, 12, 10, 9))
    with pytest.raises(ValueError, match="repeat rule"):
        cal.add("x", D(2026, 12, 10, 9), D(2026, 12, 10, 10), rrule="FREQ=SOMETIMES")
    assert cal.events() == []


# ---------- exceptions ----------

def test_cancel_one_move_another_then_change_the_series_from_a_date_keeps_both_exceptions():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.cancel_occurrence(eid, D(2026, 12, 8, 15, 30))
    cal.move_occurrence(eid, D(2026, 12, 15, 15, 30), D(2026, 12, 16, 17, 0), D(2026, 12, 16, 18, 0))
    # From Dec 22 on, practice is at 4:00.
    res = cal.change_from(eid, D(2026, 12, 22, 15, 30), start=D(2026, 12, 22, 16, 0))
    assert starts(D(2026, 12, 1), D(2027, 1, 6)) == [
        D(2026, 12, 1, 15, 30), D(2026, 12, 16, 17, 0), D(2026, 12, 22, 16, 0),
        D(2026, 12, 29, 16, 0), D(2027, 1, 5, 16, 0)]
    assert len(res["ids"]) == 2
    old = cal.get(eid)
    assert {x["kind"] for x in old["exceptions"]} == {"cancel", "move"}


def test_a_series_change_shifts_later_exceptions_with_it():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.cancel_occurrence(eid, D(2026, 12, 15, 15, 30))
    cal.change_from(eid, D(2026, 12, 8, 15, 30), start=D(2026, 12, 8, 16, 0))
    assert starts(D(2026, 12, 1), D(2026, 12, 23)) == [
        D(2026, 12, 1, 15, 30), D(2026, 12, 8, 16, 0), D(2026, 12, 22, 16, 0)]
    swim = cal.add("Swim", D(2026, 12, 2, 9), D(2026, 12, 2, 10), rrule="FREQ=WEEKLY;BYDAY=WE")["id"]
    cal.cancel_occurrence(swim, D(2026, 12, 9, 9, 0))
    cal.change_series(swim, start=D(2026, 12, 3, 10, 0))   # Wednesdays at 9 become Thursdays at 10
    swims = [o["start"] for o in cal.occurrences(D(2026, 12, 1), D(2026, 12, 18)) if o["title"] == "Swim"]
    assert swims == [D(2026, 12, 3, 10, 0), D(2026, 12, 17, 10, 0)]


def test_a_moved_occurrence_shows_in_a_range_its_original_day_is_not_in():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.move_occurrence(eid, D(2026, 12, 8, 15, 30), D(2026, 12, 12, 10, 0), D(2026, 12, 12, 11, 0))
    occ = cal.occurrences(D(2026, 12, 12), D(2026, 12, 13))
    assert [(o["start"], o["moved"], o["original_start"]) for o in occ] == [
        (D(2026, 12, 12, 10, 0), True, "2026-12-08T15:30:00")]
    assert starts(D(2026, 12, 8), D(2026, 12, 9)) == []


def test_cancelling_a_date_that_is_not_an_occurrence_is_refused():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    with pytest.raises(LookupError):
        cal.cancel_occurrence(eid, D(2026, 12, 9, 15, 30))


def test_end_series_from_a_date_keeps_the_earlier_ones_and_from_the_start_ends_it():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.end_series(eid, D(2026, 12, 15, 15, 30))
    assert starts(D(2026, 12, 1), D(2027, 1, 1)) == [D(2026, 12, 1, 15, 30), D(2026, 12, 8, 15, 30)]
    cal.end_series(eid, D(2026, 12, 1, 15, 30))
    assert cal.get(eid)["status"] == "ended" and cal.occurrences(D(2026, 12, 1), D(2027, 1, 1)) == []


def test_a_split_of_a_counted_series_keeps_the_total():
    eid = cal.add("Lessons", D(2026, 12, 1, 15), D(2026, 12, 1, 16), rrule="FREQ=WEEKLY;COUNT=6")["id"]
    cal.change_from(eid, D(2026, 12, 15, 15), start=D(2026, 12, 15, 17))
    got = starts(D(2026, 12, 1), D(2027, 3, 1))
    assert len(got) == 6 and got[2] == D(2026, 12, 15, 17)


# ---------- undo ----------

def _round_trip(make_change, eid):
    before = state(eid)
    res = make_change()
    cal.undo(res["change"])
    assert state(eid) == before
    for other in res["ids"]:
        if other != eid:
            assert state(other) is None


@pytest.mark.parametrize("kind", ["cancel", "move", "end", "series", "split", "alerts", "delete"])
def test_undo_of_each_change_kind_restores_the_exact_prior_state(kind):
    eid = weekly(start=D(2026, 12, 1, 15, 30), notes="cleats", location="Field 2")
    cal.cancel_occurrence(eid, D(2026, 12, 8, 15, 30))   # an exception already there
    changes = {
        "cancel": lambda: cal.cancel_occurrence(eid, D(2026, 12, 15, 15, 30)),
        "move": lambda: cal.move_occurrence(eid, D(2026, 12, 15, 15, 30), D(2026, 12, 16, 9), D(2026, 12, 16, 10)),
        "end": lambda: cal.end_series(eid, D(2026, 12, 22, 15, 30)),
        "series": lambda: cal.change_series(eid, start=D(2026, 12, 1, 17), title="Late practice", people=["lyla"]),
        "split": lambda: cal.change_from(eid, D(2026, 12, 15, 15, 30), start=D(2026, 12, 15, 16), location="Gym"),
        "alerts": lambda: cal.set_alerts(eid, [15, 120]),
        "delete": lambda: cal.delete_event(eid),
    }
    _round_trip(changes[kind], eid)


def test_undo_of_an_add_removes_it_and_undo_of_that_brings_it_back():
    res = cal.add("Dentist", D(2026, 12, 9, 10), D(2026, 12, 9, 11), people=["dawn"])
    snap = state(res["id"])
    u = cal.undo(res["change"])
    assert state(res["id"]) is None
    cal.undo(u["change"])
    assert state(res["id"]) == snap


def test_undo_refuses_when_the_event_changed_since_and_never_twice():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    first = cal.cancel_occurrence(eid, D(2026, 12, 8, 15, 30))
    cal.cancel_occurrence(eid, D(2026, 12, 15, 15, 30))
    with pytest.raises(ValueError, match="changed after"):
        cal.undo(first["change"])
    last = cal.last_change()
    cal.undo(last["id"])
    cal.undo(first["change"])
    with pytest.raises(ValueError, match="already undone"):
        cal.undo(first["change"])
    assert cal.get(eid)["exceptions"] == []


def test_history_names_who_made_each_change(monkeypatch):
    monkeypatch.setenv("HESTIA_PERSON", "dawn")
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.move_occurrence(eid, D(2026, 12, 8, 15, 30), D(2026, 12, 8, 16), D(2026, 12, 8, 17), who="app")
    rows = cal.history(eid=eid)
    assert [(r["who"], r["action"]) for r in rows] == [("app", "move"), ("dawn", "add")]
    with cal._conn() as c:
        row = c.execute("SELECT before, after FROM cal_history WHERE id=?", (rows[0]["id"],)).fetchone()
    assert json.loads(row["before"])[str(eid)]["exceptions"] == []
    assert json.loads(row["after"])[str(eid)]["exceptions"][0]["kind"] == "move"


# ---------- the roster ----------

def test_two_people_with_the_same_first_name_ask_until_a_nickname_exists():
    a = cal.add_person("Matt Smith")
    b = cal.add_person("Matt Jones", aliases=["MJ"])
    assert a["person"] != b["person"]
    assert cal.resolve_person("Matt") == ("ambiguous", sorted([a["person"], b["person"]]))
    assert cal.resolve_person("mj") == ("ok", [b["person"]])
    assert cal.resolve_person("Matt Smith") == ("ok", [a["person"]])
    cal.add_alias(a["person"], "Matty")
    assert cal.resolve_person("Matty's") == ("ok", [a["person"]])


def test_a_name_nobody_has_is_unknown_and_a_tied_phone_is_on_the_roster(monkeypatch):
    import phone
    phone.add_device("dawn-15")
    phone.tie("dawn-15", "dawn")
    assert cal.resolve_person("Zed") == ("unknown", [])
    assert cal.resolve_person("Dawn") == ("ok", ["dawn"])
    assert [r["person"] for r in cal.roster()] == ["dawn"] and cal.roster()[0]["phone"]


def test_a_person_key_is_checked_and_not_reused():
    cal.add_person("Lyla", key="lyla")
    with pytest.raises(ValueError):
        cal.add_person("Lyla again", key="lyla")
    with pytest.raises(ValueError):
        cal.add_person("Bad", key="Not Valid")


def test_schedule_starts_is_a_lookup():
    cal.add("Dad's work", D(2026, 12, 7), D(2026, 12, 9), all_day=True, rrule="FREQ=DAILY;INTERVAL=4",
            kind="schedule", people=["dad"])
    starting, others = cal.schedule_starts(dt.date(2026, 12, 11))
    assert [o["title"] for o in starting] == ["Dad's work"] and others == []
    starting, others = cal.schedule_starts(dt.date(2026, 12, 12))   # day two of the block
    assert starting == [] and others[0]["next"]["start"] == D(2026, 12, 15)


def test_moving_a_split_series_earlier_keeps_its_end_in_step():
    eid = weekly(start=D(2026, 12, 1, 15, 30))
    cal.change_from(eid, D(2026, 12, 15, 15, 30), start=D(2026, 12, 15, 17))
    cal.change_series(eid, start=D(2026, 12, 1, 15))      # the old half, half an hour earlier
    assert starts(D(2026, 12, 1), D(2026, 12, 23)) == [
        D(2026, 12, 1, 15), D(2026, 12, 8, 15), D(2026, 12, 15, 17), D(2026, 12, 22, 17)]
