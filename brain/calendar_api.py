"""The calendar's doors on the brain: the .ics feeds phones subscribe to, and the app's calendar
view. No model anywhere here.

Feeds are reads on the tailnet, like everything the brain serves (the network boundary is the
access control). The view's writes follow the goals and memory pages' guard: the page's own
header, the same origin and a JSON body, so a link or a form on another page cannot change the
calendar. Every write goes through calendar_store, so it lands in cal_history with who ("app")
and can be undone.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

import calendar_ics
import calendar_store as store
import calendar_text
from memory_api import body_json
from tools.reminder import parse_when

HEADER = "X-Hestia-Calendar"
WHO = "app"
MAX_DAYS = 62


def _occ_json(o: dict) -> dict:
    return {"event_id": o["event_id"], "title": o["title"], "start": o["start"].isoformat(timespec="minutes"),
            "end": o["end"].isoformat(timespec="minutes"), "all_day": o["all_day"], "location": o["location"],
            "notes": o["notes"], "people": o["people"], "kind": o["kind"], "repeats": o["repeats"],
            "moved": o["moved"], "original_start": o["original_start"], "alerts": o["alerts"]}


def _event_json(ev: dict) -> dict:
    start = store.wall(ev["start"])
    span = (store.wall(ev["end"]) - start).days if ev["kind"] == "schedule" and ev["all_day"] else None
    return {k: ev[k] for k in ("id", "uid", "kind", "title", "notes", "location", "start", "end", "tz", "all_day",
                               "rrule", "status", "people", "alerts", "exceptions", "source", "created_by")} | {
        "repeat_words": calendar_text.describe(ev["rrule"], start, ev["all_day"], span)}


def week(start: str | None, days: int, person: str | None) -> dict:
    lo = dt.datetime.combine(dt.date.fromisoformat(start) if start else dt.date.today(), dt.time())
    days = max(1, min(int(days), MAX_DAYS))
    occ = store.occurrences(lo, lo + dt.timedelta(days=days), person=person or None, with_house=bool(person))
    return {"start": lo.date().isoformat(), "days": days, "tz": store.house_tz(), "roster": store.roster(),
            "occurrences": [_occ_json(o) for o in occ], "history": store.history(10)}


def _text(data: dict, key: str, limit: int = 2000) -> str | None:
    v = data.get(key)
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > limit:
        raise ValueError(f"{key} must be text of up to {limit} characters")
    return v.strip()


def _people(data: dict) -> list[str] | None:
    v = data.get("people")
    if v is None:
        return None
    known = {r["person"] for r in store.roster()}
    if not isinstance(v, list) or any(not isinstance(p, str) or p not in known for p in v):
        raise ValueError("people must be names already on the calendar")
    return sorted(set(v))


def _times(data: dict, base: dt.datetime | None = None) -> tuple[dt.datetime, dt.datetime, bool] | None:
    """The form's date, time, end date and end time -> (start, end, all_day) on the house clock."""
    date = _text(data, "date", 10)
    if not date:
        return None
    day = dt.date.fromisoformat(date)
    t, et, ed = _text(data, "time", 5), _text(data, "end_time", 5), _text(data, "end_date", 10)
    if not t:
        last = dt.date.fromisoformat(ed) if ed else day
        if last < day:
            raise ValueError("The last day is before the first.")
        return dt.datetime.combine(day, dt.time()), dt.datetime.combine(last + dt.timedelta(days=1), dt.time()), True
    start = dt.datetime.combine(day, dt.time.fromisoformat(t))
    if et:
        end = dt.datetime.combine(dt.date.fromisoformat(ed) if ed else day, dt.time.fromisoformat(et))
    else:
        end = start + dt.timedelta(minutes=int(data.get("duration_minutes") or 60))
    if end <= start:
        raise ValueError("The end is before the start.")
    return start, end, False


def _rule(data: dict, start: dt.datetime) -> tuple[str, int | None] | None:
    phrase = _text(data, "repeat", 200)
    if phrase is None:
        return None
    if not phrase or calendar_text.no_repeat(phrase):
        return "", None
    parsed = calendar_text.parse_repeat(phrase, start, parse_when)
    if parsed is None:
        raise ValueError(f"I couldn't read the repeat '{phrase}'. Try 'every Tuesday', 'weekdays' or 'monthly'.")
    return parsed["rrule"], parsed["span_days"]


