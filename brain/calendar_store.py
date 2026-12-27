"""The household calendar: events, the people they belong to, one-off changes, alerts, history.

CALENDAR-DESIGN.md has the plan. Code owns every date (invariant 1): a start is stored as LOCAL
WALL TIME plus a time zone name, so a weekly 3:30 practice stays at 3:30 on both sides of a
daylight saving change, and repeats are RFC 5545 rules expanded on read with dateutil, inside
the asked range. Nothing pre-computes occurrences, so editing a series never leaves stale copies.

A cancelled or moved occurrence is a row in cal_exceptions, keyed by the occurrence's original
start; nothing the model can reach deletes an event (delete_event is the app's, by hand). Every
change writes cal_history with who made it and the full before and after state of each event it
touched, which is the undo: restoring the before state is exact because it is a copy, not an
inverse.

Times in and out of this module are naive datetimes on the HOUSE's wall clock (house_tz(), the
box's own zone unless HESTIA_TZ says otherwise). An event imported with another zone keeps it and
is converted on read. All-day events are dates and float: they are never converted.

The tables live in hestia.db beside the other stores and share records_store._conn() (its
permissions and WAL), as reminders_store does.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrulestr

import config
import records_store as store

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cal_events (
  id INTEGER PRIMARY KEY,
  uid TEXT NOT NULL UNIQUE,          -- stable: the import's UID, and the feed's
  kind TEXT NOT NULL DEFAULT 'event', -- event | schedule (a named rotation)
  title TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  start TEXT NOT NULL,               -- local wall time 'YYYY-MM-DDTHH:MM:SS', or a date when all_day
  end TEXT NOT NULL,                 -- the same; an all-day end is the day after the last day
  tz TEXT NOT NULL,                  -- IANA zone the wall times are in
  all_day INTEGER NOT NULL DEFAULT 0,
  rrule TEXT NOT NULL DEFAULT '',    -- RFC 5545 RRULE value, empty for a one-off
  status TEXT NOT NULL DEFAULT 'active', -- active | ended
  source TEXT NOT NULL DEFAULT 'hestia', -- hestia | ics | ha
  created_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cal_people (
  event_id INTEGER NOT NULL,
  person TEXT NOT NULL,              -- a roster key; no rows = the whole house
  PRIMARY KEY (event_id, person)
);
CREATE TABLE IF NOT EXISTS cal_exceptions (
  event_id INTEGER NOT NULL,
  original_start TEXT NOT NULL,      -- the occurrence's start as the rule makes it
  kind TEXT NOT NULL,                -- cancel | move
  start TEXT,                        -- for a move
  end TEXT,
  note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (event_id, original_start)
);
CREATE TABLE IF NOT EXISTS cal_alerts (
  event_id INTEGER NOT NULL,
  minutes INTEGER NOT NULL,          -- before the start; for all-day, before midnight (-480 = 8am)
  PRIMARY KEY (event_id, minutes)
);
CREATE TABLE IF NOT EXISTS cal_history (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  who TEXT NOT NULL,
  action TEXT NOT NULL,
  summary TEXT NOT NULL,
  before TEXT NOT NULL,              -- {event_id: full state or null}
  after TEXT NOT NULL,
  undone_at TEXT,
  undone_by TEXT
);
CREATE TABLE IF NOT EXISTS cal_roster (
  person TEXT PRIMARY KEY,           -- short lowercase key, as phone ties and HESTIA_PERSON spell it
  display TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cal_aliases (
  alias TEXT NOT NULL,               -- lowercase; NOT unique: two Matts share 'matt' and it asks
  person TEXT NOT NULL,
  PRIMARY KEY (alias, person)
);
CREATE TABLE IF NOT EXISTS cal_follows (
  person TEXT NOT NULL,              -- who also hears about
  follows TEXT NOT NULL,             -- this person's events
  PRIMARY KEY (person, follows)
);
CREATE INDEX IF NOT EXISTS idx_cal_events_start ON cal_events(start);
"""

TIMED_ALERT = 60          # minutes before a timed event
ALL_DAY_ALERT = -8 * 60   # all-day: 8am that day, so the alert never names a clock time
EVENT_KINDS = ("event", "schedule")
_ready: set[str] = set()


def _conn():
    c = store._conn()
    key = str(store.DB_PATH)
    if key not in _ready:
        c.executescript(_SCHEMA)
        _ready.add(key)
    return c


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _who(who: str | None) -> str:
    return who or config.person() or "household"


# ---------- time ----------

def house_tz() -> str:
    """The house's zone: HESTIA_TZ, else TZ, else the box's own (/etc/localtime as a link, or
    /etc/timezone), else UTC. The phone sync and the briefing read Python's local clock, which
    honours TZ, so this must too or alerts land hours off."""
    for var in ("HESTIA_TZ", "TZ"):
        name = os.environ.get(var, "").strip().lstrip(":")
        if name.startswith("/") and "zoneinfo/" in name:
            name = name.split("zoneinfo/", 1)[1]
        if name and valid_tz(name):
            return name
    try:
        target = os.path.realpath("/etc/localtime")
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    try:
        name = Path("/etc/timezone").read_text().strip()
        if name and valid_tz(name):
            return name
    except OSError:
        pass
    return "UTC"


