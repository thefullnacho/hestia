"""`calendar` tool: the household calendar, kept in Hestia's own store (calendar_store.py).

"Put Matt's practice on the calendar every Tuesday at 3:30" files a repeating event for Matt.
The model never does date math and never expands a repeat: it passes the person's words
verbatim, `tools.reminder.parse_when` reads the date, calendar_text reads the repeat phrase,
and the reply says back what was understood ("every Tuesday at 3:30pm from Tue Dec 8, for
Matt"). Which event a change means is resolved here, by words, people and dates; more than one
match, or none, returns the candidates and asks. It never guesses.

The model may change the calendar, but never silently and never irreversibly: every write
answers with a receipt naming its change number, `undo` puts it back exactly, and cancelling
is an exception row or an end date, never a delete. Hard deletes happen only by hand in the
app's calendar view (CALENDAR-DESIGN.md).
"""
from __future__ import annotations

import datetime as dt
import re

import calendar_store as store
import calendar_text
import config
from tools.reminder import parse_when, _WEEKDAY_RE, _WEEKDAYS, _clock as _clock_only

DEFAULT_MINUTES = 60
FIND_LIMIT = 8
ASK_LIMIT = 6

SCHEMA = {
    "type": "function",
    "function": {
        "name": "calendar",
        "description": (
            "The household calendar, shared by everyone in the house. Pass the user's date, time and "
            "repeat words VERBATIM; the tool works out every date itself and says back what it "
            "understood, so never calculate or reformat a date, and never ask the user to rephrase "
            "one before trying. 'show': what is on for 'when' ('today', 'this week', 'Saturday'; omit "
            "for the next 7 days), optionally for 'people'. 'find': when is something ('target' = words "
            "from it, e.g. 'dentist', 'the thing at the school'). 'add': 'title' + 'when' ('Tuesday at "
            "3:30pm'), optional 'repeat' ('every Tuesday', 'every other Thursday until June', "
            "'weekdays'), 'people' it is for, 'notes', 'location'; a phrase with no clock time makes an "
            "all-day event. 'change': 'target' (+ 'on' for which date) and what changes ('when', "
            "'title', 'repeat', 'people', 'location', 'notes'); for a repeating event say 'scope': "
            "'this' (one date), 'this_and_later', or 'series'. 'cancel': 'target' + 'on', scope 'this' "
            "(default) or 'this_and_later'. 'undo' reverses this chat's own recent change, or 'change_id'. 'people' "
            "lists who the calendar knows; 'add_person' adds one ('name', 'aliases') ONLY after the "
            "user says yes. 'follow': the speaker (or 'name') also gets alerts for 'people' ('also tell me "
            "about the kids' things'). If the tool answers with a question (which one, who is that), ask the user "
            "exactly that; when they answer, call again with 'event_id' or the narrower words. Use "
            "'reminder' instead for a one-off phone ping or a timer. A rotation (work shifts, A and B weeks, "
            "'2 on 2 off') is added with kind 'schedule'; 'schedules' answers 'is today a new schedule "
            "day?' for 'when' (default today)."),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["show", "find", "add", "change", "cancel", "undo",
                                                      "people", "add_person", "follow", "schedules"]},
                "when": {"type": "string", "description": "show: the range as said ('today', 'this week'). add: the date/time verbatim ('Tuesday at 3:30pm', 'Sept 14'). change: the new date/time verbatim ('4pm', 'Thursday at 5')."},
                "title": {"type": "string", "description": "add: what it is ('Practice'). change: a new title."},
                "target": {"type": "string", "description": "find/change/cancel: words naming the event as said ('Matt's practice', 'dentist')."},
                "on": {"type": "string", "description": "change/cancel: which date, as said ('Tuesday', 'this week', 'Dec 9')."},
                "event_id": {"type": "integer", "description": "change/cancel: an event number the tool showed (#12)."},
                "scope": {"type": "string", "enum": ["this", "this_and_later", "series"]},
                "repeat": {"type": "string", "description": "add/change: the repeat phrase verbatim ('every Tuesday', 'weekdays', '2 on 2 off'); 'none' stops repeating."},
                "people": {"type": "array", "items": {"type": "string"}, "description": "Names as said ('Matt', 'the kids' is not a name). Empty means the whole house."},
                "notes": {"type": "string"},
                "location": {"type": "string"},
                "duration_minutes": {"type": "integer", "description": "add/change: how long a timed event lasts; default 60"},
                "kind": {"type": "string", "enum": ["event", "schedule"], "description": "add: 'schedule' for a named rotation ('Dad's work', 'A week')"},
                "change_id": {"type": "integer", "description": "undo: the change number from a receipt"},
                "name": {"type": "string", "description": "add_person: the person's name"},
                "aliases": {"type": "array", "items": {"type": "string"}, "description": "add_person: nicknames"},
            },
            "required": ["action"],
        },
    },
}

