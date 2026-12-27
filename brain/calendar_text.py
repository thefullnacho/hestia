"""Repeat phrases to RFC 5545 rules and back to plain words. Code, never the model.

"every other Thursday until June" becomes FREQ=WEEKLY;INTERVAL=2;BYDAY=TH;UNTIL=... here, and
describe() says back what the rule means, so the person hears what was understood. A phrase this
does not read returns None and the tool asks; it never guesses a rule.
"""
from __future__ import annotations

import datetime as dt
import re

from dateutil.rrule import rrulestr

DAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
_DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_WD = {}
for _i, _n in enumerate(_DAY_NAMES):
    _n = _n.lower()
    _WD[_n] = _i
    _WD[_n[:3]] = _i
_WD.update({"tues": 1, "thur": 3, "thurs": 3, "weds": 2})
_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "other": 2}
_ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
        "fifth": 5, "5th": 5, "last": -1}
_MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july",
                                       "august", "september", "october", "november", "december"), 1)}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())})
_MONTHS["sept"] = 9
_WDRE = "|".join(sorted(_WD, key=len, reverse=True))
_NUMRE = r"\d+|" + "|".join(_NUM)
_NONE = re.compile(r"^(?:none|no|never|once|one[- ]?off|no repeat|doesn'?t repeat|does not repeat|"
                   r"stop repeating|not repeating|just once)$")


def _n(word: str) -> int:
    return int(word) if word.isdigit() else _NUM[word]


def no_repeat(phrase: str) -> bool:
    return bool(_NONE.match((phrase or "").strip().lower()))


def _until(tail: str, start: dt.datetime, parse_when) -> dt.datetime | None:
    """'June' -> the end of May (until June begins); 'June 5' or 'Friday' -> the end of that day."""
    tail = tail.strip().rstrip(".")
    m = re.fullmatch(r"(?:the end of |end of )?([a-z]+)(?:\s+(\d{4}))?", tail)
    if m and m.group(1) in _MONTHS:
        mon = _MONTHS[m.group(1)]
        year = int(m.group(2)) if m.group(2) else start.year
        if tail.startswith(("the end of", "end of")):
            first_next = dt.datetime(year + (mon == 12), mon % 12 + 1, 1)
            cand = first_next - dt.timedelta(seconds=1)
        else:
            cand = dt.datetime(year, mon, 1) - dt.timedelta(seconds=1)
        if not m.group(2) and cand < start:
            cand = cand.replace(year=cand.year + 1)
        return cand
    d = parse_when(tail, start)
    if d is None:
        return None
    return dt.datetime.combine(d.date(), dt.time(23, 59, 59))


def parse_repeat(phrase: str, start: dt.datetime, parse_when) -> dict | None:
    """A repeat phrase -> {"rrule", "span_days" (for 'N on, M off' blocks, else None)}, or None
    when it is not one this reads. `start` anchors the weekday or day of month a bare 'weekly' or
    'monthly' means; `parse_when` reads an 'until' date (tools.reminder.parse_when)."""
    s = (phrase or "").strip().lower().rstrip(".")
    s = re.sub(r"^(?:repeat(?:s|ing)?|recurring)\s+", "", s)
    s = re.sub(r"\s+", " ", s.replace(",", " ").replace("&", " and "))
    if not s:
        return None
    end: list[tuple[str, str]] = []
    m = re.search(r"\s+(?:until|till|til|through|thru|ending)\s+(.+)$", s)
    if m:
        until = _until(m.group(1), start, parse_when)
        if until is None or until < start:
            return None
        end.append(("UNTIL", until.strftime("%Y%m%dT%H%M%S")))
        s = s[:m.start()].strip()
    m = re.search(rf"\s+(?:for\s+({_NUMRE})\s+(times|occurrences|weeks|months|days)|({_NUMRE})\s+(times|occurrences))$", s)
    if m and not end:
        n, unit = _n(m.group(1) or m.group(3)), m.group(2) or m.group(4)
        if unit in ("times", "occurrences"):
            end.append(("COUNT", str(n)))
        else:
            span = {"days": dt.timedelta(days=n), "weeks": dt.timedelta(weeks=n)}.get(unit)
            until = (start + span) if span else start.replace(year=start.year + (start.month - 1 + n) // 12,
                                                              month=(start.month - 1 + n) % 12 + 1)
            end.append(("UNTIL", (until - dt.timedelta(seconds=1)).strftime("%Y%m%dT%H%M%S")))
        s = s[:m.start()].strip()
    s = re.sub(r"^(?:on|every|each)\s+(?=(?:every|each)\b)", "", s)
    parts = _body(s, start)
    if parts is None:
        return None
    rule, span = parts
    rule = rule + [p for p in end]
    text = ";".join(f"{k}={v}" for k, v in rule)
    try:
        next(iter(rrulestr(text, dtstart=start)), None)
    except (ValueError, TypeError):
        return None
    return {"rrule": text, "span_days": span}


