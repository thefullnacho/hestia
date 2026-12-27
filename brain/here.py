"""A place tag: tap it, and see the one open thing Hestia would have mentioned there.

This is the first step of deciding when Hestia may interrupt someone, and it sends nothing. A
tag on a machine opens `/here?token=...&p=<place>`. Code picks the oldest open item labelled for
that place, the person answers useful, not now or wrong item, and both are logged. The score
says whether the picks are good enough to be worth a message later.

No model anywhere in this file. What is open, how old it is and where it belongs are rows and
comparisons.

What counts as open at a place:
  - a queue row or an active goal's undone step with `@<place>` written anywhere in it
  - maintenance due on an asset whose name or alias is the place, or whose attrs carry
    `{"place": "<place>"}`

Reminders are left out on purpose: they have a time the person chose and fire on their own.

A second tap within VISIT_MIN is the same visit and shows the same pick, so finishing one thing
never brings up the next. An answered item rests for REST_DAYS, and "wrong item" retires it for
that place. Rows are written only by a tap, and nothing else reads them as a location.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re

import nfc
import records_store as store

VISIT_MIN = 15
REST_DAYS = 3
SCORE_OF = 10           # the first picks answered are the test
PASS_USEFUL = 7
PASS_WRONG = 1
ANSWERS = {"useful": "Useful", "not_now": "Not now", "wrong": "Wrong item"}

_LABEL = re.compile(r"(?<![\w@.])@([a-z0-9][a-z0-9-]*)", re.IGNORECASE)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS here_taps (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,
  place TEXT NOT NULL,
  item_key TEXT,                   -- null: nothing was open there
  title TEXT,
  source TEXT,                     -- queue | goal | maintenance
  age_days INTEGER,
  open_count INTEGER NOT NULL,     -- how many items the pick was chosen from
  answer TEXT,                     -- useful | not_now | wrong, null until answered
  answered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_here_taps_place ON here_taps(place, id);
"""
_ready: set[str] = set()


def _conn():
    c = store._conn()
    key = str(store.DB_PATH)
    if key not in _ready:
        c.executescript(_SCHEMA)
        _ready.add(key)
    return c


def labels(text: str) -> set[str]:
    return {m.lower() for m in _LABEL.findall(text or "")}


def _unlabel(text: str) -> str:
    return re.sub(r"\s+", " ", _LABEL.sub("", text)).strip(" .:;,")


def _age(since: str, today: dt.date) -> int:
    return max(0, (today - dt.date.fromisoformat(since[:10])).days)


# ----- what is open at a place -------------------------------------------------

def _queue(place: str, now: dt.datetime) -> list[dict]:
    import board
    return [{"key": r["key"], "title": _unlabel(r["title"]), "source": "queue", "age": r["age"]}
            for r in board.read_queue(now.date())
            if place in labels(r["line"]) and "later" not in r]


def _goal_steps(place: str, now: dt.datetime) -> list[dict]:
    import goals_store
    return [{"key": f"goal:{s['id']}", "title": _unlabel(s["text"]), "source": "goal",
             "age": _age(g["approved_at"] or g["created_at"], now.date())}
            for g in goals_store.goals(("active",)) for s in g["steps"]
            if not s["done_at"] and place in labels(s["text"])]


def machines(place: str) -> set[str]:
    """Names of the assets that live at this place."""
    words = set(place.split("-"))
    with _conn() as c:
        rows = c.execute("SELECT id, name, attrs FROM entities WHERE kind='asset'").fetchall()
        aliased = {r["entity_id"] for r in c.execute("SELECT alias, entity_id FROM aliases")
                   if nfc.position_slug(r["alias"]) == place}
    return {e["name"] for e in ({**dict(r), "attrs": json.loads(r["attrs"] or "{}")} for r in rows)
            if e["id"] in aliased or words <= set(nfc.position_slug(e["name"]).split("-"))
            or nfc.position_slug(str(e["attrs"].get("place") or "")) == place}