# A phrase that names a clock time (or a duration from now) makes a timed event; anything
# else ('Sept 14', 'Saturday', 'tomorrow') is all-day.
_CLOCK_RE = re.compile(
    r"\d{1,2}:\d{2}|\d{1,2}\s*[ap]\.?m\b|\bat\s+\d|\b(?:morning|noon|midday|afternoon|evening|night|tonight)\b"
    r"|\d+\s*(?:hours?|hrs?|hr|h|minutes?|mins?|min|m)\b|\ban?\s+(?:hour|minute)\b|t\d{2}:", re.I)
_STOP = {"the", "a", "an", "my", "our", "his", "her", "their", "this", "that", "on", "at", "for", "with",
         "of", "to", "is", "was", "in", "and", "thing", "event", "s", "one", "next", "week", "today",
         "tomorrow", "canceled", "cancelled", "moved"}


def _now() -> dt.datetime:
    return dt.datetime.now()


# ---------- ranges ----------

def _date_phrase(phrase: str, now: dt.datetime) -> dt.datetime | None:
    """A phrase naming a day, with no clock time ('today', 'Monday', 'Dec 9'). Read from the start
    of today, so a day is still today's until it ends: 'Monday' said on a Monday afternoon is
    today, not next week (a clock time later today would be too, by the same rule)."""
    s = (phrase or "").strip().lower()
    if s in ("today", "tonight"):
        return dt.datetime.combine(now.date(), dt.time(9))
    if s in ("tomorrow", "tmrw"):
        return dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(9))
    return parse_when(phrase, dt.datetime.combine(now.date(), dt.time()))


def _day(d: dt.date) -> tuple[dt.datetime, dt.datetime]:
    s = dt.datetime.combine(d, dt.time())
    return s, s + dt.timedelta(days=1)


def _range(when: str | None, now: dt.datetime) -> tuple[dt.datetime, dt.datetime, str] | None:
    """A range phrase -> (start, end, label). Only the tool does this arithmetic."""
    s = (when or "").strip().lower()
    s = re.sub(r"^(?:for|on|in)\s+", "", s)
    today = now.date()
    if s in ("", "upcoming", "coming up", "soon", "next 7 days", "next few days", "week ahead"):
        return now, now + dt.timedelta(days=7), "the next 7 days"
    if s == "today":
        return (*_day(today), "today")
    if s in ("tomorrow", "tmrw"):
        return (*_day(today + dt.timedelta(days=1)), "tomorrow")
    if s in ("this week", "week", "the week", "rest of the week"):
        monday_next = today + dt.timedelta(days=7 - today.weekday())
        return dt.datetime.combine(today, dt.time()), dt.datetime.combine(monday_next, dt.time()), "the rest of this week"
    if s == "next week":
        monday_next = today + dt.timedelta(days=7 - today.weekday())
        return dt.datetime.combine(monday_next, dt.time()), dt.datetime.combine(monday_next + dt.timedelta(days=7), dt.time()), "next week"
    if s in ("weekend", "this weekend", "the weekend"):
        sat = today + dt.timedelta(days=(5 - today.weekday()) % 7)
        if today.weekday() == 6:
            sat = today - dt.timedelta(days=1)
        return dt.datetime.combine(sat, dt.time()), dt.datetime.combine(sat + dt.timedelta(days=2), dt.time()), "this weekend"
    if s in ("this month", "month", "the month"):
        first_next = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        return dt.datetime.combine(today, dt.time()), dt.datetime.combine(first_next, dt.time()), "the rest of this month"
    d = _date_phrase(s, now)
    if d is None:
        return None
    return (*_day(d.date()), d.strftime("%A %b %-d"))


