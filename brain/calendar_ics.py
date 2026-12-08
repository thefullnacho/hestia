"""The calendar as iCalendar: the feeds phones subscribe to, and the one-time imports.

Feeds: `/calendar/house.ics` (everything) and `/calendar/<person>.ics` (that person's events and
the whole house's), served by the brain on the tailnet. A subscribed calendar is read-only on the
phone; changes go through Hestia or the app's calendar view. Repeats go out as RRULE with the
event's own TZID, so the phone expands them on its wall clock too; a cancelled date is an EXDATE
and a moved one an override with RECURRENCE-ID.

Imports are one-time, never a sync (invariant 5: nothing phones home):

    python calendar_ics.py import <file.ics> [--person KEY] [--source ics|ha]
    python calendar_ics.py import-ha [--days-back 30] [--days-ahead 365]

An iCloud or Google export, or Home Assistant's Local Calendar file (on the HA host, under
`.storage/local_calendar.<name>.ics`; `--source ha`), keeps its repeats. Events keep their UID,
so importing the same file twice adds nothing; the report lists what came in and what could not
be read, and an unreadable repeat rule is listed, never guessed. `import-ha` reads HA's API
instead, for a box that can't reach the file: HA returns each date of a repeat on its own, so
repeats come over as single dates (the report says so).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import sys
from zoneinfo import ZoneInfo

import calendar_store as store

_EXOTIC_FREQ = ("SECONDLY", "MINUTELY", "HOURLY")


# ---------- writing ----------

def _esc(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    """RFC 5545 folding: at most 75 octets a line, continuations start with a space."""
    out, raw = [], line.encode()
    while len(raw) > 75:
        cut = 75 if not out else 74
        while cut > 0 and (raw[cut] & 0xC0) == 0x80:   # never split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode())
        raw = raw[cut:]
    out.append(raw.decode())
    return [out[0]] + [" " + p for p in out[1:]]


def _dt_prop(name: str, value: str, ev: dict) -> str:
    d = store.wall(value)
    if ev["all_day"]:
        return f"{name};VALUE=DATE:{d:%Y%m%d}"
    return f"{name};TZID={ev['tz']}:{d:%Y%m%dT%H%M%S}"


def _stamp_utc(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        d = dt.datetime.now()
    d = d.astimezone(dt.timezone.utc) if d.tzinfo else d.astimezone().astimezone(dt.timezone.utc)
    return f"{d:%Y%m%dT%H%M%SZ}"


def _vevent(ev: dict, names: dict[str, str]) -> list[str]:
    excs = ev["exceptions"]
    stamp = _stamp_utc(ev["updated_at"])
    who = ", ".join(names.get(p, p) for p in ev["people"])
    desc = "\n".join(x for x in (ev["notes"], f"For: {who}" if who else "") if x)
    start, end = ev["start"], ev["end"]
    if not ev["rrule"] and excs:          # a one-off moved or cancelled in place
        x = excs[0]
        if x["kind"] == "cancel":
            return []
        start, end = x["start"], x["end"]

    def body(s, e, extra):
        lines = ["BEGIN:VEVENT", f"UID:{ev['uid']}", f"DTSTAMP:{stamp}", *extra,
                 _dt_prop("DTSTART", s, ev), _dt_prop("DTEND", e, ev), f"SUMMARY:{_esc(ev['title'])}"]
        if ev["location"]:
            lines.append(f"LOCATION:{_esc(ev['location'])}")
        if desc:
            lines.append(f"DESCRIPTION:{_esc(desc)}")
        if ev["kind"] == "schedule":
            lines.append("CATEGORIES:Schedule")
        return lines + ["END:VEVENT"]
    master = []
    if ev["rrule"]:
        master.append(f"RRULE:{ev['rrule']}")
        cancels = [x for x in excs if x["kind"] == "cancel"]
        for x in cancels:
            master.append(_dt_prop("EXDATE", x["original_start"], ev))
    out = body(start, end, master)
    if ev["rrule"]:
        for x in excs:
            if x["kind"] == "move":
                out += body(x["start"], x["end"], [_dt_prop("RECURRENCE-ID", x["original_start"], ev)])
    return out


def feed(person: str | None = None) -> str:
    """The calendar as an .ics document: the whole house, or one person's events plus the
    whole-house ones."""
    names = {r["person"]: r["display"] for r in store.roster()}
    title = "Hestia" if person is None else f"Hestia: {names.get(person, person)}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Hestia//Household calendar//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc(title)}",
             f"X-WR-TIMEZONE:{store.house_tz()}", "REFRESH-INTERVAL;VALUE=DURATION:PT15M",
             "X-PUBLISHED-TTL:PT15M"]
    for ev in store.events():
        if person is not None and ev["people"] and person not in ev["people"]:
            continue
        lines += _vevent(ev, names)
    lines.append("END:VCALENDAR")
    return "\r\n".join(part for line in lines for part in _fold(line)) + "\r\n"


# ---------- reading ----------

def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        elif line:
            out.append(line)
    return out


def _prop(line: str) -> tuple[str, dict, str]:
    """'DTSTART;TZID=America/New_York:20261208T153000' -> (name, params, value)."""
    head, value, quoted = "", "", False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ":" and not quoted:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return line.upper(), {}, ""
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, value


def _unesc(text: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), text)


class Unreadable(ValueError):
    pass


def _when(value: str, params: dict, house: str) -> tuple[dt.datetime, str | None, bool]:
    """An iCalendar date or date-time -> (naive wall time, its zone or None for a date, all_day)."""
    value = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value):
        return dt.datetime.strptime(value[:8], "%Y%m%d"), None, True
    m = re.fullmatch(r"(\d{8}T\d{6})(Z?)", value)
    if not m:
        raise Unreadable(f"unreadable date {value!r}")
    d = dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S")
    if m.group(2):
        return d.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo(house)).replace(tzinfo=None), house, False
    tz = params.get("TZID")
    if tz and store.valid_tz(tz):
        return d, tz, False
    return d, house, False   # floating, or a zone name we don't know (Outlook's 'Eastern Standard Time')


def _duration(value: str) -> dt.timedelta:
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    if not m:
        raise Unreadable(f"unreadable duration {value!r}")
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return sign * dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def _fix_until(rule: str, tz: str, all_day: bool) -> str:
    """A UTC UNTIL (…Z) becomes the event's own wall time, since the store expands rules on a
    naive wall-clock start."""
    def repl(m):
        d = dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
        local = d.astimezone(ZoneInfo(tz)).replace(tzinfo=None)
        return f"UNTIL={local:%Y%m%dT%H%M%S}"
    rule = re.sub(r"UNTIL=(\d{8}T\d{6})Z", repl, rule)
    return re.sub(r"UNTIL=(\d{8})(?=;|$)", lambda m: f"UNTIL={m.group(1)}T235959", rule)


def parse(text: str, house: str | None = None) -> tuple[list[dict], dict]:
    """An .ics document -> (events ready for store.add, a report of what could not be used)."""
    house = house or store.house_tz()
    report = {"duplicates": [], "unreadable": [], "notes": [], "cancelled": 0}
    blocks, cur, depth = [], None, 0
    for line in _unfold(text):
        up = line.upper()
        if up == "BEGIN:VEVENT":
            cur, depth = [], 0
        elif cur is not None and up.startswith("BEGIN:"):
            depth += 1
        elif cur is not None and up.startswith("END:") and depth:
            depth -= 1
        elif up == "END:VEVENT" and cur is not None:
            blocks.append(cur)
            cur = None
        elif cur is not None and depth == 0:
            cur.append(_prop(line))
    masters: dict[str, dict] = {}
    overrides: list[tuple[str, dict]] = []
    for props in blocks:
        p: dict[str, list] = {}
        for name, params, value in props:
            p.setdefault(name, []).append((params, value))
        title = _unesc(p.get("SUMMARY", [({}, "(untitled)")])[0][1]).strip() or "(untitled)"
        uid = (p.get("UID", [({}, "")])[0][1]).strip()
        try:
            if "DTSTART" not in p:
                raise Unreadable("no start")
            start, tz, all_day = _when(p["DTSTART"][0][1], p["DTSTART"][0][0], house)
            if "DTEND" in p:
                end = _when(p["DTEND"][0][1], p["DTEND"][0][0], house)[0]
                if not all_day and tz and p["DTEND"][0][1].endswith("Z"):
                    end = store.convert(end, house, tz)
            elif "DURATION" in p:
                end = start + _duration(p["DURATION"][0][1])
            else:
                end = start + (dt.timedelta(days=1) if all_day else dt.timedelta(hours=1))
            if not all_day and end <= start:
                end = start + dt.timedelta(hours=1)
        except Unreadable as e:
            report["unreadable"].append({"title": title, "uid": uid, "why": str(e)})
            continue
        if not uid:
            uid = "import-" + hashlib.sha256(f"{title}|{start}".encode()).hexdigest()[:24]
        status = (p.get("STATUS", [({}, "")])[0][1]).strip().upper()
        if "RECURRENCE-ID" in p:
            rid_params, rid_value = p["RECURRENCE-ID"][0]
            try:
                orig = _when(rid_value, rid_params, house)[0]
            except Unreadable as e:
                report["unreadable"].append({"title": title, "uid": uid, "why": str(e)})
                continue
            overrides.append((uid, {"original_start": orig, "kind": "cancel" if status == "CANCELLED" else "move",
                                    "start": start, "end": end, "tz": tz}))
            continue
        if status == "CANCELLED":
            report["cancelled"] += 1
            continue
        if uid in masters:
            report["duplicates"].append({"title": title, "uid": uid})
            continue
        tz = tz or house
        rule = ""
        if "RRULE" in p:
            rule = _fix_until(p["RRULE"][0][1].strip(), tz, all_day)
            freq = re.search(r"FREQ=([A-Z]+)", rule.upper())
            why = None
            if len(p["RRULE"]) > 1:
                why = "more than one repeat rule"
            elif not freq or freq.group(1) in _EXOTIC_FREQ:
                why = "repeats more often than daily"
            else:
                why = store.check_rule(rule, start)
            if why:
                report["unreadable"].append({"title": title, "uid": uid, "why": f"repeat rule {rule!r}: {why}"})
                continue
        if "RDATE" in p:
            report["notes"].append(f"{title}: its extra dates (RDATE) were not imported")
        excs = []
        for params, value in p.get("EXDATE", []):
            for one in value.split(","):
                try:
                    d, xtz, _ = _when(one, params, house)
                except Unreadable:
                    report["notes"].append(f"{title}: an unreadable skipped date {one!r}")
                    continue
                if not all_day and xtz and xtz != tz:
                    d = store.convert(d, xtz, tz)
                excs.append({"original_start": d, "kind": "cancel"})
        masters[uid] = {"uid": uid, "title": title, "start": start, "end": end, "tz": tz, "all_day": all_day,
                        "rrule": rule,
                        "notes": _unesc(p.get("DESCRIPTION", [({}, "")])[0][1]).strip(),
                        "location": _unesc(p.get("LOCATION", [({}, "")])[0][1]).strip(),
                        "exceptions": excs}
    for uid, x in overrides:
        ev = masters.get(uid)
        if ev is None:
            report["notes"].append(f"a changed date for an event not in the file ({uid}) was skipped")
            continue
        if not ev["all_day"] and x["tz"] and x["tz"] != ev["tz"]:
            for k in ("original_start", "start", "end"):
                x[k] = store.convert(x[k], x["tz"], ev["tz"])
        ev["exceptions"] = [e for e in ev["exceptions"] if e["original_start"] != x["original_start"]]
        ev["exceptions"].append({k: x[k] for k in ("original_start", "kind", "start", "end")})
    return list(masters.values()), report


def import_ics(text: str, *, person: str | None = None, source: str = "ics", who: str | None = None) -> dict:
    """File every readable event not already here (by UID). Returns the report."""
    events, report = parse(text)
    report.update({"added": [], "already_here": 0})
    for ev in events:
        if store.by_uid(ev["uid"]):
            report["already_here"] += 1
            continue
        try:
            store.add(ev["title"], ev["start"], ev["end"], all_day=ev["all_day"], rrule=ev["rrule"],
                      people=[person] if person else [], notes=ev["notes"], location=ev["location"],
                      tz=ev["tz"], uid=ev["uid"], who=who or f"import:{source}", source=source,
                      exceptions=ev["exceptions"])
        except ValueError as e:
            report["unreadable"].append({"title": ev["title"], "uid": ev["uid"], "why": str(e)})
            continue
        report["added"].append(ev["title"])
    return report


def import_ha(days_back: int = 30, days_ahead: int = 365, *, who: str | None = None) -> dict:
    """A box with Home Assistant: every event HA's calendars report in the window, as one-off
    events (HA's API expands repeats). Prefer importing HA's Local Calendar file, which keeps them."""
    import httpx
    import os
    url = os.environ.get("HA_URL", "http://hl-relay:8124").rstrip("/")
    hdrs = {"Authorization": f"Bearer {os.environ.get('HA_TOKEN', '')}", "Content-Type": "application/json"}
    states = httpx.get(f"{url}/api/states", headers=hdrs, timeout=10)
    states.raise_for_status()
    ents = sorted(s["entity_id"] for s in states.json() if s.get("entity_id", "").startswith("calendar."))
    now = dt.datetime.now().astimezone()
    lo, hi = now - dt.timedelta(days=days_back), now + dt.timedelta(days=days_ahead)
    raw = []
    for ent in ents:
        r = httpx.post(f"{url}/api/services/calendar/get_events?return_response", headers=hdrs, timeout=20,
                       json={"entity_id": ent, "start_date_time": lo.isoformat(timespec="seconds"),
                             "end_date_time": hi.isoformat(timespec="seconds")})
        r.raise_for_status()
        raw += (r.json().get("service_response", {}).get(ent, {}) or {}).get("events", [])
    return import_ha_events(raw, who=who) | {"calendars": ents}


def import_ha_events(raw: list[dict], *, who: str | None = None) -> dict:
    report = {"added": [], "already_here": 0, "unreadable": [],
              "notes": ["Home Assistant's API gives each date of a repeat on its own, so repeats came over as single dates."]}
    house = store.house_tz()
    for e in raw:
        title = (e.get("summary") or "(untitled)").strip()
        uid = "ha-" + hashlib.sha256(f"{title}|{e.get('start')}".encode()).hexdigest()[:24]
        if store.by_uid(uid):
            report["already_here"] += 1
            continue
        try:
            all_day = len(e.get("start", "")) == 10
            s, en = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
            if not all_day:
                s, en = (x.astimezone(ZoneInfo(house)).replace(tzinfo=None) if x.tzinfo else x for x in (s, en))
            store.add(title, s, en, all_day=all_day, notes=e.get("description") or "",
                      location=e.get("location") or "", uid=uid, who=who or "import:ha", source="ha")
        except (KeyError, ValueError) as err:
            report["unreadable"].append({"title": title, "uid": uid, "why": str(err)})
            continue
        report["added"].append(title)
    return report


def describe_report(report: dict) -> str:
    lines = [f"Imported {len(report['added'])} event(s)."]
    if report.get("already_here"):
        lines.append(f"{report['already_here']} already on the calendar (same UID), left as they are.")
    if report.get("cancelled"):
        lines.append(f"{report['cancelled']} cancelled event(s) in the file were skipped.")
    for d in report.get("duplicates", []):
        lines.append(f"Duplicate UID, kept the first: {d['title']} ({d['uid']})")
    for u in report.get("unreadable", []):
        lines.append(f"Could not read: {u['title']}: {u['why']}")
    lines += report.get("notes", [])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="One-time calendar imports (never a sync).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    one = sub.add_parser("import", help="import an .ics file")
    one.add_argument("file")
    one.add_argument("--person", help="the roster key every event in this file belongs to")
    one.add_argument("--source", default="ics", choices=("ics", "ha"))
    ha = sub.add_parser("import-ha", help="import from Home Assistant's API (repeats become single dates)")
    ha.add_argument("--days-back", type=int, default=30)
    ha.add_argument("--days-ahead", type=int, default=365)
    args = ap.parse_args(argv)
    if args.cmd == "import":
        if args.person and not store.valid_key(args.person):
            print("--person is a roster key: short, lowercase, letters, digits and _", file=sys.stderr)
            return 2
        with open(args.file, encoding="utf-8-sig") as f:
            report = import_ics(f.read(), person=args.person, source=args.source)
    else:
        report = import_ha(args.days_back, args.days_ahead)
    print(describe_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