def add_event(data: dict) -> dict:
    title = _text(data, "title", 200)
    if not title:
        raise ValueError("An event needs a title.")
    times = _times(data)
    if times is None:
        raise ValueError("An event needs a date.")
    start, end, all_day = times
    rule, span = _rule(data, start) or ("", None)
    kind = data.get("kind") or "event"
    if rule:
        first = next(iter(store._rule(rule, start)), None)
        if first is None:
            raise ValueError("That repeat has no dates from the start on.")
        end, start = first + (end - start), first
        if span:
            all_day, kind = True, "schedule"
            start = dt.datetime.combine(start.date(), dt.time())
            end = start + dt.timedelta(days=span)
    alerts = data.get("alerts")
    if alerts is not None and (not isinstance(alerts, list) or any(not isinstance(m, int) or isinstance(m, bool) for m in alerts)):
        raise ValueError("alerts are whole minutes before the start")
    res = store.add(title, start, end, all_day=all_day, rrule=rule, people=_people(data) or [],
                    notes=_text(data, "notes") or "", location=_text(data, "location", 200) or "",
                    kind=kind, alerts=alerts, who=WHO)
    return {"ok": True, "change": res["change"], "event": _event_json(store.get(res["id"]))}


def _event(eid: int) -> dict:
    ev = store.get(eid)
    if ev is None:
        raise LookupError(f"No event #{eid}.")
    return ev


def _original(ev: dict, data: dict) -> dt.datetime:
    raw = _text(data, "original_start", 25)
    if not raw:
        raise ValueError("Which date? original_start is missing.")
    orig = dt.datetime.fromisoformat(raw)
    if not store.is_occurrence(ev, orig):
        raise LookupError(f"{ev['title']} has no date {raw}.")
    return orig


def change_event(eid: int, data: dict) -> dict:
    ev = _event(eid)
    scope = data.get("scope") or ("series" if not ev["rrule"] else None)
    if scope not in ("this", "this_and_later", "series"):
        raise ValueError("Say which: this date, this and later, or every time.")
    fields = {k: v for k in ("title", "notes", "location") if (v := _text(data, k, 2000 if k == "notes" else 200)) is not None}
    if "title" in fields and not fields["title"]:
        raise ValueError("An event needs a title.")
    people = _people(data)
    alerts = data.get("alerts")
    house = store.house_tz()
    times = _times(data)
    all_day = bool(ev["all_day"]) if times is None else times[2]
    to_ev = (lambda d: d) if all_day else (lambda d: store.convert(d, house, ev["tz"]))
    orig = _original(ev, data) if ev["rrule"] or scope != "series" else store.wall(ev["start"])
    if scope == "this":
        if times is None or fields or people is not None or data.get("repeat") is not None:
            raise ValueError("One date can only move; change the rest from this date on, or every time.")
        if all_day != bool(ev["all_day"]):
            raise ValueError("One date cannot switch between all-day and a clock time; "
                             "change it from this date on, or every time.")
        res = store.move_occurrence(eid, orig, to_ev(times[0]), to_ev(times[1]), who=WHO)
        return {"ok": True, "change": res["change"]}
    start = end = None
    if times is not None:
        start, end = to_ev(times[0]), to_ev(times[1])
        if scope == "series" and ev["rrule"]:
            delta = start - orig
            first = store.wall(ev["start"])
            start, end = first + delta, first + delta + (end - start)
    rule = _rule(data, start or orig)
    if rule is not None:
        fields["rrule"] = rule[0]
    if scope == "this_and_later" and ev["rrule"]:
        res = store.change_from(eid, orig, who=WHO, start=start, end=end, people=people, alerts=alerts,
                                all_day=all_day, **fields)
    else:
        res = store.change_series(eid, who=WHO, start=start, end=end, people=people, alerts=alerts,
                                  all_day=all_day, **fields)
    return {"ok": True, "change": res["change"]}