# ---------- formatting ----------

def _clock(d: dt.datetime) -> str:
    return store.clock(d)


def _who(people: list[str]) -> str:
    names = [store.display(p) for p in people]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def _line(ev: dict) -> str:
    if ev["all_day"]:
        span = ev["end"].date() - ev["start"].date()
        tail = " (all day)" if span <= dt.timedelta(days=1) else f" (all day, through {(ev['end'] - dt.timedelta(days=1)).strftime('%a %b %-d')})"
        text = ev["summary"] + tail
    else:
        text = f"{ev['summary']} {_clock(ev['start'])}-{_clock(ev['end'])}"
    if ev.get("people"):
        text += f" ({_who(ev['people'])})"
    if ev["location"]:
        text += f" at {ev['location']}"
    if ev.get("moved"):
        text += " [moved]"
    return text


def format_events(evs: list[dict], label: str) -> str:
    if not evs:
        return f"Nothing on the calendar for {label}."
    days: dict[dt.date, list[dict]] = {}
    for ev in evs:
        days.setdefault(ev["start"].date(), []).append(ev)
    lines = [f"Calendar for {label} ({len(evs)} event{'s' if len(evs) != 1 else ''}):"]
    for day in sorted(days):
        lines.append(f"{day.strftime('%a %b %-d')}: " + "; ".join(_line(ev) for ev in days[day]))
    return "\n".join(lines)


def _brief(o: dict) -> str:
    """One occurrence, for a candidate list: '#12 Practice (Matt), Tue Dec 8 at 3:30pm'."""
    who = f" ({_who(o['people'])})" if o["people"] else ""
    when = f"{o['start']:%a %b %-d}" + ("" if o["all_day"] else f" at {_clock(o['start'])}")
    return f"#{o['event_id']} {o['title']}{who}, {when}"


def _repeat_words(ev: dict) -> str:
    start = store.wall(ev["start"])
    span = None
    if ev["kind"] == "schedule" and ev["all_day"]:
        span = (store.wall(ev["end"]) - start).days
    return calendar_text.describe(ev["rrule"], start, ev["all_day"], span)


# ---------- the shape every caller shares (briefing, /today, the app) ----------

def events(start: dt.datetime, end: dt.datetime, person: str | None = None) -> list[dict]:
    """Every occurrence overlapping [start, end), sorted by day, all-day first, then start time.
    Naive house-local datetimes in and out. The old Home Assistant shape, plus people."""
    out = []
    for o in store.occurrences(start, end, person=person):
        out.append({"summary": o["title"], "start": o["start"], "end": o["end"], "all_day": o["all_day"],
                    "location": o["location"], "description": o["notes"],
                    "calendar": ", ".join(store.display(p) for p in o["people"]) or "house",
                    "people": o["people"], "event_id": o["event_id"], "moved": o["moved"],
                    "original_start": o["original_start"], "kind": o["kind"]})
    return out


# ---------- names ----------

def _people(names) -> tuple[list[str] | None, str | None]:
    """Names as said -> roster keys, or (None, the question to ask)."""
    keys = []
    for n in names or []:
        if not (n or "").strip():
            continue
        status, found = store.resolve_person(n)
        if status == "ok":
            keys.append(found[0])
        elif status == "ambiguous":
            opts = " or ".join(f"{store.display(k)} ({k})" for k in found)
            return None, f"Which {n.strip()}: {opts}? A nickname for each would stop me asking."
        else:
            return None, (f"I don't have a {n.strip()} on the calendar yet. Add them? (Say yes and I'll "
                          f"add {n.strip()}; a nickname helps too.)")
    return sorted(set(keys)), None


# ---------- finding the event a request means ----------