def valid_tz(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


def wall(s: str) -> dt.datetime:
    """A stored wall time (or date) as a naive datetime."""
    return dt.datetime.fromisoformat(s) if "T" in s else dt.datetime.combine(dt.date.fromisoformat(s), dt.time())


def _stamp(d: dt.datetime, all_day: bool = False) -> str:
    return d.date().isoformat() if all_day else d.replace(microsecond=0).isoformat(timespec="seconds")


def _key(d: dt.datetime) -> str:
    """An occurrence key: always the full wall time, all-day included (midnight)."""
    return d.replace(microsecond=0).isoformat(timespec="seconds")


def convert(d: dt.datetime, src: str, dst: str) -> dt.datetime:
    """Naive wall time in zone `src` -> naive wall time in zone `dst`."""
    if src == dst:
        return d
    return d.replace(tzinfo=ZoneInfo(src)).astimezone(ZoneInfo(dst)).replace(tzinfo=None)


def aware(d: dt.datetime, tz: str | None = None) -> dt.datetime:
    """A naive house wall time as an aware instant. fold=0 picks the first of a repeated hour."""
    return d.replace(tzinfo=ZoneInfo(tz or house_tz()))


# ---------- repeat rules ----------

def _rule_parts(rule: str) -> list[tuple[str, str]]:
    rule = rule.strip()
    if rule.upper().startswith("RRULE:"):
        rule = rule[6:]
    return [tuple(p.split("=", 1)) for p in rule.split(";") if "=" in p]


def _rule_join(parts: list[tuple[str, str]]) -> str:
    return ";".join(f"{k}={v}" for k, v in parts)


def check_rule(rule: str, start: dt.datetime) -> str | None:
    """None if dateutil can expand this rule from this start, else why not."""
    if not rule:
        return None
    try:
        r = rrulestr(rule, dtstart=start)
        next(iter(r), None)
    except (ValueError, TypeError, KeyError, OverflowError) as e:
        return f"{type(e).__name__}: {e}"
    return None


def _rule(rule: str, start: dt.datetime):
    return rrulestr(rule, dtstart=start)


def _fits(rule: str, start: dt.datetime, title: str) -> None:
    """A series moved to a new day must still have that day as a date, or the moved date would
    drop out. A rule tied to a set day of the month ('the first Monday', 'the 7th') refuses a day
    move: only its time can change, or it takes a new repeat."""
    if rule and next(iter(_rule(rule, start)), None) != start:
        raise ValueError(f"{title} repeats on a set day, and {start:%a %b %-d} isn't one of its dates. "
                         f"Change its time only, or give it a new repeat.")


def with_until(rule: str, until: dt.datetime) -> str:
    """The rule ended at `until` (a naive wall time, inclusive). COUNT gives way to UNTIL."""
    parts = [(k, v) for k, v in _rule_parts(rule) if k.upper() not in ("UNTIL", "COUNT")]
    parts.append(("UNTIL", until.strftime("%Y%m%dT%H%M%S")))
    return _rule_join(parts)


def _count_left(rule: str, start: dt.datetime, from_: dt.datetime) -> str:
    """For a split at `from_`: the same rule, with COUNT cut to the occurrences still left."""
    parts = _rule_parts(rule)
    count = next((v for k, v in parts if k.upper() == "COUNT"), None)
    if count is None:
        return _rule_join(parts)
    before = sum(1 for o in _rule(rule, start) if o < from_)
    return _rule_join([(k, str(max(1, int(v) - before)) if k.upper() == "COUNT" else v) for k, v in parts])


def _shift_until(rule: str, delta: dt.timedelta) -> str:
    """A series moved by `delta` keeps its end in step, so a series that was split, then moved
    earlier, does not grow a date back on the split day."""
    def repl(m):
        raw = m.group(1)
        until = dt.datetime.strptime(raw if "T" in raw else raw + "T235959", "%Y%m%dT%H%M%S")
        return f"UNTIL={until + delta:%Y%m%dT%H%M%S}"
    return re.sub(r"UNTIL=(\d{8}(?:T\d{6})?)(?=;|$)", repl, rule)


def _reweekday(rule: str, old: dt.datetime, new: dt.datetime) -> str:
    """A rule on weekdays follows its start to new days: every BYDAY entry shifts by the same
    number of days (Mon and Wed, moved a day later, become Tue and Thu), so the series keeps its
    shape and its re-keyed exceptions still land on dates it has."""
    days = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
    parts = _rule_parts(rule)
    byday = next((v for k, v in parts if k.upper() == "BYDAY"), None)
    shift = (new.date() - old.date()).days % 7
    if byday is None or shift == 0:
        return rule
    entries = [re.fullmatch(r"([+-]?\d*)([A-Z]{2})", e.strip().upper()) for e in byday.split(",")]
    if any(m is None or m.group(2) not in days for m in entries) or days[old.weekday()] not in {m.group(2) for m in entries}:
        return rule
    if any(m.group(1) for m in entries):   # 'the first Monday' moved a day is not 'the first Tuesday'
        return rule
    moved = ",".join(m.group(1) + days[(days.index(m.group(2)) + shift) % 7] for m in entries)
    return _rule_join([(k, moved if k.upper() == "BYDAY" else v) for k, v in parts])


# ---------- the roster ----------

def valid_key(person: str) -> bool:
    return bool(person) and person.isascii() and person.replace("_", "").isalnum() \
        and person == person.lower() and len(person) <= 32


def _tied_people() -> set[str]:
    try:
        import phone
        return set(phone._people().values())
    except Exception:  # noqa: BLE001 - an unreadable ties file only hides phone people from names
        return set()


def roster() -> list[dict]:
    """Everyone the calendar knows: people added here, plus anyone a phone is tied to."""
    with _conn() as c:
        rows = {r["person"]: {"person": r["person"], "display": r["display"], "aliases": []}
                for r in c.execute("SELECT person, display FROM cal_roster")}
        for r in c.execute("SELECT alias, person FROM cal_aliases ORDER BY alias"):
            if r["person"] in rows:
                rows[r["person"]]["aliases"].append(r["alias"])
        follows = {}
        for r in c.execute("SELECT person, follows FROM cal_follows ORDER BY follows"):
            follows.setdefault(r["person"], []).append(r["follows"])
    for p in _tied_people():
        rows.setdefault(p, {"person": p, "display": p.replace("_", " ").title(), "aliases": []})
    tied = _tied_people()
    for p, row in rows.items():
        row["phone"] = p in tied
        row["follows"] = follows.get(p, [])
    return sorted(rows.values(), key=lambda r: r["display"].lower())


def display(person: str) -> str:
    with _conn() as c:
        row = c.execute("SELECT display FROM cal_roster WHERE person=?", (person,)).fetchone()
    return row["display"] if row else person.replace("_", " ").title()


def _norm_name(name: str) -> str:
    n = (name or "").strip().lower()
    n = re.sub(r"(?:'s|’s|s')$", "", n).strip()
    return re.sub(r"\s+", " ", n)


def resolve_person(name: str) -> tuple[str, list[str]]:
    """A name as said -> ('ok', [key]), ('ambiguous', [keys]) or ('unknown', [])."""
    n = _norm_name(name)
    if not n:
        return "unknown", []
    found = set()
    for row in roster():
        disp = row["display"].lower()
        if n in (row["person"], disp, disp.split(" ")[0]) or n in row["aliases"]:
            found.add(row["person"])
    if len(found) == 1:
        return "ok", sorted(found)
    return ("ambiguous", sorted(found)) if found else ("unknown", [])


def _key_for(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9_]+", "_", name.strip().lower()).strip("_")[:28] or "person"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def add_person(name: str, aliases: list[str] | tuple = (), key: str | None = None) -> dict:
    """Add someone to the roster. `key` ties them to a phone's person name when given; otherwise
    one is made from the name. A first name already held by someone else becomes an alias the
    two share, so 'Matt' asks which until a nickname tells them apart."""
    name = (name or "").strip()
    if not name or len(name) > 60:
        raise ValueError("A person needs a name of up to 60 characters.")
    with _conn() as c:
        taken = {r["person"] for r in c.execute("SELECT person FROM cal_roster")}
        if key is not None:
            if not valid_key(key):
                raise ValueError("A person key is a short lowercase name: letters, digits and _.")
            if key in taken:
                raise ValueError(f"{key} is already on the calendar.")
        else:
            key = _key_for(name, taken | _tied_people())
        c.execute("INSERT INTO cal_roster(person, display, created_at) VALUES(?,?,?)", (key, name, _now()))
        for a in {_norm_name(a) for a in [name.split(" ")[0], *aliases] if _norm_name(a)}:
            c.execute("INSERT OR IGNORE INTO cal_aliases(alias, person) VALUES(?,?)", (a, key))
    return {"person": key, "display": name}


def add_alias(person: str, alias: str) -> None:
    a = _norm_name(alias)
    if not a:
        raise ValueError("An alias needs some letters.")
    with _conn() as c:
        if not c.execute("SELECT 1 FROM cal_roster WHERE person=?", (person,)).fetchone():
            if person not in _tied_people():
                raise LookupError(f"No one called {person} on the calendar.")
            c.execute("INSERT INTO cal_roster(person, display, created_at) VALUES(?,?,?)",
                      (person, person.replace("_", " ").title(), _now()))
        c.execute("INSERT OR IGNORE INTO cal_aliases(alias, person) VALUES(?,?)", (a, person))


def follow(person: str, follows: str, on: bool = True) -> None:
    """`person` also hears about `follows`'s events on their own phone (or stops)."""
    with _conn() as c:
        if on:
            c.execute("INSERT OR IGNORE INTO cal_follows(person, follows) VALUES(?,?)", (person, follows))
        else:
            c.execute("DELETE FROM cal_follows WHERE person=? AND follows=?", (person, follows))


def followers(of: str) -> set[str]:
    with _conn() as c:
        return {r["person"] for r in c.execute("SELECT person FROM cal_follows WHERE follows=?", (of,))}


# ---------- state snapshots (the undo) ----------

def _snapshot(c, eid: int) -> dict | None:
    row = c.execute("SELECT * FROM cal_events WHERE id=?", (eid,)).fetchone()
    if row is None:
        return None
    return {
        "event": dict(row),
        "people": [r["person"] for r in c.execute(
            "SELECT person FROM cal_people WHERE event_id=? ORDER BY person", (eid,))],
        "exceptions": [dict(r) for r in c.execute(
            "SELECT original_start, kind, start, end, note FROM cal_exceptions WHERE event_id=? "
            "ORDER BY original_start", (eid,))],
        "alerts": [r["minutes"] for r in c.execute(
            "SELECT minutes FROM cal_alerts WHERE event_id=? ORDER BY minutes", (eid,))],
    }


def _restore(c, eid: int, snap: dict | None) -> None:
    for table, col in (("cal_events", "id"), ("cal_people", "event_id"),
                       ("cal_exceptions", "event_id"), ("cal_alerts", "event_id")):
        c.execute(f"DELETE FROM {table} WHERE {col}=?", (eid,))
    if snap is None:
        return
    ev = snap["event"]
    cols = list(ev)
    c.execute(f"INSERT INTO cal_events({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
              [ev[k] for k in cols])
    for p in snap["people"]:
        c.execute("INSERT INTO cal_people(event_id, person) VALUES(?,?)", (eid, p))
    for x in snap["exceptions"]:
        c.execute("INSERT INTO cal_exceptions(event_id, original_start, kind, start, end, note) "
                  "VALUES(?,?,?,?,?,?)", (eid, x["original_start"], x["kind"], x["start"], x["end"], x["note"]))
    for m in snap["alerts"]:
        c.execute("INSERT INTO cal_alerts(event_id, minutes) VALUES(?,?)", (eid, m))


def _recipients(snaps) -> set[str] | None:
    """Whose phones a change touches: None means every phone (a whole-house event)."""
    people: set[str] = set()
    for s in snaps:
        if s is None:
            continue
        if not s["people"]:
            return None
        people.update(s["people"])
    return people


def _change(who: str | None, action: str, summary: str, ids: list[int], fn) -> dict:
    """Run `fn(c)` in one transaction with history. `fn` may return more event ids it created
    (a split). Returns {"change": history id, "ids": every event id touched}."""
    who = _who(who)
    with _conn() as c:
        before = {i: _snapshot(c, i) for i in ids}
        created = fn(c) or []
        touched = [*ids, *[i for i in created if i not in ids]]
        for i in created:
            before.setdefault(i, None)
        after = {i: _snapshot(c, i) for i in touched}
        cur = c.execute("INSERT INTO cal_history(at, who, action, summary, before, after) VALUES(?,?,?,?,?,?)",
                        (_now(), who, action, summary, json.dumps(before), json.dumps(after)))
        hid = cur.lastrowid
    _wake(_recipients([*before.values(), *after.values()]))
    return {"change": hid, "ids": touched}


def _wake(people: set[str] | None) -> None:
    """A change from any window: wake the closed apps that sync these alerts with the
    content-free ping (push.py), as reminders_store does. Nothing about the event leaves."""
    try:
        import phone
        import push
        if not push.active():
            return
        if people is None:
            only = set(phone._devices())
        else:
            only = set()
            for p in people:
                only |= alert_devices([p])
        push.notify_later("reminder", every_device=True, only=only)
    except Exception as e:  # noqa: BLE001 - the change is written; a missed ping must not undo it
        print(f"[calendar] push failed: {type(e).__name__}", flush=True)


def alert_devices(people: list[str]) -> set[str]:
    """The phones an event's alerts go to: each person's own (devices_for, which falls back to an
    untied phone for someone with no phone), plus phones of anyone following them. No people
    means the whole house: every phone."""
    import phone
    if not people:
        return set(phone._devices())
    ties = phone._people()
    out: set[str] = set()
    for p in people:
        out |= phone.devices_for(p)
        for f in followers(p):
            out |= {d for d, q in ties.items() if q == f}
    return out


# ---------- writes ----------

def add(title: str, start: dt.datetime, end: dt.datetime, *, all_day: bool = False, rrule: str = "",
        people: list[str] | tuple = (), notes: str = "", location: str = "", kind: str = "event",
        tz: str | None = None, alerts: list[int] | None = None, uid: str | None = None,
        who: str | None = None, source: str = "hestia", exceptions: list[dict] | None = None) -> dict:
    """File an event. Times are naive wall times in `tz` (the house's by default). `exceptions`
    (an import's cancelled and moved dates: {"original_start", "kind", "start", "end"} as wall
    times in `tz`) land in the same transaction. Returns {"id", "change"}."""
    title = (title or "").strip()
    if not title:
        raise ValueError("An event needs a title.")
    if kind not in EVENT_KINDS:
        raise ValueError(f"kind is one of {EVENT_KINDS}")
    tz = tz or house_tz()
    if not valid_tz(tz):
        raise ValueError(f"Unknown time zone {tz}.")
    if all_day:
        start = dt.datetime.combine(start.date(), dt.time())
        end = dt.datetime.combine(max(end.date(), start.date() + dt.timedelta(days=1)), dt.time())
    elif end <= start:
        raise ValueError("An event must end after it starts.")
    if (why := check_rule(rrule, start)):
        raise ValueError(f"Unreadable repeat rule: {why}")
    if alerts is None:
        alerts = [ALL_DAY_ALERT if all_day else TIMED_ALERT]
    who_ = _who(who)
    out = {}

    def fn(c):
        now = _now()
        cur = c.execute(
            "INSERT INTO cal_events(uid, kind, title, notes, location, start, end, tz, all_day, rrule, "
            "status, source, created_by, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (uid or f"{uuid.uuid4().hex}@hestia", kind, title, (notes or "").strip(), (location or "").strip(),
             _stamp(start, all_day), _stamp(end, all_day), tz, 1 if all_day else 0, rrule or "",
             "active", source, who_, now, now))
        eid = cur.lastrowid
        for p in sorted(set(people)):
            c.execute("INSERT INTO cal_people(event_id, person) VALUES(?,?)", (eid, p))
        for m in sorted(set(alerts)):
            c.execute("INSERT INTO cal_alerts(event_id, minutes) VALUES(?,?)", (eid, int(m)))
        for x in exceptions or []:
            moved = x["kind"] == "move"
            c.execute("INSERT OR REPLACE INTO cal_exceptions(event_id, original_start, kind, start, end, note) "
                      "VALUES(?,?,?,?,?,?)", (eid, _key(x["original_start"]), x["kind"],
                                              _stamp(x["start"], all_day) if moved else None,
                                              _stamp(x["end"], all_day) if moved else None, x.get("note", "")))
        out["id"] = eid
        return [eid]
    res = _change(who, "import" if source != "hestia" else "add", f"added {title}", [], fn)
    return {"id": out["id"], "change": res["change"]}