def _body(s: str, start: dt.datetime):
    wd = DAYS[start.weekday()]
    if s in ("daily", "every day", "each day", "everyday", "every single day"):
        return [("FREQ", "DAILY")], None
    if m := re.fullmatch(rf"every ({_NUMRE}) days?", s):
        return [("FREQ", "DAILY"), ("INTERVAL", str(_n(m.group(1))))], None
    if s in ("every other day",):
        return [("FREQ", "DAILY"), ("INTERVAL", "2")], None
    if re.fullmatch(r"(?:on |every |each )?(?:weekdays?|week days|mon(?:day)?\s*(?:-|to|through|thru)\s*fri(?:day)?)", s):
        return [("FREQ", "WEEKLY"), ("BYDAY", "MO,TU,WE,TH,FR")], None
    if re.fullmatch(r"(?:on |every |each )?weekends?", s):
        return [("FREQ", "WEEKLY"), ("BYDAY", "SA,SU")], None
    if s in ("weekly", "every week", "each week", "once a week"):
        return [("FREQ", "WEEKLY"), ("BYDAY", wd)], None
    if s in ("biweekly", "fortnightly", "every other week", "every fortnight", "every two weeks", "every 2 weeks"):
        return [("FREQ", "WEEKLY"), ("INTERVAL", "2"), ("BYDAY", wd)], None
    if m := re.fullmatch(rf"every ({_NUMRE}) weeks", s):
        return [("FREQ", "WEEKLY"), ("INTERVAL", str(_n(m.group(1)))), ("BYDAY", wd)], None
    # every Tuesday / Tuesdays / every other Thursday / on Tuesdays and Thursdays
    m = re.fullmatch(rf"(?:on |every |each )?(other |second |2nd )?((?:(?:{_WDRE})s?(?: and | or | )?)+)", s)
    if m and m.group(2).strip():
        names = re.findall(rf"\b({_WDRE})s?\b", m.group(2))
        if names:
            byday = ",".join(DAYS[i] for i in sorted({_WD[n] for n in names}))
            rule = [("FREQ", "WEEKLY")]
            if m.group(1):
                rule.append(("INTERVAL", "2"))
            return rule + [("BYDAY", byday)], None
    if s in ("monthly", "every month", "each month", "once a month"):
        return [("FREQ", "MONTHLY"), ("BYMONTHDAY", str(start.day))], None
    if s == "every other month":
        return [("FREQ", "MONTHLY"), ("INTERVAL", "2"), ("BYMONTHDAY", str(start.day))], None
    if m := re.fullmatch(rf"every ({_NUMRE}) months", s):
        return [("FREQ", "MONTHLY"), ("INTERVAL", str(_n(m.group(1)))), ("BYMONTHDAY", str(start.day))], None
    # the first Monday of the month / every last Friday / 2nd Tuesday of every month
    ordre = "|".join(_ORD)
    if m := re.fullmatch(rf"(?:on |every |each )?(?:the )?({ordre}) ({_WDRE})(?: of)?(?: (?:the|every|each))?(?: month)?", s):
        return [("FREQ", "MONTHLY"), ("BYDAY", f"{_ORD[m.group(1)]:+d}{DAYS[_WD[m.group(2)]]}")], None
    if s in ("yearly", "annually", "every year", "each year", "once a year"):
        return [("FREQ", "YEARLY")], None
    # a rotation: 2 on 2 off, two days on, two days off, 4 on / 3 off
    if m := re.fullmatch(rf"({_NUMRE})(?: days?)? on(?: and| /| then)? ({_NUMRE})(?: days?)? off", s):
        on, off = _n(m.group(1)), _n(m.group(2))
        if 1 <= on <= 31 and 1 <= off <= 31:
            return [("FREQ", "DAILY"), ("INTERVAL", str(on + off))], on
    return None


