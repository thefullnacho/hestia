"""Reminder parsing — the date math lives in the tool (never the model), so this is where
it's pinned. Regression guard for the bug where a named calendar date ('July 1, 2026 at
7:05 am') returned None and the tool said "I couldn't read the time" no matter how it was
phrased. `_parse_when` takes an explicit `now`, so every case resolves deterministically."""
from __future__ import annotations

import datetime as dt

import pytest

import reminders_store
import tools.reminder as reminder

# A fixed "now": Sun 2026-06-28 12:00, so "already passed today" and "no year, already
# passed this year" both have a stable answer.
NOW = dt.datetime(2026, 6, 28, 12, 0)


@pytest.mark.parametrize("phrase, expected", [
    # Named calendar dates — the reported failure and its variants.
    ("July 1, 2026 at 7:05 am", dt.datetime(2026, 7, 1, 7, 5)),
    ("July 1 2026 7:05am",      dt.datetime(2026, 7, 1, 7, 5)),
    ("1 July 2026 at 9pm",      dt.datetime(2026, 7, 1, 21, 0)),   # day-first
    ("Dec 25 at 8am",           dt.datetime(2026, 12, 25, 8, 0)),  # no year, still ahead
    ("June 20",                 dt.datetime(2027, 6, 20, 9, 0)),   # no year+time: rolls, 9am default
    # ISO datetimes a caller may pass directly.
    ("2026-07-01T07:05",        dt.datetime(2026, 7, 1, 7, 5)),
    ("2026-07-01 07:05",        dt.datetime(2026, 7, 1, 7, 5)),
    # Relative clock times -> next occurrence from NOW (12:00).
    ("9pm",                     dt.datetime(2026, 6, 28, 21, 0)),  # still ahead today
    ("7am",                     dt.datetime(2026, 6, 29, 7, 0)),   # passed -> tomorrow
    ("at 7:00",                 dt.datetime(2026, 6, 29, 7, 0)),
    ("noon",                    dt.datetime(2026, 6, 29, 12, 0)),  # == now -> tomorrow
    # Relative days + fuzzy dayparts.
    ("tomorrow at 7",           dt.datetime(2026, 6, 29, 7, 0)),
    ("tomorrow morning at 9:00 am", dt.datetime(2026, 6, 29, 9, 0)),
    ("tomorrow morning at 8:30", dt.datetime(2026, 6, 29, 8, 30)),
    ("tomorrow morning, 7:15 a.m.", dt.datetime(2026, 6, 29, 7, 15)),
    ("Monday afternoon at 2:15", dt.datetime(2026, 6, 29, 14, 15)),
    ("this evening at 7", dt.datetime(2026, 6, 28, 19, 0)),
    ("June 30 morning at 10 AM", dt.datetime(2026, 6, 30, 10, 0)),
    ("tomorrow evening at 18:30", dt.datetime(2026, 6, 29, 18, 30)),
    ("tomorrow morning",        dt.datetime(2026, 6, 29, 9, 0)),
    ("tonight",                 dt.datetime(2026, 6, 28, 21, 0)),
    # "tonight at <bare hour>" means evening: bare 4-11 after 'tonight' reads as PM.
    ("tonight at 9",            dt.datetime(2026, 6, 28, 21, 0)),
    ("tonight at 6:30",         dt.datetime(2026, 6, 28, 18, 30)),
    # Weekday names -> the soonest such day ahead (NOW is a Sunday); 9am when no time given.
    ("saturday",                dt.datetime(2026, 7, 4, 9, 0)),
    ("next tuesday at 2pm",     dt.datetime(2026, 6, 30, 14, 0)),
    ("fri 10am",                dt.datetime(2026, 7, 3, 10, 0)),
    ("sunday at 3pm",           dt.datetime(2026, 6, 28, 15, 0)),   # today, still ahead
    ("sunday",                  dt.datetime(2026, 7, 5, 9, 0)),     # today's 9am passed -> next week
    ("next sunday",             dt.datetime(2026, 7, 5, 9, 0)),     # sunday of next week
    ("tonight at 4",            dt.datetime(2026, 6, 28, 16, 0)),
    ("tonight at 9pm",          dt.datetime(2026, 6, 28, 21, 0)),  # explicit pm, unchanged
    ("tonight at 9am",          dt.datetime(2026, 6, 29, 9, 0)),   # explicit am stays literal
    ("tonight at 1",            dt.datetime(2026, 6, 29, 1, 0)),   # small hours = after midnight
    # Relative durations — the kitchen-timer path (NOW = 12:00).
    ("10 minutes",              dt.datetime(2026, 6, 28, 12, 10)),
    ("10 minute timer",         dt.datetime(2026, 6, 28, 12, 10)),  # extra words ignored
    ("in 20 min",               dt.datetime(2026, 6, 28, 12, 20)),
    ("20m",                     dt.datetime(2026, 6, 28, 12, 20)),
    ("90 seconds",              dt.datetime(2026, 6, 28, 12, 1, 30)),
    ("1 hour 30 minutes",       dt.datetime(2026, 6, 28, 13, 30)),  # summed
    ("an hour",                 dt.datetime(2026, 6, 28, 13, 0)),   # word quantity
    ("in an hour",              dt.datetime(2026, 6, 28, 13, 0)),
    ("1.5 hours",               dt.datetime(2026, 6, 28, 13, 30)),  # fractional
])
def test_parse_when_resolves(phrase, expected):
    assert reminder._parse_when(phrase, NOW) == expected