def get(eid: int) -> dict | None:
    with _conn() as c:
        snap = _snapshot(c, eid)
    if snap is None:
        return None
    ev = snap["event"]
    return {**ev, "all_day": bool(ev["all_day"]), "people": snap["people"],
            "exceptions": snap["exceptions"], "alerts": snap["alerts"]}


def by_uid(uid: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT id FROM cal_events WHERE uid=?", (uid,)).fetchone()
    return get(row["id"]) if row else None


def _require(c, eid: int) -> dict:
    row = c.execute("SELECT * FROM cal_events WHERE id=?", (eid,)).fetchone()
    if row is None:
        raise LookupError(f"No event #{eid}.")
    return dict(row)


def is_occurrence(ev: dict, original: dt.datetime) -> bool:
    start = wall(ev["start"])
    if not ev["rrule"]:
        return original == start
    return original in _rule(ev["rrule"], start)


def cancel_occurrence(eid: int, original: dt.datetime, who: str | None = None, note: str = "") -> dict:
    """Cancel one occurrence (of a series, or a one-off): an exception row, never a delete.
    `original` is the occurrence's start as the rule makes it, in the event's own zone."""
    with _conn() as c:
        ev = _require(c, eid)
    if not is_occurrence(ev, original):
        raise LookupError(f"{ev['title']} has no occurrence at {original}.")

    def fn(c):
        c.execute("INSERT OR REPLACE INTO cal_exceptions(event_id, original_start, kind, start, end, note) "
                  "VALUES(?,?,?,?,?,?)", (eid, _key(original), "cancel", None, None, note or ""))
        c.execute("UPDATE cal_events SET updated_at=? WHERE id=?", (_now(), eid))
    return _change(who, "cancel", f"cancelled {ev['title']} on {original:%a %b %-d}", [eid], fn)


def move_occurrence(eid: int, original: dt.datetime, start: dt.datetime, end: dt.datetime,
                    who: str | None = None, note: str = "") -> dict:
    """Move one occurrence to a new start and end (the event's own zone)."""
    with _conn() as c:
        ev = _require(c, eid)
    if not is_occurrence(ev, original):
        raise LookupError(f"{ev['title']} has no occurrence at {original}.")
    if end <= start:
        raise ValueError("An event must end after it starts.")
    all_day = bool(ev["all_day"])

    def fn(c):
        c.execute("INSERT OR REPLACE INTO cal_exceptions(event_id, original_start, kind, start, end, note) "
                  "VALUES(?,?,?,?,?,?)", (eid, _key(original), "move", _stamp(start, all_day),
                                          _stamp(end, all_day), note or ""))
        c.execute("UPDATE cal_events SET updated_at=? WHERE id=?", (_now(), eid))
    fmt = (lambda d: f"{d:%a %b %-d}") if all_day else (lambda d: f"{d:%a %b %-d} {clock(d)}")
    return _change(who, "move", f"moved {ev['title']} from {fmt(original)} to {fmt(start)}", [eid], fn)


def end_series(eid: int, from_original: dt.datetime, who: str | None = None) -> dict:
    """Cancel this occurrence and every later one: the rule gets an end. From the first
    occurrence on, the event is marked ended. Earlier exceptions stay as they were."""
    with _conn() as c:
        ev = _require(c, eid)
    start = wall(ev["start"])

    def fn(c):
        if from_original <= start or not ev["rrule"]:
            c.execute("UPDATE cal_events SET status='ended', updated_at=? WHERE id=?", (_now(), eid))
        else:
            c.execute("UPDATE cal_events SET rrule=?, updated_at=? WHERE id=?",
                      (with_until(ev["rrule"], from_original - dt.timedelta(seconds=1)), _now(), eid))
    return _change(who, "end", f"cancelled {ev['title']} from {from_original:%a %b %-d} on", [eid], fn)


_FIELDS = ("title", "notes", "location", "kind", "rrule")


def _apply(c, eid: int, ev: dict, new_start: dt.datetime | None, new_end: dt.datetime | None,
           fields: dict, people, alerts, all_day: bool | None = None) -> None:
    sets, vals = [], []
    for k in _FIELDS:
        if k in fields and fields[k] is not None:
            sets.append(f"{k}=?")
            vals.append(fields[k])
    if all_day is None:
        all_day = bool(ev["all_day"])
    elif all_day != bool(ev["all_day"]):
        sets.append("all_day=?")
        vals.append(1 if all_day else 0)
    if new_start is not None:
        sets += ["start=?", "end=?"]
        vals += [_stamp(new_start, all_day), _stamp(new_end, all_day)]
    sets.append("updated_at=?")
    vals.append(_now())
    c.execute(f"UPDATE cal_events SET {', '.join(sets)} WHERE id=?", (*vals, eid))
    if people is not None:
        c.execute("DELETE FROM cal_people WHERE event_id=?", (eid,))
        for p in sorted(set(people)):
            c.execute("INSERT INTO cal_people(event_id, person) VALUES(?,?)", (eid, p))
    if alerts is not None:
        c.execute("DELETE FROM cal_alerts WHERE event_id=?", (eid,))
        for m in sorted(set(alerts)):
            c.execute("INSERT INTO cal_alerts(event_id, minutes) VALUES(?,?)", (eid, int(m)))


def _switch(ev: dict, all_day: bool | None, start: dt.datetime | None, end: dt.datetime | None,
            alerts) -> tuple[bool, dt.datetime | None, dt.datetime | None, list | None]:
    """An all-day event given a clock time becomes timed, and a timed one given only days becomes
    all-day. A switch needs the new times, and swaps a default alert for the other kind's default."""
    was = bool(ev["all_day"])
    if all_day is None or all_day == was:
        return was, start, end, alerts
    if start is None or end is None:
        raise ValueError("Switching between all-day and a clock time needs the new start and end.")
    if all_day:
        start = dt.datetime.combine(start.date(), dt.time())
        end = dt.datetime.combine(max(end.date(), start.date() + dt.timedelta(days=1)), dt.time())
    if alerts is None:
        with _conn() as c:
            current = [r["minutes"] for r in c.execute("SELECT minutes FROM cal_alerts WHERE event_id=?", (ev["id"],))]
        default = ALL_DAY_ALERT if was else TIMED_ALERT
        if current == [default]:
            alerts = [ALL_DAY_ALERT if all_day else TIMED_ALERT]
    return all_day, start, end, alerts


def _retime_moves(c, eid: int, all_day: bool, start: dt.datetime, end: dt.datetime) -> None:
    """After a switch between all-day and timed, each moved date keeps its day and takes the
    series' new clock time and length (or becomes whole days), so it reads as the new kind."""
    for r in c.execute("SELECT * FROM cal_exceptions WHERE event_id=? AND kind='move'", (eid,)).fetchall():
        s, e = wall(r["start"]), wall(r["end"])
        if all_day:
            ns = dt.datetime.combine(s.date(), dt.time())
            ne = dt.datetime.combine(max(e.date(), s.date() + dt.timedelta(days=1)), dt.time())
        else:
            ns = dt.datetime.combine(s.date(), start.time())
            ne = ns + (end - start)
        c.execute("UPDATE cal_exceptions SET start=?, end=? WHERE event_id=? AND original_start=?",
                  (_stamp(ns, all_day), _stamp(ne, all_day), eid, r["original_start"]))


def _shift_exceptions(c, src: int, dst: int, delta: dt.timedelta, since: dt.datetime | None = None) -> None:
    """Re-key exceptions after a series' start moves by `delta` (and, for a split, from the old
    event to the new one), so a cancelled or moved occurrence stays cancelled or moved."""
    rows = c.execute("SELECT * FROM cal_exceptions WHERE event_id=?", (src,)).fetchall()
    for r in rows:
        orig = wall(r["original_start"])
        if since is not None and orig < since:
            continue
        c.execute("DELETE FROM cal_exceptions WHERE event_id=? AND original_start=?", (src, r["original_start"]))
        c.execute("INSERT OR REPLACE INTO cal_exceptions(event_id, original_start, kind, start, end, note) "
                  "VALUES(?,?,?,?,?,?)", (dst, _key(orig + delta), r["kind"], r["start"], r["end"], r["note"]))


def change_series(eid: int, who: str | None = None, *, start: dt.datetime | None = None,
                  end: dt.datetime | None = None, people=None, alerts=None, all_day: bool | None = None,
                  **fields) -> dict:
    """Change the whole series. A new start shifts the series (and its exceptions) by the same
    span; end defaults to keeping the duration. `all_day` switches between all-day and timed."""
    with _conn() as c:
        ev = _require(c, eid)
    all_day, start, end, alerts = _switch(ev, all_day, start, end, alerts)
    old_start, old_end = wall(ev["start"]), wall(ev["end"])
    if start is not None and end is None:
        end = start + (old_end - old_start)
    rule = fields.get("rrule", ev["rrule"])
    if start is not None:
        if fields.get("rrule") is None and rule:
            fields["rrule"] = _shift_until(_reweekday(rule, old_start, start), start - old_start)
            rule = fields["rrule"]
            if start.date() != old_start.date():
                _fits(rule, start, ev["title"])
        if end <= start:
            raise ValueError("An event must end after it starts.")
    if (why := check_rule(rule, start or old_start)):
        raise ValueError(f"Unreadable repeat rule: {why}")

    def fn(c):
        _apply(c, eid, ev, start, end, fields, people, alerts, all_day)
        if start is not None and start != old_start:
            _shift_exceptions(c, eid, eid, start - old_start)
        if all_day != bool(ev["all_day"]):
            _retime_moves(c, eid, all_day, start, end)
    return _change(who, "change", f"changed {ev['title']} (every time)", [eid], fn)


def change_from(eid: int, from_original: dt.datetime, who: str | None = None, *,
                start: dt.datetime | None = None, end: dt.datetime | None = None,
                people=None, alerts=None, all_day: bool | None = None, **fields) -> dict:
    """Change this occurrence and every later one: the series splits. The old event ends just
    before `from_original`; a new event carries on from there with the changes, and takes the
    later exceptions with it. Earlier occurrences and their exceptions are untouched."""
    with _conn() as c:
        ev = _require(c, eid)
        snap = _snapshot(c, eid)
    first = wall(ev["start"])
    if not ev["rrule"] or from_original <= first:
        return change_series(eid, who, start=start, end=end, people=people, alerts=alerts, all_day=all_day,
                             **fields)
    if not is_occurrence(ev, from_original):
        raise LookupError(f"{ev['title']} has no occurrence at {from_original}.")
    all_day, start, end, new_alerts = _switch(ev, all_day, start, end, alerts)
    if new_alerts is not None:
        alerts = new_alerts
    dur = wall(ev["end"]) - first
    new_start = start or from_original
    new_end = end or (new_start + dur)
    if new_end <= new_start:
        raise ValueError("An event must end after it starts.")
    rule = fields.get("rrule")
    if rule is None:
        rule = _reweekday(_count_left(ev["rrule"], first, from_original), from_original, new_start)
        if new_start.date() != from_original.date():
            _fits(rule, new_start, ev["title"])
    if (why := check_rule(rule, new_start)):
        raise ValueError(f"Unreadable repeat rule: {why}")

    def fn(c):
        c.execute("UPDATE cal_events SET rrule=?, updated_at=? WHERE id=?",
                  (with_until(ev["rrule"], from_original - dt.timedelta(seconds=1)), _now(), eid))
        now = _now()
        vals = {k: (fields[k] if fields.get(k) is not None else ev[k]) for k in ("title", "notes", "location", "kind")}
        cur = c.execute(
            "INSERT INTO cal_events(uid, kind, title, notes, location, start, end, tz, all_day, rrule, status, "
            "source, created_by, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"{uuid.uuid4().hex}@hestia", vals["kind"], vals["title"], vals["notes"], vals["location"],
             _stamp(new_start, all_day), _stamp(new_end, all_day), ev["tz"], 1 if all_day else 0, rule,
             "active", ev["source"], _who(who), now, now))
        nid = cur.lastrowid
        for p in (snap["people"] if people is None else sorted(set(people))):
            c.execute("INSERT INTO cal_people(event_id, person) VALUES(?,?)", (nid, p))
        for m in (snap["alerts"] if alerts is None else sorted(set(alerts))):
            c.execute("INSERT INTO cal_alerts(event_id, minutes) VALUES(?,?)", (nid, m))
        _shift_exceptions(c, eid, nid, new_start - from_original, since=from_original)
        if all_day != bool(ev["all_day"]):
            _retime_moves(c, nid, all_day, new_start, new_end)
        return [nid]
    return _change(who, "split", f"changed {ev['title']} from {from_original:%a %b %-d} on", [eid], fn)