def _maintenance(place: str, now: dt.datetime) -> list[dict]:
    here = machines(place)
    out = []
    for a in store.due_assets(now.replace(tzinfo=None)) if here else []:
        if a["name"] not in here:
            continue
        if a.get("due_date"):
            age = _age(a["due_date"], now.date())
        else:       # days past due; never serviced has no date to count from
            age = max(0, (a["days_since"] or 0) - (a["interval_days"] or 0))
        out.append({"key": f"maintenance:{a['name']}", "title": f"{a['name']}: service due, {a['schedule']}",
                    "source": "maintenance", "age": age})
    return out


_SOURCES = {"the queue": ("chores", _queue), "goals": ("goals", _goal_steps),
            "maintenance": ("records", _maintenance)}


def open_items(place: str, now: dt.datetime) -> tuple[list[dict], list[str]]:
    """(open items, oldest first; the sources that could not be read). A source fails alone, and
    the page says so: "nothing open" must never mean "could not look"."""
    import modules
    items, failed = [], []
    for name, (module, source) in _SOURCES.items():
        if not modules.module_on(module):
            continue
        try:
            items += source(place, now)
        except Exception as e:  # noqa: BLE001 - one broken source must not hide the others
            print(f"[here] {name} failed: {type(e).__name__}: {e}", flush=True)
            failed.append(name)
    items.sort(key=lambda i: -i["age"])     # stable: queue, goals, maintenance on a tie
    return items, failed


# ----- the tap and the answer ----------------------------------------------------

def _resting(c, place: str, now: dt.datetime) -> set[str]:
    since = (now - dt.timedelta(days=REST_DAYS)).isoformat(timespec="seconds")
    return {r["item_key"] for r in c.execute(
        "SELECT item_key FROM here_taps WHERE place=? AND (answer='wrong' OR "
        "(answer IS NOT NULL AND answered_at>?))", (place, since))}


def tap(place: str, now: dt.datetime | None = None) -> dict:
    """Record a tap and return its row, plus `failed` sources. Same visit, same row."""
    now = now or dt.datetime.now()
    items, failed = open_items(place, now)
    with _conn() as c:
        c.execute("BEGIN IMMEDIATE")
        # Only a tap that showed something holds the visit: after "nothing open", a row labelled
        # a minute later should show up.
        last = c.execute("SELECT * FROM here_taps WHERE place=? AND ts>? AND item_key IS NOT NULL "
                         "ORDER BY id DESC LIMIT 1",
                         (place, (now - dt.timedelta(minutes=VISIT_MIN)).isoformat(timespec="seconds"))).fetchone()
        if last:
            return {**dict(last), "failed": failed}
        resting = _resting(c, place, now)
        ready = [i for i in items if i["key"] not in resting]
        pick = ready[0] if ready else {}
        tid = c.execute(
            "INSERT INTO here_taps(ts,place,item_key,title,source,age_days,open_count) VALUES(?,?,?,?,?,?,?)",
            (now.isoformat(timespec="seconds"), place, pick.get("key"), pick.get("title"),
             pick.get("source"), pick.get("age"), len(ready))).lastrowid
        return {**dict(c.execute("SELECT * FROM here_taps WHERE id=?", (tid,)).fetchone()), "failed": failed}


def answer(tap_id: int, choice: str, now: dt.datetime | None = None) -> dict:
    """Record what the person thought of a pick. A second answer replaces the first (a mis-tap)."""
    if choice not in ANSWERS:
        raise ValueError(f"'{choice}' is not one of the answers.")
    now = now or dt.datetime.now()
    with _conn() as c:
        done = c.execute("UPDATE here_taps SET answer=?, answered_at=? WHERE id=? AND item_key IS NOT NULL",
                         (choice, now.isoformat(timespec="seconds"), tap_id)).rowcount
        if not done:
            raise LookupError("That tap is not on record.")
        return dict(c.execute("SELECT * FROM here_taps WHERE id=?", (tap_id,)).fetchone())


