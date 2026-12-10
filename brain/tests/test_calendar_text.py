"""Repeat phrases read by code into RFC 5545 rules, and said back in plain words."""
from __future__ import annotations

import datetime as dt

import pytest

import calendar_text as ct
from tools.reminder import parse_when

TUE = dt.datetime(2026, 12, 8, 15, 30)   # a Tuesday


@pytest.mark.parametrize("phrase, rule, span", [
    ("daily", "FREQ=DAILY", None),
    ("every 3 days", "FREQ=DAILY;INTERVAL=3", None),
    ("weekdays", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", None),
    ("every weekday", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", None),
    ("Mon-Fri", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", None),
    ("weekends", "FREQ=WEEKLY;BYDAY=SA,SU", None),
    ("weekly", "FREQ=WEEKLY;BYDAY=TU", None),
    ("every other week", "FREQ=WEEKLY;INTERVAL=2;BYDAY=TU", None),
    ("every Tuesday", "FREQ=WEEKLY;BYDAY=TU", None),
    ("Tuesdays and Thursdays", "FREQ=WEEKLY;BYDAY=TU,TH", None),
    ("every Mon, Wed & Fri", "FREQ=WEEKLY;BYDAY=MO,WE,FR", None),
    ("every other Thursday", "FREQ=WEEKLY;INTERVAL=2;BYDAY=TH", None),
    ("monthly", "FREQ=MONTHLY;BYMONTHDAY=8", None),
    ("the first Monday of the month", "FREQ=MONTHLY;BYDAY=+1MO", None),
    ("every last Friday", "FREQ=MONTHLY;BYDAY=-1FR", None),
    ("yearly", "FREQ=YEARLY", None),
    ("2 on 2 off", "FREQ=DAILY;INTERVAL=4", 2),
    ("four days on, three days off", "FREQ=DAILY;INTERVAL=7", 4),
    ("every Tuesday until June", "FREQ=WEEKLY;BYDAY=TU;UNTIL=20270531T235959", None),
    ("every Tuesday until Dec 22", "FREQ=WEEKLY;BYDAY=TU;UNTIL=20261222T235959", None),
    ("weekly for 6 weeks", "FREQ=WEEKLY;BYDAY=TU;UNTIL=20270119T152959", None),
    ("every Tuesday 10 times", "FREQ=WEEKLY;BYDAY=TU;COUNT=10", None),
])
def test_phrases_become_rules(phrase, rule, span):
    got = ct.parse_repeat(phrase, TUE, parse_when)
    assert got == {"rrule": rule, "span_days": span}


@pytest.mark.parametrize("phrase", ["whenever", "every blue moon", "on the 3rd", "until", "every Tuesday until yesterday-ish"])
def test_unreadable_phrases_are_none(phrase):
    assert ct.parse_repeat(phrase, TUE, parse_when) is None


@pytest.mark.parametrize("phrase", ["none", "once", "doesn't repeat", "just once"])
def test_no_repeat_words(phrase):
    assert ct.no_repeat(phrase)


@pytest.mark.parametrize("rule, all_day, span, words", [
    ("", False, None, "on Tue Dec 8 at 3:30pm"),
    ("FREQ=WEEKLY;BYDAY=TU", False, None, "every Tuesday at 3:30pm from Tue Dec 8"),
    ("FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", False, None, "every weekday at 3:30pm from Tue Dec 8"),
    ("FREQ=WEEKLY;INTERVAL=2;BYDAY=TH;UNTIL=20270531T235959", False, None,
     "every other Thursday at 3:30pm from Tue Dec 8 until Mon May 31"),
    ("FREQ=MONTHLY;BYDAY=+1MO", True, None, "the first Monday of every month from Tue Dec 8"),
    ("FREQ=MONTHLY;BYMONTHDAY=8", True, None, "every month on the 8th from Tue Dec 8"),
    ("FREQ=DAILY;INTERVAL=4", True, 2, "2 days on, 2 off from Tue Dec 8"),
    ("FREQ=YEARLY;COUNT=3", True, None, "every year on Dec 8 from Tue Dec 8, 3 times"),
])
def test_rules_are_said_back(rule, all_day, span, words):
    assert ct.describe(rule, TUE, all_day, span) == words
