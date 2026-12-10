"""The calendar tool over Hestia's own store: ranges and dates computed by code, repeats said
back, targets resolved by words, people and dates (asking when more than one fits), receipts
with undo, and the briefing section."""
from __future__ import annotations

import datetime as dt

import pytest

import briefing
import calendar_store as store
import tool_contract
import tools.calendar as calendar

D = dt.datetime
NOW = D(2026, 12, 7, 12, 0)   # Mon Dec 7 2026, noon


@pytest.fixture(autouse=True)
def frozen(db, monkeypatch):
    monkeypatch.setenv("HESTIA_TZ", "America/New_York")
    monkeypatch.setattr(calendar, "_now", lambda: NOW)
    return NOW


def run(**kw):
    return calendar.execute(**kw)


@pytest.fixture
def family():
    """Matt and Lyla, each with a Tuesday practice at a different time."""
    store.add_person("Matt", aliases=["Matty"])
    store.add_person("Lyla")
    run(action="add", title="Practice", when="Tuesday at 3:30pm", repeat="every Tuesday", people=["Matt"])
    run(action="add", title="Practice", when="Tuesday at 5pm", repeat="every Tuesday", people=["Lyla"])


# ---------- ranges ----------

def test_ranges_are_computed_by_the_tool():
    assert calendar._range(None, NOW)[2] == "the next 7 days"
    s, e, label = calendar._range("today", NOW)
    assert (s, e, label) == (D(2026, 12, 7), D(2026, 12, 8), "today")
    s, e, _ = calendar._range("this week", NOW)
    assert (s, e) == (D(2026, 12, 7), D(2026, 12, 14))
    s, e, _ = calendar._range("next week", NOW)
    assert (s, e) == (D(2026, 12, 14), D(2026, 12, 21))
    s, e, _ = calendar._range("this weekend", NOW)
    assert (s, e) == (D(2026, 12, 12), D(2026, 12, 14))
    s, e, label = calendar._range("on saturday", NOW)
    assert s == D(2026, 12, 12) and label == "Saturday Dec 12"
    assert calendar._range("whenever", NOW) is None


# ---------- add ----------

def test_add_a_repeat_is_turned_into_a_rule_and_said_back(family):
    ev = store.events()[0]
    assert ev["rrule"] == "FREQ=WEEKLY;BYDAY=TU" and ev["start"] == "2026-12-08T15:30:00"
    out = run(action="add", title="Swim", when="Thursday at 9am", repeat="every other Thursday until June",
              people=["Matty"])
    assert out.startswith("Added to the calendar: Swim, every other Thursday at 9am from Thu Dec 10 "
                          "until Mon May 31 (60 min), for Matt.")
    assert "Change #" in out


def test_add_without_a_clock_time_is_all_day_and_says_what_else_is_on():
    run(action="add", title="Pop's birthday", when="December 9")
    out = run(action="add", title="Dentist", when="December 9", notes="bring the card")
    assert out.startswith("Added to the calendar: Dentist, on Wed Dec 9.")
    assert "Also that day: Pop's birthday (all day)" in out
    ev = [e for e in store.events() if e["title"] == "Dentist"][0]
    assert ev["all_day"] and ev["notes"] == "bring the card" and ev["alerts"] == [store.ALL_DAY_ALERT]


def test_a_repeat_on_a_day_the_start_is_not_moves_the_start_to_the_first_one():
    run(action="add", title="Piano", when="4pm", repeat="Wednesdays")
    assert store.events()[0]["start"] == "2026-12-09T16:00:00"


@pytest.mark.parametrize("now, phrase, expected", [
    (D(2026, 12, 7, 12), "this Tuesday at 3pm", D(2026, 12, 8, 15)),    # said on a Monday
    (D(2026, 12, 7, 12), "next Tuesday at 3pm", D(2026, 12, 15, 15)),
    (D(2026, 12, 8, 12), "this Tuesday at 3pm", D(2026, 12, 8, 15)),    # said on a Tuesday
    (D(2026, 12, 8, 12), "next Tuesday at 3pm", D(2026, 12, 15, 15)),
    (D(2026, 12, 13, 12), "this Tuesday at 3pm", D(2026, 12, 15, 15)),  # said on a Sunday
    (D(2026, 12, 13, 12), "next Tuesday at 3pm", D(2026, 12, 15, 15)),
])
def test_this_and_next_tuesday_said_on_a_monday_a_tuesday_and_a_sunday(monkeypatch, now, phrase, expected):
    monkeypatch.setattr(calendar, "_now", lambda: now)
    out = run(action="add", title="Haircut", when=phrase)
    assert store.events()[0]["start"] == expected.isoformat()
    assert f"{expected:%a %b %-d}" in out   # the resolved date is said back