@pytest.mark.parametrize("phrase", [
    "",            # empty
    "now",         # not a clock/date the tool resolves
    "Feb 30 at 9am",  # impossible calendar date
    "tomorrow morning at 9:65",
    "tomorrow morning at 9 pm",
    "tomorrow afternoon at 3 am",
    "tomorrow morning at 20:00",
    "tomorrow morning at 14 am",
    "tomorrow morning at",
    "someday",     # gibberish
    "at 99:00",    # out-of-range time
])
def test_parse_when_unreadable_returns_none(phrase):
    assert reminder._parse_when(phrase, NOW) is None


def test_bare_timer_defaults_label(db):
    """'set a 10 minute timer' carries no text — it should file a 'Timer' row, not refuse."""
    out = reminder.execute("create", when="10 minutes")
    assert out.startswith("Reminder #")
    assert "Timer" in out
    assert "Timer" in reminder.execute("list")


def test_create_files_a_row_and_lists_it(db):
    """End-to-end through execute(): a named-date create lands a row the list action shows."""
    out = reminder.execute("create", text="take out the trash", when="July 1, 2026 at 7:05 am")
    assert out.startswith("Reminder #")
    assert "Jul 1" in out and "7:05 AM" in out
    listed = reminder.execute("list")
    assert "take out the trash" in listed


def test_create_rejects_unreadable_time(db):
    out = reminder.execute("create", text="do a thing", when="someday")
    assert "couldn't read the time" in out


def test_zulu_iso_is_converted_to_local():
    """A Z-suffixed ISO time is UTC; the stored/fired time must be local wall time."""
    expected = (dt.datetime(2026, 7, 1, 7, 5, tzinfo=dt.timezone.utc)
                .astimezone().replace(tzinfo=None))
    assert reminder._parse_when("2026-07-01T07:05:00Z") == expected


def test_offset_iso_is_converted_to_local():
    expected = (dt.datetime(2026, 7, 1, 7, 5, tzinfo=dt.timezone(dt.timedelta(hours=5)))
                .astimezone().replace(tzinfo=None))
    assert reminder._parse_when("2026-07-01T07:05:00+05:00") == expected


def test_stored_row_is_naive_local(db):
    """due_at rows are string-compared against naive local now in reminders_tick, so a
    stored row must never carry an offset (aware vs naive compares wrong)."""
    reminder.execute("create", text="tz check", when="2026-07-01T07:05:00+02:00")
    row = [r for r in reminders_store.pending() if r["text"] == "tz check"][0]
    assert "+" not in row["due_at"]
    assert dt.datetime.fromisoformat(row["due_at"]).tzinfo is None


def test_next_weekday_means_next_calendar_week():
    """Said on a Monday, 'next Tuesday' is eight days out, not tomorrow; 'Tuesday' is tomorrow.
    The live miss: 'add recycling to the calendar for next Tuesday' on Mon 2026-09-07."""
    monday = dt.datetime(2026, 9, 7, 7, 0)
    assert reminder.parse_when("next tuesday", monday) == dt.datetime(2026, 9, 15, 9, 0)
    assert reminder.parse_when("tuesday", monday) == dt.datetime(2026, 9, 8, 9, 0)
    assert reminder.parse_when("next friday at 3pm", monday) == dt.datetime(2026, 9, 18, 15, 0)
    assert reminder.parse_when("friday", monday) == dt.datetime(2026, 9, 11, 9, 0)
    # From a Saturday, 'next monday' and 'monday' agree: both are the coming Monday.
    saturday = dt.datetime(2026, 9, 12, 7, 0)
    assert reminder.parse_when("next monday", saturday) == reminder.parse_when("monday", saturday) == dt.datetime(2026, 9, 14, 9, 0)


def test_a_reminder_goes_to_its_persons_phone(db, monkeypatch):
    import reminders_tick
    monkeypatch.setenv("REMINDER_NOTIFY_DAWN", "dawn_devices")
    assert reminders_tick.notify_for("dawn") == "dawn_devices"
    assert reminders_tick.notify_for(None) == reminders_tick.NOTIFY
    monkeypatch.delenv("REMINDER_NOTIFY_DAWN")
    assert reminders_tick.notify_for("dawn") == reminders_tick.NOTIFY


def test_person_only_takes_a_short_plain_name(monkeypatch):
    import config
    for raw, want in (("Dawn", "dawn"), (" dawn ", "dawn"), ("", None), ("../x", None), ("a" * 40, None)):
        monkeypatch.setenv("HESTIA_PERSON", raw)
        assert config.person() == want, raw


def test_daypart_with_clock_saves_one_reminder(db, monkeypatch):
    parse = reminder._parse_when
    monkeypatch.setattr(reminder, "_parse_when", lambda phrase: parse(phrase, NOW))
    monkeypatch.setattr(reminders_store, "_wake_phones", lambda person: None)
    out = reminder.execute("create", text="Water plants", when="tomorrow morning at 9:00 am")
    assert out.startswith("Reminder #")
    assert [row["due_at"] for row in reminders_store.pending()] == ["2026-06-29T09:00:00"]