def delete_event(eid: int, who: str | None = None) -> dict:
    """A hard delete, for the app's calendar view only (a person, by hand). Still in history."""
    with _conn() as c:
        ev = _require(c, eid)
    return _change(who or "app", "delete", f"deleted {ev['title']}", [eid], lambda c: _restore(c, eid, None))


def set_alerts(eid: int, minutes: list[int], who: str | None = None) -> dict:
    with _conn() as c:
        ev = _require(c, eid)
    return _change(who, "alerts", f"changed alerts for {ev['title']}", [eid],
                   lambda c: _apply(c, eid, ev, None, None, {}, None, minutes))


def history(limit: int = 30, eid: int | None = None) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT id, at, who, action, summary, before, after, undone_at, undone_by "
                         "FROM cal_history ORDER BY id DESC LIMIT ?", (max(limit * 5, limit),)).fetchall()
    out = []
    for r in rows:
        ids = [int(i) for i in json.loads(r["after"])] + [int(i) for i in json.loads(r["before"])]
        if eid is not None and eid not in ids:
            continue
        out.append({k: r[k] for k in ("id", "at", "who", "action", "summary", "undone_at", "undone_by")}
                   | {"events": sorted(set(ids))})
        if len(out) >= limit:
            break
    return out


def last_change(who: str | None = None, since: dt.datetime | None = None) -> dict | None:
    """The newest change not yet undone (and not itself an undo), optionally by one person and
    no older than `since`."""
    with _conn() as c:
        q = "SELECT id, at, who, summary FROM cal_history WHERE undone_at IS NULL AND action != 'undo'"
        args: tuple = ()
        if who:
            q += " AND who=?"
            args = (who,)
        if since is not None:
            q += " AND at >= ?"
            args = (*args, since.isoformat(timespec="seconds"))
        row = c.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()
    return dict(row) if row else None