def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower().replace("’", "'").replace("'s", "")) if w not in _STOP]


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _split_target(target: str) -> tuple[list[str], list[str], str | None]:
    """Target words -> (content words, people named, a question). A possessive ('Matt's') must be
    a person; a plain word that names exactly one person is taken as one."""
    people, words = [], []
    for raw in re.findall(r"[A-Za-z0-9'’]+", target or ""):
        low = raw.lower().replace("’", "'")
        possessive = low.endswith("'s") or low.endswith("s'")
        w = re.sub(r"'s$|'$", "", low)
        if w in _STOP:
            continue
        status, found = store.resolve_person(w)
        if status == "ok":
            people.append(found[0])
            continue
        if possessive:
            if status == "ambiguous":
                opts = " or ".join(f"{store.display(k)} ({k})" for k in found)
                return [], [], f"Which {raw.rstrip('sS').rstrip(chr(39))}: {opts}?"
            return [], [], f"I don't have a {w.title()} on the calendar, so I can't tell whose that is."
        words.append(w)
    return words, sorted(set(people)), None


def _match(words: list[str], people: list[str]) -> list[dict]:
    """Events whose title, place or notes share the most words with the target. People narrow."""
    scored = []
    for ev in store.events():
        if people and not set(people) <= set(ev["people"]):
            continue
        hay = {_stem(w) for w in re.findall(r"[a-z0-9]+", f"{ev['title']} {ev['location']} {ev['notes']}".lower())}
        score = sum(1 for w in words if _stem(w) in hay)
        if words and score == 0:
            continue
        scored.append((score, ev))
    if not scored:
        return []
    best = max(s for s, _ in scored)
    return [ev for s, ev in scored if s == best]


def _resolve(target, event_id, on, people_names, now, need_occurrence: bool):
    """-> (event, occurrence or None, None) or (None, None, the reply asking which)."""
    if event_id is not None:
        ev = next((e for e in store.events() if e["id"] == int(event_id)), None)
        if ev is None:
            return None, None, f"Nothing on the calendar matches #{event_id}."
        cands = [ev]
    else:
        words, people, ask = _split_target(target or "")
        if ask:
            return None, None, ask
        extra, ask = _people(people_names)
        if ask:
            return None, None, ask
        people = sorted(set(people) | set(extra or []))
        if not words and not people:
            return None, None, "Which event? Tell me some words from it, or whose it is."
        cands = _match(words, people)
        if not cands:
            return None, None, f"Nothing on the calendar matches '{target or ''}'."
    if on:
        rng = _range(on, now)
        if rng is None:
            return None, None, f"I couldn't read '{on}' as a day. Try 'Tuesday', 'this week' or 'Dec 9'."
        lo, hi, label = rng
        occ = [o for ev in cands for o in store.expand(ev, lo, hi)]
        occ.sort(key=lambda o: o["start"])
        if not occ:
            return None, None, f"Nothing on the calendar matches '{target or ''}' for {label}."
        if len({o["event_id"] for o in occ}) == 1 and (len(occ) == 1 or not need_occurrence):
            ev = next(e for e in cands if e["id"] == occ[0]["event_id"])
            return ev, occ[0], None
        return None, None, "Which one? " + "; ".join(_brief(o) for o in occ[:ASK_LIMIT]) + \
            ". Tell me the date, or the number."
    if len(cands) > 1:
        nexts = [(ev, store.next_occurrence(ev, now)) for ev in cands]
        listed = [_brief(o) if o else f"#{ev['id']} {ev['title']} (nothing coming up)" for ev, o in nexts]
        return None, None, "Which one? " + "; ".join(listed[:ASK_LIMIT]) + ". Tell me the date, or the number."
    ev = cands[0]
    if not ev["rrule"]:
        occ = store.expand(ev, store.wall(ev["start"]) - dt.timedelta(days=1), store.wall(ev["end"]) + dt.timedelta(days=400))
        return ev, (occ[0] if occ else None), None
    upcoming = store.expand(ev, now, now + dt.timedelta(days=60))
    upcoming.sort(key=lambda o: o["start"])
    if not need_occurrence:
        return ev, (upcoming[0] if upcoming else None), None
    dates = ", ".join(f"{o['start']:%a %b %-d}" for o in upcoming[:3])
    return None, None, (f"{ev['title']} repeats ({_repeat_words(ev)}). Which date: {dates}? "
                        f"Or say it is every time from a date on.")


# ---------- times for a change ----------