def score(place: str) -> dict:
    """The first SCORE_OF answered picks at a place, and whether they clear the bar."""
    with _conn() as c:
        got = [r["answer"] for r in c.execute(
            "SELECT answer FROM here_taps WHERE place=? AND answer IS NOT NULL ORDER BY id LIMIT ?",
            (place, SCORE_OF))]
    useful, wrong = got.count("useful"), got.count("wrong")
    return {"answered": len(got), "useful": useful, "wrong": wrong, "done": len(got) >= SCORE_OF,
            "passed": len(got) >= SCORE_OF and useful >= PASS_USEFUL and wrong <= PASS_WRONG}


# ----- the page --------------------------------------------------------------------

_CSS = """
  .pick { font-size: 1.7rem; line-height: 1.3; margin: 24px 0 8px; overflow-wrap: anywhere; }
  .quiet { background: #2a3036; color: #eee; margin-top: 12px; }
"""


def _score_line(place: str) -> str:
    s = score(place)
    if not s["answered"]:
        return ""
    line = f"{s['useful']} of {s['answered']} useful, {s['wrong']} wrong."
    if s["done"]:
        line += " That clears the bar." if s["passed"] else " That does not clear the bar."
    else:
        line += f" {SCORE_OF - s['answered']} to go."
    return f'<div class="due meta">{line}</div>'


def _head(place: str) -> str:
    return f'<h1>While you\'re here</h1><div class="subject">{html.escape(place.replace("-", " "))}</div>'


def tap_page(place_name: str, token: str, now: dt.datetime | None = None) -> tuple[str, int]:
    """Render the pick for a scanned tag. Returns (html, status)."""
    place = nfc.position_slug(place_name or "")
    if not place:
        return nfc.error_page("Tag URL is missing the place, 'p'.", "400"), 400
    t = tap(place, now)
    body = _head(place)
    if t["failed"]:
        body += f'<div class="warn">Could not read {html.escape(" or ".join(t["failed"]))}.</div>'
    if not t["item_key"]:
        safe = html.escape(place)
        body += '<div class="pick">Nothing here.</div>'
        body += f'<div class="meta">Write @{safe} in a queue row or a goal step to have it show up.</div>'
        if not machines(place):
            body += (f'<div class="meta">No machine in records is called {safe}, so maintenance '
                     f'was not checked.</div>')
    else:
        days = t["age_days"]
        age = "" if days is None else ("new today" if days == 0 else f"{days} day{'s' if days != 1 else ''}")
        where = {"queue": "queue", "goal": "goal step", "maintenance": "maintenance"}[t["source"]]
        body += f'<div class="pick">{html.escape(t["title"])}</div>'
        body += f'<div class="meta">{where}{", " + age if age else ""}</div>'
        if t["answer"]:
            body += f'<div class="meta">You said: {ANSWERS[t["answer"]].lower()}. That\'s all for this visit.</div>'
        else:
            body += (f'<form method="post" action="/here/answer">'
                     f'<input type="hidden" name="token" value="{html.escape(token)}">'
                     f'<input type="hidden" name="tap" value="{t["id"]}">')
            for value, label in ANSWERS.items():
                quiet = "" if value == "useful" else ' class="quiet"'
                body += f'<button type="submit" name="answer" value="{value}"{quiet}>{label}</button>'
            body += "</form>"
    return nfc.page(body + _score_line(place), extra_css=_CSS), 200


def answer_page(tap_id: str, choice: str) -> tuple[str, int]:
    try:
        t = answer(int(tap_id), choice)
    except LookupError as e:
        return nfc.error_page(html.escape(str(e)), "404"), 404
    except ValueError:
        return nfc.error_page("That answer could not be read. Nothing was saved.", "400"), 400
    note = {"useful": "The item stays open until you close it where it lives.",
            "not_now": f"It can come up again in {REST_DAYS} days.",
            "wrong": "It won't come up here again."}[choice]
    return nfc.page(f'{_head(t["place"])}<div class="pick">Saved: {ANSWERS[choice].lower()}.</div>'
                    f'<div class="meta">{note}</div>{_score_line(t["place"])}', extra_css=_CSS), 200