def undo(hid: int, who: str | None = None) -> dict:
    """Put every event a change touched back exactly as it was. Refused when one of them has
    changed since, so an undo never clobbers a later change (undo that one first)."""
    who = _who(who)
    with _conn() as c:
        row = c.execute("SELECT * FROM cal_history WHERE id=?", (hid,)).fetchone()
        if row is None:
            raise LookupError(f"No calendar change #{hid}.")
        if row["undone_at"]:
            raise ValueError(f"Change #{hid} was already undone.")
        before = {int(k): v for k, v in json.loads(row["before"]).items()}
        after = {int(k): v for k, v in json.loads(row["after"]).items()}
        for eid, snap in after.items():
            if _snapshot(c, eid) != snap:
                raise ValueError(f"The calendar changed after #{hid} ({row['summary']}); undo the later change first.")
        for eid, snap in before.items():
            _restore(c, eid, snap)
        cur = c.execute("INSERT INTO cal_history(at, who, action, summary, before, after) VALUES(?,?,?,?,?,?)",
                        (_now(), who, "undo", f"undid #{hid}: {row['summary']}",
                         row["after"], row["before"]))
        c.execute("UPDATE cal_history SET undone_at=?, undone_by=? WHERE id=?", (_now(), who, hid))
        new = cur.lastrowid
    _wake(_recipients([*before.values(), *after.values()]))
    return {"change": new, "undid": hid, "summary": row["summary"]}