def _new_start(when: str, occ: dict, now: dt.datetime) -> dt.datetime | None:
    """The occurrence's new start from the person's words. A bare clock ('4pm', 'at 5') keeps the
    day; a bare day ('Thursday') keeps the clock; anything else is read whole."""
    s = re.sub(r"^(?:to|at|on)\s+", "", when.strip().lower())
    clk = _clock_only(s)
    if clk is not None:
        return occ["start"].replace(hour=clk[0], minute=clk[1], second=0)
    # A bare weekday ('to Wednesday', 'Thursday at 5') means that day nearest the occurrence,
    # within three days either way, not the next one from today: Tuesday's practice moved to
    # Wednesday is the day after it.
    m = _WEEKDAY_RE.match(re.sub(r"^this\s+", "", s))
    if m and not m.group("next"):
        rest = re.sub(r"^at\s+", "", m.group("rest").strip())
        clk = _clock_only(rest) if rest else (occ["start"].hour, occ["start"].minute)
        if clk is None:
            return None
        shift = (_WEEKDAYS[m.group("day").lower()] - occ["start"].weekday() + 3) % 7 - 3
        day = occ["start"].date() + dt.timedelta(days=shift)
        if occ["all_day"]:
            return dt.datetime.combine(day, dt.time())
        return dt.datetime.combine(day, dt.time(clk[0], clk[1]))
    d = parse_when(when, now) if _CLOCK_RE.search(when) else _date_phrase(when, now)
    if d is None:
        return None
    if occ["all_day"] or not _CLOCK_RE.search(when):
        return dt.datetime.combine(d.date(), occ["start"].time())
    return d


def _ev_zone(ev: dict, d: dt.datetime) -> dt.datetime:
    """A house wall time -> the event's own zone (all-day events float)."""
    return d if ev["all_day"] else store.convert(d, store.house_tz(), ev["tz"])


# ---------- actions ----------

def _show(when, people_names, now):
    rng = _range(when, now)
    if rng is None:
        return (f"I couldn't read '{when}' as a day or range. Try 'today', 'this week', "
                f"'Saturday', or a date like 'September 14'.")
    start, end, label = rng
    keys, ask = _people(people_names)
    if ask:
        return ask
    if keys:
        evs = [e for k in keys for e in events(start, end, person=k)]
        seen, uniq = set(), []
        for e in evs:
            k = (e["event_id"], e["original_start"])
            if k not in seen:
                seen.add(k)
                uniq.append(e)
        uniq.sort(key=lambda e: (e["start"].date(), not e["all_day"], e["start"]))
        return format_events(uniq, f"{_who(keys)}, {label}")
    return format_events(events(start, end), label)


def _find(target, people_names, now):
    words, people, ask = _split_target(target or "")
    if ask:
        return ask
    extra, ask = _people(people_names)
    if ask:
        return ask
    people = sorted(set(people) | set(extra or []))
    if not words and not people:
        return "What should I look for? Give me words from the event, or whose it is."
    found = _match(words, people)
    if not found:
        return f"Nothing on the calendar matches '{target or ''}'."
    lines = []
    for ev in found[:FIND_LIMIT]:
        nxt = store.next_occurrence(ev, now)
        who = f" ({_who(ev['people'])})" if ev["people"] else ""
        where = f" at {ev['location']}" if ev["location"] else ""
        if ev["rrule"]:
            when = _repeat_words(ev) + (f"; next {nxt['start']:%a %b %-d}" if nxt else "; nothing coming up")
        elif nxt:
            when = f"{nxt['start']:%a %b %-d}" + ("" if nxt["all_day"] else f" at {_clock(nxt['start'])}")
        else:
            when = f"was {store.wall(ev['start']):%a %b %-d}"
        lines.append(f"#{ev['id']} {ev['title']}{who}{where}: {when}")
    more = f" (and {len(found) - FIND_LIMIT} more)" if len(found) > FIND_LIMIT else ""
    return "Found on the calendar" + more + ":\n" + "\n".join(lines)