def test_an_unreadable_repeat_or_date_asks_and_stores_nothing():
    assert run(action="add", title="x", when="Tuesday", repeat="whenever the moon is full").startswith(
        "I couldn't read the repeat")
    assert run(action="add", title="x", when="sometime soon").startswith("I couldn't read the date")
    assert store.events() == []


def test_a_name_nobody_has_asks_to_add_them_and_files_nothing():
    out = run(action="add", title="Dentist", when="Dec 9 at 10am", people=["Zed"])
    assert out.startswith("I don't have a Zed on the calendar yet. Add them?")
    assert store.events() == []
    assert run(action="add_person", name="Zed").startswith("Added person Zed")
    assert run(action="add", title="Dentist", when="Dec 9 at 10am", people=["Zed"]).startswith("Added to the calendar")


def test_two_people_with_the_same_first_name_ask_which():
    store.add_person("Matt Smith")
    store.add_person("Matt Jones")
    out = run(action="add", title="Dentist", when="Dec 9 at 10am", people=["Matt"])
    assert out.startswith("Which Matt: Matt Jones (matt_jones) or Matt Smith (matt_smith)?")
    assert store.events() == []
    assert run(action="add", title="Dentist", when="Dec 9 at 10am", people=["matt_jones"]).startswith("Added")


def test_a_rotation_is_a_schedule_of_all_day_blocks():
    out = run(action="add", title="Dad's work", when="Thursday", repeat="2 on 2 off")
    ev = store.events()[0]
    assert ev["kind"] == "schedule" and ev["all_day"] and ev["rrule"] == "FREQ=DAILY;INTERVAL=4"
    assert (ev["start"], ev["end"]) == ("2026-12-10", "2026-12-12")
    assert "2 days on, 2 off" in out


# ---------- show and find ----------

def test_show_for_a_person_and_for_the_house(family):
    run(action="add", title="Trash out", when="Tuesday", repeat="weekly")
    out = run(action="show", when="tomorrow", people=["Matt"])
    assert out == "Calendar for Matt, tomorrow (1 event):\nTue Dec 8: Practice 3:30pm-4:30pm (Matt)"
    out = run(action="show", when="tomorrow")
    assert "Trash out (all day); Practice 3:30pm-4:30pm (Matt); Practice 5pm-6pm (Lyla)" in out
    assert run(action="show", when="whenever").startswith("I couldn't read")


def test_find_by_words_and_by_person(family):
    run(action="add", title="Science fair", when="Dec 17 at 6pm", location="the school")
    assert "Science fair at the school: Thu Dec 17 at 6pm" in run(action="find", target="the thing at the school")
    out = run(action="find", target="Lyla's practice")
    assert "Practice (Lyla): every Tuesday at 5pm from Tue Dec 8; next Tue Dec 8" in out
    assert "(Matt)" not in out
    assert run(action="find", target="Zed's practice").startswith("I don't have a Zed")


# ---------- change and cancel ----------

def test_two_kids_with_the_same_activity_resolve_by_name_and_ask_without_one(family):
    out = run(action="cancel", target="practice", on="Tuesday")
    assert out.startswith("Which one? #1 Practice (Matt), Tue Dec 8 at 3:30pm; #2 Practice (Lyla), Tue Dec 8 at 5pm")
    out = run(action="cancel", target="Matt's practice", on="Tuesday")
    assert out.startswith("Cancelled Practice on Tue Dec 8 at 3:30pm. The other dates stay.")
    occ = store.occurrences(D(2026, 12, 8), D(2026, 12, 9))
    assert [o["people"] for o in occ] == [["lyla"]]


def test_practice_is_cancelled_with_three_this_week_asks_which():
    run(action="add", title="Practice", when="Monday at 4pm", repeat="every Monday, Wednesday and Friday")
    out = run(action="cancel", target="practice", on="this week")
    assert out.startswith("Which one? #1 Practice, Mon Dec 7 at 4pm; #1 Practice, Wed Dec 9 at 4pm; "
                          "#1 Practice, Fri Dec 11 at 4pm")
    out = run(action="cancel", target="practice")
    assert out.startswith("Practice repeats (every Monday, Wednesday and Friday at 4pm from Mon Dec 7)")
    assert store.events()[0]["exceptions"] == []
    assert tool_contract.receipt("calendar", {"action": "cancel"}, out).status == "failed"
    out = run(action="cancel", target="practice", on="Friday")
    assert out.startswith("Cancelled Practice on Fri Dec 11 at 4pm.")
    assert tool_contract.receipt("calendar", {"action": "cancel"}, out).status == "succeeded"