# ---------- reads ----------

def events(include_ended: bool = False) -> list[dict]:
    """Every event row with its people (no expansion)."""
    with _conn() as c:
        q = "SELECT * FROM cal_events" + ("" if include_ended else " WHERE status='active'") + " ORDER BY start"
        rows = [dict(r) for r in c.execute(q)]
        people: dict[int, list[str]] = {}
        for r in c.execute("SELECT event_id, person FROM cal_people ORDER BY person"):
            people.setdefault(r["event_id"], []).append(r["person"])
        alerts: dict[int, list[int]] = {}
        for r in c.execute("SELECT event_id, minutes FROM cal_alerts ORDER BY minutes"):
            alerts.setdefault(r["event_id"], []).append(r["minutes"])
        excs: dict[int, list[dict]] = {}
        for r in c.execute("SELECT * FROM cal_exceptions ORDER BY original_start"):
            excs.setdefault(r["event_id"], []).append(dict(r))
    for r in rows:
        r["all_day"] = bool(r["all_day"])
        r["people"] = people.get(r["id"], [])
        r["alerts"] = alerts.get(r["id"], [])
        r["exceptions"] = excs.get(r["id"], [])
    return rows


def _occ(ev: dict, original: dt.datetime, start: dt.datetime, end: dt.datetime, moved: bool, house: str) -> dict:
    if not ev["all_day"]:
        start, end = convert(start, ev["tz"], house), convert(end, ev["tz"], house)
    return {"event_id": ev["id"], "uid": ev["uid"], "kind": ev["kind"], "title": ev["title"],
            "notes": ev["notes"], "location": ev["location"], "all_day": ev["all_day"],
            "start": start, "end": end, "original_start": _key(original), "rrule": ev["rrule"],
            "repeats": bool(ev["rrule"]), "moved": moved, "people": ev["people"],
            "alerts": ev["alerts"], "tz": ev["tz"], "updated_at": ev["updated_at"]}