def _add(title, when, repeat, people_names, notes, location, duration_minutes, now, kind=None):
    kind = kind or "event"
    title = (title or "").strip()
    if not title:
        return "Error: 'add' needs a title (what the event is)."
    if not (when or "").strip():
        return "Error: 'add' needs 'when' (the user's date phrase, verbatim)."
    start = parse_when(when, now) if _CLOCK_RE.search(when) else _date_phrase(when, now)
    if start is None:
        return (f"I couldn't read the date '{when}'. Try 'Tuesday at 2pm', 'tomorrow "
                f"morning', or a date like 'September 14'.")
    keys, ask = _people(people_names)
    if ask:
        return ask
    all_day = not _CLOCK_RE.search(when)
    rule, span = "", None
    if (repeat or "").strip() and not calendar_text.no_repeat(repeat):
        parsed = calendar_text.parse_repeat(repeat, start, parse_when)
        if parsed is None:
            return (f"I couldn't read the repeat '{repeat}'. Try 'every Tuesday', 'every other week', "
                    f"'weekdays', 'monthly', 'the first Monday of the month', or '2 on 2 off'.")
        rule, span = parsed["rrule"], parsed["span_days"]
        if span:   # a rotation ('2 on 2 off') is a schedule of all-day blocks
            all_day, kind = True, "schedule"
        first = next(iter(store._rule(rule, start if not all_day else dt.datetime.combine(start.date(), dt.time()))), None)
        if first is None:
            return f"The repeat '{repeat}' has no dates from {start:%a %b %-d} on."
        start = first if all_day else first.replace(hour=start.hour, minute=start.minute)
    if all_day:
        start = dt.datetime.combine(start.date(), dt.time())
        end = start + dt.timedelta(days=span or 1)
    else:
        minutes = duration_minutes if duration_minutes and duration_minutes > 0 else DEFAULT_MINUTES
        end = start + dt.timedelta(minutes=minutes)
    res = store.add(title, start, end, all_day=all_day, rrule=rule, people=keys, notes=notes or "",
                    location=location or "", kind=kind)
    words = calendar_text.describe(rule, start, all_day, span)
    if not all_day:
        words += f" ({int((end - start).total_seconds() // 60)} min)"
    msg = f"Added to the calendar: {title}, {words}"
    if keys:
        msg += f", for {_who(keys)}"
    msg += f". Change #{res['change']}; say undo #{res['change']} to take it back."
    others = [e for e in events(*_day(start.date())) if e["event_id"] != res["id"]]
    if others:
        msg += " Also that day: " + "; ".join(_line(e) for e in others) + "."
    return msg