def test_a_change_to_a_repeating_event_asks_the_scope_then_moves_one_date(family):
    out = run(action="change", target="Matt's practice", on="Tuesday", when="4pm")
    assert out.startswith("Practice repeats (every Tuesday at 3:30pm from Tue Dec 8). Change just Tue Dec 8")
    out = run(action="change", target="Matt's practice", on="Tuesday", when="4pm", scope="this")
    assert out.startswith("Changed Practice on Tue Dec 8 to Tue Dec 8 at 4pm; the other dates stay.")
    mine = store.occurrences(D(2026, 12, 8), D(2026, 12, 16), person="matt")
    assert [o["start"] for o in mine] == [D(2026, 12, 8, 16), D(2026, 12, 15, 15, 30)]


def test_change_from_a_date_on_and_every_time(family):
    out = run(action="change", target="Lyla's practice", on="Dec 15", when="6pm", scope="this_and_later")
    assert out.startswith("Changed Practice from Tue Dec 15 on: now Practice, every Tuesday at 6pm from Tue Dec 15")
    lyla = store.occurrences(D(2026, 12, 8), D(2026, 12, 23), person="lyla")
    assert [o["start"] for o in lyla] == [D(2026, 12, 8, 17), D(2026, 12, 15, 18), D(2026, 12, 22, 18)]
    out = run(action="change", target="Matt's practice", on="Dec 15", when="Wednesday", scope="series",
              location="Gym")
    assert "every Wednesday at 3:30pm from Wed Dec 9" in out
    matt = store.occurrences(D(2026, 12, 8), D(2026, 12, 17), person="matt")
    assert [(o["start"], o["location"]) for o in matt] == [(D(2026, 12, 9, 15, 30), "Gym"), (D(2026, 12, 16, 15, 30), "Gym")]


def test_a_one_off_changes_without_a_scope_and_cancels_whole():
    run(action="add", title="Dentist", when="Dec 9 at 10am")
    out = run(action="change", target="dentist", when="Thursday at 2pm")
    assert out.startswith("Changed Dentist (Wed Dec 9): now Dentist, Thu Dec 10 at 2pm.")
    out = run(action="cancel", target="dentist")
    assert out.startswith("Cancelled Dentist on Thu Dec 10 at 2pm.")
    assert store.occurrences(D(2026, 12, 1), D(2027, 1, 1)) == []
    assert len(store.events(include_ended=True)) == 1   # never a delete


def test_cancel_this_and_later_and_the_title_of_one_date_cannot_change_alone(family):
    out = run(action="change", target="Matt's practice", on="Tuesday", title="Scrimmage", scope="this")
    assert out.startswith("Only the time of one date can change on its own.")
    out = run(action="cancel", target="Matt's practice", on="Dec 22", scope="this_and_later")
    assert out.startswith("Cancelled Practice from Tue Dec 22 on; the earlier dates stay.")
    matt = store.occurrences(D(2026, 12, 1), D(2027, 2, 1), person="matt")
    assert [o["start"].day for o in matt] == [8, 15]


def test_an_event_number_picks_the_candidate(family):
    out = run(action="cancel", event_id=2, on="Tuesday")
    assert out.startswith("Cancelled Practice on Tue Dec 8 at 5pm.")
    assert run(action="cancel", event_id=99).startswith("Nothing on the calendar matches #99")


# ---------- undo and receipts ----------

def test_undo_takes_back_the_last_change_and_a_named_one(family, monkeypatch):
    monkeypatch.setenv("HESTIA_PERSON", "matt")   # a window that names its person
    before = store.get(1)
    run(action="cancel", target="Matt's practice", on="Tuesday")
    out = run(action="undo")
    assert out.startswith("Undid change #") and "cancelled Practice on Tue Dec 8" in out
    assert store.get(1)["exceptions"] == before["exceptions"]
    assert run(action="undo", change_id=999).startswith("Couldn't undo")


def test_a_bare_undo_never_takes_back_a_change_made_elsewhere(family, monkeypatch):
    monkeypatch.setenv("HESTIA_PERSON", "matt")
    run(action="cancel", target="Matt's practice", on="Tuesday")
    eid = store.add("Dentist", D(2026, 12, 9, 10), D(2026, 12, 9, 11), who="app")["id"]
    out = run(action="undo")       # the newest change is the app's; this window's own is the cancel
    assert out.startswith("Undid change #") and "cancelled Practice" in out and store.get(eid) is not None
    out = run(action="undo")       # nothing of this window's own left (the adds were the household's)
    assert out.startswith("Which change?") and "added Dentist (by app)" in out and store.get(eid) is not None
    assert len(store.events()) == 3