def _parts(rule: str) -> dict:
    return {k.upper(): v for k, v in (p.split("=", 1) for p in rule.split(";") if "=" in p)}


def _clock(d: dt.datetime) -> str:
    return d.strftime("%-I:%M%p").lower().replace(":00", "")


def _day_list(byday: str) -> str:
    names = [_DAY_NAMES[DAYS.index(d[-2:])] for d in byday.split(",") if d[-2:] in DAYS]
    if names == list(_DAY_NAMES[:5]):
        return "weekday"
    if names == ["Saturday", "Sunday"]:
        return "Saturday and Sunday"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def describe(rule: str, start: dt.datetime, all_day: bool, span_days: int | None = None) -> str:
    """Plain words for a rule from a start: 'every Tuesday at 3:30pm from Tue Dec 8'."""
    at = "" if all_day else f" at {_clock(start)}"
    frm = f" from {start:%a %b %-d}"
    if not rule:
        return f"on {start:%a %b %-d}{at}"
    p = _parts(rule)
    freq, n = p.get("FREQ", ""), int(p.get("INTERVAL", "1"))
    every = "every" if n == 1 else ("every other" if n == 2 else f"every {n}")
    if span_days and freq == "DAILY":
        text = f"{span_days} day{'s' * (span_days > 1)} on, {n - span_days} off"
    elif freq == "DAILY":
        text = "every day" if n == 1 else ("every other day" if n == 2 else f"every {n} days")
    elif freq == "WEEKLY":
        byday = p.get("BYDAY", DAYS[start.weekday()])
        text = f"{every} {_day_list(byday)}" if n <= 2 else f"every {n} weeks on {_day_list(byday)}"
    elif freq == "MONTHLY" and "BYDAY" in p:
        m = re.fullmatch(r"([+-]?\d)([A-Z]{2})", p["BYDAY"])
        if m:
            o = int(m.group(1))
            ordw = "last" if o == -1 else {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}.get(o, str(o))
            text = f"the {ordw} {_DAY_NAMES[DAYS.index(m.group(2))]} of {every} month"
        else:
            text = f"{every} month"
    elif freq == "MONTHLY":
        day = int(p.get("BYMONTHDAY", start.day))
        sfx = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
        text = f"{every} month on the {day}{sfx}" if n <= 2 else f"every {n} months on the {day}{sfx}"
    elif freq == "YEARLY":
        text = f"{every} year on {start:%b %-d}"
    else:
        text = f"repeating ({rule})"
    tail = ""
    if "UNTIL" in p:
        try:
            until = dt.datetime.strptime(p["UNTIL"].rstrip("Z")[:15].ljust(15, "0") if "T" in p["UNTIL"]
                                         else p["UNTIL"] + "T000000", "%Y%m%dT%H%M%S")
            tail = f" until {until:%a %b %-d}"
        except ValueError:
            tail = ""
    elif "COUNT" in p:
        tail = f", {p['COUNT']} times"
    return f"{text}{at}{frm}{tail}"