def _change(target, event_id, on, scope, when, title, repeat, people_names, notes, location,
            duration_minutes, now):
    ev, occ, ask = _resolve(target, event_id, on, None, now, need_occurrence=True)
    if ask:
        return ask
    if occ is None:
        return f"{ev['title']} has nothing coming up to change."
    fields = {k: v for k, v in (("title", title), ("notes", notes), ("location", location)) if v is not None}
    people = None
    if people_names is not None:
        people, ask = _people(people_names)
        if ask:
            return ask
    new_start = None
    if (when or "").strip():
        new_start = _new_start(when, occ, now)
        if new_start is None:
            return f"I couldn't read the new time '{when}'. Try '4pm', 'Thursday at 5', or 'Dec 9'."
    new_end = None
    if new_start is not None or duration_minutes:
        base = new_start or occ["start"]
        if occ["all_day"]:
            new_end = base + (occ["end"] - occ["start"])
        else:
            mins = duration_minutes if duration_minutes and duration_minutes > 0 else \
                int((occ["end"] - occ["start"]).total_seconds() // 60)
            new_end = base + dt.timedelta(minutes=mins)
        new_start = base
    if repeat is not None and repeat.strip():
        if calendar_text.no_repeat(repeat):
            fields["rrule"] = ""
        else:
            parsed = calendar_text.parse_repeat(repeat, new_start or occ["start"], parse_when)
            if parsed is None:
                return f"I couldn't read the repeat '{repeat}'. Try 'every Tuesday' or 'weekdays'."
            fields["rrule"] = parsed["rrule"]
    if not fields and people is None and new_start is None:
        return "What should change? Tell me the new time, title, place, notes, people or repeat."
    orig = store.wall(occ["original_start"])
    label = f"{occ['start']:%a %b %-d}"
    if not ev["rrule"]:
        scope = "series"
    if scope is None:
        return (f"{ev['title']} repeats ({_repeat_words(ev)}). Change just {label}, {label} and every "
                f"later one, or every time?")
    try:
        if scope == "this":
            if fields or people is not None:
                return ("Only the time of one date can change on its own. For a new title, place, notes, "
                        "people or repeat, change it from this date on, or every time.")
            res = store.move_occurrence(ev["id"], orig, _ev_zone(ev, new_start), _ev_zone(ev, new_end))
            return (f"Changed {ev['title']} on {label} to {_when_words(new_start, occ['all_day'])}; the other "
                    f"dates stay. Change #{res['change']}; say undo #{res['change']} to take it back.")
        start_arg = end_arg = None
        if scope == "this_and_later":
            if new_start is not None:
                start_arg, end_arg = _ev_zone(ev, new_start), _ev_zone(ev, new_end)
            res = store.change_from(ev["id"], orig, start=start_arg, end=end_arg, people=people, **fields)
            what = f"from {label} on"
        else:
            if new_start is not None:
                delta = new_start - occ["start"]
                first = store.wall(ev["start"])
                start_arg = first + delta
                end_arg = start_arg + (new_end - new_start)
            res = store.change_series(ev["id"], start=start_arg, end=end_arg, people=people, **fields)
            what = "every time" if ev["rrule"] else f"({label})"
    except (ValueError, LookupError) as e:
        return f"Error: {e}"
    now_ev = store.get(res["ids"][-1])
    desc = _repeat_words(now_ev) if now_ev["rrule"] else _when_words(store.wall(now_ev["start"]), now_ev["all_day"])
    who = f", for {_who(now_ev['people'])}" if now_ev["people"] else ""
    return (f"Changed {ev['title']} {what}: now {now_ev['title']}, {desc}{who}. "
            f"Change #{res['change']}; say undo #{res['change']} to take it back.")


def _when_words(d: dt.datetime, all_day: bool) -> str:
    return f"{d:%a %b %-d}" + ("" if all_day else f" at {_clock(d)}")


def _cancel(target, event_id, on, scope, now):
    scope = scope or "this"
    ev, occ, ask = _resolve(target, event_id, on, None, now, need_occurrence=scope != "series")
    if ask:
        return ask
    try:
        if scope == "series" or (not ev["rrule"] and occ is None):
            res = store.end_series(ev["id"], store.wall(ev["start"]))
            return f"Cancelled {ev['title']}, every time. Change #{res['change']}; say undo #{res['change']} to take it back."
        if occ is None:
            return f"{ev['title']} has nothing coming up to cancel."
        orig = store.wall(occ["original_start"])
        label = f"{occ['start']:%a %b %-d}"
        if scope == "this_and_later":
            res = store.end_series(ev["id"], orig)
            return (f"Cancelled {ev['title']} from {label} on; the earlier dates stay. "
                    f"Change #{res['change']}; say undo #{res['change']} to take it back.")
        res = store.cancel_occurrence(ev["id"], orig)
    except (ValueError, LookupError) as e:
        return f"Error: {e}"
    rest = " The other dates stay." if ev["rrule"] else ""
    return (f"Cancelled {ev['title']} on {_when_words(occ['start'], occ['all_day'])}.{rest} "
            f"Change #{res['change']}; say undo #{res['change']} to take it back.")


def _schedules(when, now):
    """'Is today a new schedule day?' as a lookup: which named schedules start a block that day."""
    rng = _range(when or "today", now)
    if rng is None:
        return f"I couldn't read '{when}' as a day. Try 'today', 'tomorrow' or 'Monday'."
    day = rng[0].date()
    label = "today" if day == now.date() else ("tomorrow" if day == now.date() + dt.timedelta(days=1)
                                                else f"{day:%a %b %-d}")
    starting, others = store.schedule_starts(day)
    if not starting and not others:
        return "No schedules on the calendar. Add one with kind 'schedule', like Dad's work, 2 on 2 off."

    def name(ev_or_occ):
        who = f" ({_who(ev_or_occ['people'])})" if ev_or_occ["people"] else ""
        return f"{ev_or_occ['title']}{who}"
    if starting:
        msg = f"Yes, {label} is a new schedule day for: " + "; ".join(
            name(o) + ("" if o["all_day"] else f" at {_clock(o['start'])}") for o in starting) + "."
    else:
        msg = f"No, {label} is not a new schedule day."
    if others:
        msg += " Next: " + "; ".join(
            name(x["event"]) + (f" on {x['next']['start']:%a %b %-d}" if x["next"] else " (nothing coming up)")
            for x in others) + "."
    return msg


UNDO_WINDOW = dt.timedelta(minutes=30)


def _undo(change_id):
    if change_id is None:
        # A bare "undo" takes back only this window's own change from the last half hour, never
        # one made in the app, by an import or by someone else; anything older needs its number.
        # Only a window that names its person (HESTIA_PERSON) knows whose change is whose: the
        # household chat is every phone and the kitchen mic as one "household", so there a bare
        # undo could take back another person's change, and it asks for the number instead.
        me = config.person()
        last = store.last_change(me, since=dt.datetime.now() - UNDO_WINDOW) if me else None
        if last is None:
            recent = [r for r in store.history(5) if not r.get("undone_at") and r["action"] != "undo"]
            if not recent:
                return "Couldn't undo: there is no calendar change to undo."
            lead = ("Which change? Nothing changed here in the last half hour." if me else
                    "Which change? Everyone in the house shares this chat, so tell me the number.")
            return (lead + " Recent changes: " + "; ".join(
                f"#{r['id']} {r['summary']} (by {r['who']})" for r in recent) + ". Say undo with the number.")
        change_id = last["id"]
    try:
        res = store.undo(int(change_id))
    except (ValueError, LookupError) as e:
        return f"Couldn't undo: {e}"
    return f"Undid change #{res['undid']} ({res['summary']}). Change #{res['change']}."


def _roster():
    rows = store.roster()
    if not rows:
        return "The calendar knows no one by name yet; events with no people belong to the whole house."
    lines = []
    for r in rows:
        extra = []
        if r["aliases"]:
            extra.append("also " + ", ".join(r["aliases"]))
        if r["phone"]:
            extra.append("has a phone")
        if r["follows"]:
            extra.append("hears about " + ", ".join(store.display(f) for f in r["follows"]))
        lines.append(f"{r['display']} ({r['person']})" + (f": {'; '.join(extra)}" if extra else ""))
    return "People on the calendar:\n" + "\n".join(lines)


def _follow(name, people_names):
    who_name = (name or "").strip() or config.person()
    if not who_name:
        return "Who should hear about them? Tell me their name."
    who, ask = _people([who_name])
    if ask:
        return ask
    keys, ask = _people(people_names)
    if ask:
        return ask
    keys = [k for k in (keys or []) if k != who[0]]
    if not keys:
        return "Whose events should they hear about? Name the people."
    for k in keys:
        store.follow(who[0], k)
    return (f"Following: {store.display(who[0])} now also gets the alerts for {_who(keys)}'s events "
            f"on their phone.")


def _add_person(name, aliases):
    try:
        row = store.add_person(name or "", aliases or [])
    except ValueError as e:
        return f"Error: {e}"
    return f"Added person {row['display']} to the calendar ({row['person']})."


def execute(action: str, when: str | None = None, title: str | None = None, target: str | None = None,
            on: str | None = None, event_id: int | None = None, scope: str | None = None,
            repeat: str | None = None, people: list[str] | None = None, notes: str | None = None,
            location: str | None = None, duration_minutes: int | None = None,
            change_id: int | None = None, name: str | None = None, aliases: list[str] | None = None,
            kind: str | None = None) -> str:
    now = _now()
    if action == "show":
        return _show(when, people, now)
    if action == "find":
        return _find(target or title, people, now)
    if action == "add":
        return _add(title, when, repeat, people, notes, location, duration_minutes, now, kind)
    if action == "change":
        return _change(target, event_id, on, scope, when, title, repeat, people, notes, location,
                       duration_minutes, now)
    if action == "cancel":
        return _cancel(target, event_id, on, scope, now)
    if action == "undo":
        return _undo(change_id)
    if action == "schedules":
        return _schedules(when, now)
    if action == "people":
        return _roster()
    if action == "follow":
        return _follow(name, people)
    if action == "add_person":
        return _add_person(name, aliases)
    return f"Error: unknown action '{action}'."