def cancel_event(eid: int, data: dict) -> dict:
    ev = _event(eid)
    scope = data.get("scope") or "this"
    if scope == "series":
        res = store.end_series(eid, store.wall(ev["start"]), who=WHO)
    elif scope == "this_and_later":
        res = store.end_series(eid, _original(ev, data), who=WHO)
    else:
        res = store.cancel_occurrence(eid, _original(ev, data), who=WHO)
    return {"ok": True, "change": res["change"]}


def delete_event(eid: int) -> dict:
    _event(eid)
    return {"ok": True, "change": store.delete_event(eid, who=WHO)["change"]}


def undo(hid: int) -> dict:
    res = store.undo(hid, who=WHO)
    return {"ok": True, "change": res["change"], "summary": res["summary"]}


def add_person(data: dict) -> dict:
    aliases = data.get("aliases") or []
    if not isinstance(aliases, list) or any(not isinstance(a, str) for a in aliases):
        raise ValueError("aliases must be a list of names")
    row = store.add_person(_text(data, "name", 60) or "", aliases, key=_text(data, "key", 32) or None)
    return {"ok": True, "person": row}


def follow(person: str, data: dict) -> dict:
    known = {r["person"] for r in store.roster()}
    target = data.get("follows")
    if person not in known or target not in known or person == target:
        raise LookupError("Both people must be on the calendar, and different.")
    store.follow(person, target, on=data.get("on", True) is not False)
    return {"ok": True}


def router() -> APIRouter:
    api = APIRouter()

    @api.get("/calendar/{name}.ics")
    async def ics_feed(name: str):
        """`house.ics` is everything; `<person>.ics` is that person's events and the whole house's."""
        if name == "house":
            person = None
        elif store.valid_key(name) and name in {r["person"] for r in await asyncio.to_thread(store.roster)}:
            person = name
        else:
            return JSONResponse({"error": "no such calendar"}, status_code=404)
        text = await asyncio.to_thread(calendar_ics.feed, person)
        return Response(text, media_type="text/calendar; charset=utf-8",
                        headers={"Cache-Control": "no-cache",
                                 "Content-Disposition": f'inline; filename="{name}.ics"'})

    async def run(fn, *args):
        try:
            out = await asyncio.to_thread(fn, *args)
        except LookupError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=404)
        except (ValueError, TypeError) as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=409)
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    async def guarded(request: Request, fn, *args):
        try:
            data = await body_json(request, HEADER, "change the calendar")
        except (ValueError, json.JSONDecodeError) as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=409)
        return await run(fn, *args, data)

    @api.get("/api/calendar")
    async def calendar_week(start: str | None = None, days: int = 7, person: str | None = None):
        """The view's window: occurrences, the roster and the last changes. Reads only."""
        return await run(week, start, days, person)

    @api.get("/api/calendar/events/{eid}")
    async def calendar_event(eid: int):
        def one():
            return {"event": _event_json(_event(eid)), "history": store.history(20, eid=eid)}
        return await run(one)

    @api.post("/api/calendar/events")
    async def calendar_add(request: Request):
        return await guarded(request, add_event)

    @api.post("/api/calendar/events/{eid}/change")
    async def calendar_change(eid: int, request: Request):
        return await guarded(request, change_event, eid)

    @api.post("/api/calendar/events/{eid}/cancel")
    async def calendar_cancel(eid: int, request: Request):
        return await guarded(request, cancel_event, eid)

    @api.post("/api/calendar/events/{eid}/delete")
    async def calendar_delete(eid: int, request: Request):
        """A hard delete, by a person in the app. Still in history, so still undoable."""
        return await guarded(request, lambda _data: delete_event(eid))

    @api.post("/api/calendar/undo/{hid}")
    async def calendar_undo(hid: int, request: Request):
        return await guarded(request, lambda _data: undo(hid))

    @api.post("/api/calendar/people")
    async def calendar_people(request: Request):
        return await guarded(request, add_person)

    @api.post("/api/calendar/people/{person}/follow")
    async def calendar_follow(person: str, request: Request):
        return await guarded(request, follow, person)

    return api