def expand(ev: dict, lo: dt.datetime, hi: dt.datetime, house: str | None = None) -> list[dict]:
    """One event's occurrences overlapping [lo, hi) (house wall times), exceptions applied."""
    house = house or house_tz()
    if ev["status"] != "active":
        return []
    all_day = ev["all_day"]
    lo_e, hi_e = (lo, hi) if all_day else (convert(lo, house, ev["tz"]), convert(hi, house, ev["tz"]))
    start, end = wall(ev["start"]), wall(ev["end"])
    dur = end - start
    if ev["rrule"]:
        originals = _rule(ev["rrule"], start).between(lo_e - dur, hi_e, inc=True)
    else:
        originals = [start]
    excs = {x["original_start"]: x for x in ev["exceptions"]}
    out, seen = [], set()
    for o in originals:
        k = _key(o)
        seen.add(k)
        x = excs.get(k)
        if x and x["kind"] == "cancel":
            continue
        s, e = (wall(x["start"]), wall(x["end"])) if x else (o, o + dur)
        if s < hi_e and e > lo_e:
            out.append(_occ(ev, o, s, e, bool(x), house))
    for k, x in excs.items():   # moved into the range from outside it
        if x["kind"] != "move" or k in seen:
            continue
        s, e = wall(x["start"]), wall(x["end"])
        if s < hi_e and e > lo_e and is_occurrence(ev, wall(k)):
            out.append(_occ(ev, wall(k), s, e, True, house))
    return out