def test_a_bare_undo_in_the_shared_household_chat_asks_for_the_number(family):
    # Every phone and the kitchen mic are one "household" here, so the newest chat change may be
    # someone else's: a bare undo lists the recent changes and takes back nothing.
    out = run(action="undo")
    assert out.startswith("Which change? Everyone in the house shares this chat") and "#2 added Practice" in out
    assert len(store.events()) == 2
    out = run(action="undo", change_id=2)
    assert out.startswith("Undid change #2") and len(store.events()) == 1


def test_a_receipt_names_its_number_for_the_undo(family):
    out = run(action="cancel", target="Matt's practice", on="Tuesday")
    assert "Change #3; say undo #3 to take it back." in out


def test_a_bare_undo_skips_ones_own_change_after_half_an_hour(family, monkeypatch):
    monkeypatch.setenv("HESTIA_PERSON", "matt")
    run(action="cancel", target="Matt's practice", on="Tuesday")
    an_hour_ago = (dt.datetime.now() - dt.timedelta(hours=1)).isoformat(timespec="seconds")
    with store._conn() as c:
        c.execute("UPDATE cal_history SET at=?", (an_hour_ago,))
    assert run(action="undo").startswith("Which change? Nothing changed here")
    assert store.get(1)["exceptions"]


@pytest.mark.parametrize("text, status", [
    ("Added to the calendar: Dentist, on Wed Dec 9. Change #3; say undo #3 to take it back.", "succeeded"),
    ("Changed Practice on Tue Dec 8 to Tue Dec 8 at 4pm; the other dates stay. Change #4.", "succeeded"),
    ("Cancelled Practice on Fri Dec 11 at 4pm. Change #5.", "succeeded"),
    ("Undid change #5 (cancelled Practice). Change #6.", "succeeded"),
    ("Which one? #1 Practice (Matt), Tue Dec 8 at 3:30pm", "failed"),
    ("I don't have a Zed on the calendar yet. Add them?", "failed"),
    ("Nothing on the calendar matches 'zumba'.", "failed"),
    ("Practice repeats (every Tuesday). Which date: Tue Dec 8?", "failed"),
    ("Couldn't undo: no change", "failed"),
])
def test_calendar_receipts(text, status):
    assert tool_contract.receipt("calendar", {"action": "change"}, text).status == status


def test_every_calendar_write_is_a_mutation_and_reads_are_not():
    for action in ("add", "change", "cancel", "undo", "add_person"):
        assert tool_contract.mutation("calendar", {"action": action})
    for action in ("show", "find", "people"):
        assert not tool_contract.mutation("calendar", {"action": action})


def test_people_lists_the_roster(family):
    out = run(action="people")
    assert "Lyla (lyla)" in out and "Matt (matt): also matt, matty" in out


# ---------- briefing ----------

def test_briefing_lists_today_and_tomorrow():
    store.add("Pop's birthday", D(2026, 12, 8), D(2026, 12, 9), all_day=True)
    store.add("Fridge repair", D(2026, 12, 9, 8), D(2026, 12, 9, 12), location="Home")
    store.add("Lyla swim", D(2026, 12, 14, 9, 30), D(2026, 12, 14, 10))
    facts = briefing._calendar_facts(D(2026, 12, 8, 7, 10))
    assert facts == ["On the calendar today: Pop's birthday (all day).",
                     "On the calendar tomorrow at 8:00 am: Fridge repair at Home."]


def test_briefing_quiet_day_adds_nothing():
    assert briefing._calendar_facts(D(2026, 12, 20, 7, 10)) == []


# ---------- rotating schedules ----------

def test_is_today_a_new_schedule_day_is_a_lookup():
    store.add_person("Dad")
    store.add_person("Jen")
    run(action="add", title="Work", when="today", repeat="2 on 2 off", people=["Dad"])
    run(action="add", title="A week", when="Monday", repeat="every other week", kind="schedule", people=["Jen"])
    out = run(action="schedules")
    assert out == "Yes, today is a new schedule day for: Work (Dad); A week (Jen)."
    out = run(action="schedules", when="tomorrow")   # day two of Dad's block, Jen's off-week
    assert out == "No, tomorrow is not a new schedule day. Next: Work (Dad) on Fri Dec 11; A week (Jen) on Mon Dec 21."
    assert run(action="schedules", when="Friday").startswith("Yes, Fri Dec 11 is a new schedule day for: Work (Dad).")


def test_schedules_with_none_on_the_calendar_says_how_to_add_one():
    assert run(action="schedules").startswith("No schedules on the calendar.")
    assert not tool_contract.mutation("calendar", {"action": "schedules"})