def occurrences(lo: dt.datetime, hi: dt.datetime, person: str | None = None, kind: str | None = None,
                with_house: bool = False) -> list[dict]:
    """Every occurrence overlapping [lo, hi), sorted by day, all-day first, then start. `person`
    keeps that person's events (and whole-house ones too with `with_house`)."""
    house = house_tz()
    out = []
    for ev in events():
        if kind and ev["kind"] != kind:
            continue
        if person and person not in ev["people"] and not (with_house and not ev["people"]):
            continue
        out.extend(expand(ev, lo, hi, house))
    out.sort(key=lambda o: (o["start"].date(), not o["all_day"], o["start"], o["title"]))
    return out


def next_occurrence(ev: dict, after: dt.datetime, days: int = 400) -> dict | None:
    occ = expand(ev, after, after + dt.timedelta(days=days))
    occ.sort(key=lambda o: o["start"])
    return occ[0] if occ else None


# ---------- alerts for the phones ----------

def alert_rows(lo: dt.datetime, hi: dt.datetime) -> list[dict]:
    """Every alert due in (lo, hi], aware instants in, as rows a phone can schedule:
    {"id", "text", "due_at" (aware), "people", "event_id"}. The id changes when the event does,
    so a phone that synced before a move drops the old one and schedules the new."""
    house = house_tz()
    lo_w = lo.astimezone(ZoneInfo(house)).replace(tzinfo=None)
    hi_w = hi.astimezone(ZoneInfo(house)).replace(tzinfo=None)
    out = []
    for ev in events():
        if not ev["alerts"]:
            continue
        span_back = max(0, min(ev["alerts"]))
        span_fwd = max(0, max(ev["alerts"]))
        for o in expand(ev, lo_w - dt.timedelta(minutes=span_back) - dt.timedelta(days=1),
                        hi_w + dt.timedelta(minutes=span_fwd) + dt.timedelta(days=1), house):
            for m in ev["alerts"]:
                if o["all_day"]:   # a wall time on the day (8am stays 8am across a change)
                    due = aware(o["start"] - dt.timedelta(minutes=m), house)
                else:              # real minutes before the start, so a skipped hour cannot eat them
                    due = (aware(o["start"], house).astimezone(dt.timezone.utc)
                           - dt.timedelta(minutes=m)).astimezone(ZoneInfo(house))
                if not (lo < due <= hi):
                    continue
                ver = hashlib.sha256(f"{o['start']}|{o['end']}|{o['title']}|{ev['updated_at']}".encode()).hexdigest()[:10]
                out.append({"id": f"cal-{ev['id']}-{o['original_start'].replace(':', '').replace('-', '')}-{m}-{ver}",
                            "text": alert_text(o, due.replace(tzinfo=None)), "due_at": due,
                            "people": ev["people"], "event_id": ev["id"]})
    out.sort(key=lambda r: r["due_at"])
    return out


def clock(d: dt.datetime) -> str:
    return d.strftime("%-I:%M%p").lower().replace(":00", "")


def alert_text(o: dict, due: dt.datetime) -> str:
    """What the notification says. An all-day event never names a clock time."""
    who = ", ".join(display(p) for p in o["people"])
    tail = f" ({who})" if who else ""
    day = o["start"].date()
    if day == due.date():
        when = "today"
    elif day == due.date() + dt.timedelta(days=1):
        when = "tomorrow"
    else:
        when = f"on {o['start']:%a %b %-d}"
    if o["all_day"]:
        return f"{o['title']}{tail}, {when}"
    if when == "today":
        return f"{o['title']}{tail} at {clock(o['start'])}"
    return f"{o['title']}{tail} {when} at {clock(o['start'])}"


def schedule_starts(day: dt.date) -> tuple[list[dict], list[dict]]:
    """Named schedules with an occurrence starting on `day`, and the rest with their next one."""
    lo = dt.datetime.combine(day, dt.time())
    hi = lo + dt.timedelta(days=1)
    starting, others = [], []
    for ev in events():
        if ev["kind"] != "schedule":
            continue
        today = [o for o in expand(ev, lo, hi) if o["start"].date() == day]
        if today:
            starting.append(today[0])
        else:
            nxt = next_occurrence(ev, hi)
            others.append({"event": ev, "next": nxt})
    others.sort(key=lambda x: (x["next"] is None, x["next"]["start"] if x["next"] else lo))
    return starting, others


def db_path() -> Path:
    return store.DB_PATH
