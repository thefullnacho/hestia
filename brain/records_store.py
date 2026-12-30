"""Structured records — Hestia's relational substrate (SQLite, local on the box).

The markdown memory (memory_store) holds soft facts and preferences. THIS holds the
structured, relational, time-stamped stuff that freeform notes can't serve: entities
(people, pets, places, species, assets) with aliases + relations, and a single events
log that powers wildlife sightings, chore logging, health records, and — read
backwards — service reminders.

The whole design rests on two ideas:
  1. ENTITIES are canonical, with aliases — so "Momo", "the oldest dog" resolve to one
     record everything else points at. (The thing that's expensive to retrofit.)
  2. EVENTS are uniform: (when, kind, subject-entity, action, detail, location, attrs).
     A sighting, a mowed lawn, and a vaccination are the same shape; a reminder is just
     "how long since the last event of this kind for this asset?".

Zero-ops: one file, created on first use. Env: HESTIA_DB.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sqlite3

import config

DB_PATH = config.DB_PATH

# default entity kind to mint when a log's subject doesn't exist yet, per event kind
_SUBJECT_KIND = {"sighting": "species", "chore": "asset", "health": "pet"}

# Event kinds that mean "this asset was serviced" and so restart its interval clock, read by
# due_assets(). An allowlist, not a denylist, because the failure directions are not symmetric:
# an unlisted kind leaves the asset showing as due (visible, annoying, safe), while a kind that
# wrongly counts as service makes it go quiet in the briefing and never come back. A photo of
# the mower is not an oil change, and neither is an NFC use-tap.
_SERVICE_KINDS = ("chore", "service")

# A maintained asset taken out of use (window ACs in winter) has its reminders paused by one event
# and resumed by another, so the newest of the two is the state and the log keeps the history.
PAUSE_KIND, RESUME_KIND = "maintenance_pause", "maintenance_resume"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,
  name TEXT NOT NULL,
  attrs TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aliases (
  alias TEXT PRIMARY KEY,          -- lowercased; resolves to an entity
  entity_id INTEGER NOT NULL REFERENCES entities(id)
);
CREATE TABLE IF NOT EXISTS relations (
  id INTEGER PRIMARY KEY,
  from_id INTEGER NOT NULL REFERENCES entities(id),
  rel TEXT NOT NULL,               -- sire | dam | owns | parent | ...
  to_id INTEGER NOT NULL REFERENCES entities(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,                -- when it happened (provenance)
  kind TEXT NOT NULL,             -- sighting | chore | health | note | ...
  entity_id INTEGER REFERENCES entities(id),
  action TEXT,                     -- mowed | observed | vaccinated | ...
  detail TEXT,
  location TEXT,
  attrs TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL         -- when logged
);
CREATE TABLE IF NOT EXISTS reminders (
  id INTEGER PRIMARY KEY,
  due_at TEXT NOT NULL,            -- ISO local time to fire the push
  text TEXT NOT NULL,             -- what to remind the user about
  created_at TEXT NOT NULL,
  fired_at TEXT,                   -- null until the timer pushes it (then provenance)
  announce INTEGER NOT NULL DEFAULT 0, -- 1 = also speak it on Assist satellites, not just the phone
  person TEXT                      -- who it is for; null = the default phone (REMINDER_NOTIFY)
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_entities_name ON entities(name);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(due_at);
CREATE TABLE IF NOT EXISTS entity_history (  -- every change upsert_entity makes, so one can be undone
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  who TEXT NOT NULL,
  source TEXT NOT NULL,            -- told | inferred | undo
  why TEXT NOT NULL DEFAULT '',    -- the evidence behind an inferred write
  entity_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  created INTEGER NOT NULL,        -- 1 when this change made the entity
  changes TEXT NOT NULL,           -- {attr: {"before": v, "after": v}}; a missing side = not set
  aliases TEXT NOT NULL,           -- aliases this change added
  undone_at TEXT,
  undone_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_entity_history ON entity_history(entity_id);
CREATE TABLE IF NOT EXISTS inferred (  -- guesses, never facts: inferred.py owns this table
  id INTEGER PRIMARY KEY,
  who TEXT NOT NULL,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  field TEXT NOT NULL,             -- '' = the thing exists; else one attribute
  value TEXT NOT NULL,
  evidence TEXT NOT NULL,          -- JSON [{"day", "said"}], newest last
  first_at TEXT NOT NULL,
  last_at TEXT NOT NULL,
  status TEXT NOT NULL,            -- inferred | kept | confirmed | corrected | undone | dropped | faded
  reason TEXT NOT NULL DEFAULT '', -- why the review settled it
  change_id INTEGER,               -- the entity_history row that kept it
  reviewed_at TEXT,
  question TEXT,                   -- a follow-up held until the thing comes up again
  asked INTEGER NOT NULL DEFAULT 0,
  asked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_inferred_status ON inferred(status);
CREATE TABLE IF NOT EXISTS model_jobs (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,              -- which finisher takes the answer (model_jobs.FINISHERS)
  key TEXT,                        -- a newer job with the same kind+key replaces a waiting one
  request TEXT NOT NULL,           -- JSON: messages and completion options
  context TEXT NOT NULL,           -- JSON: what the finisher needs besides the answer
  status TEXT NOT NULL,            -- pending, done, failed, superseded, expired
  attempts INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  finished_at TEXT,
  error TEXT
);
CREATE INDEX IF NOT EXISTS idx_model_jobs_status ON model_jobs(status, created_at);
CREATE TABLE IF NOT EXISTS phone_push (
  device TEXT PRIMARY KEY,         -- a name from phone.py's devices
  token TEXT,                      -- its APNs device token (hex), NULL once Apple says it is gone
  registered_at TEXT,
  last_push_at TEXT,               -- the last content-free ping (push.py), for the debounce
  last_seen_at TEXT,               -- the app's last socket hello or goodbye
  connected_pid INTEGER,           -- the brain process holding its socket open, NULL when closed
  env TEXT                         -- the token's APNs host: development or production, NULL = box default
);
"""


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


_schema_ready: set[str] = set()  # DB paths initialized this process (keyed: tests swap DB_PATH)


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    new = not DB_PATH.exists()
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=5000")  # brain + timers share the file; wait out brief locks
    if new or str(DB_PATH) not in _schema_ready:
        # Once per process+path, not per connect (audit #10): re-running the DDL was wasted
        # hot-path work, and WAL lets the timer processes read while the brain writes.
        # journal_mode persists in the file; asserting it on first connect heals a restored copy.
        c.executescript(_SCHEMA)
        c.execute("PRAGMA journal_mode=WAL")
        # Lightweight migration: reminders.announce was added after the table shipped, so a DB
        # created earlier won't have it. ALTER is idempotent-by-catch — it errors only if the
        # column is already there, which we ignore. Runs once per process+path, same as the DDL.
        for table, column in (("reminders", "announce INTEGER NOT NULL DEFAULT 0"),
                              ("reminders", "person TEXT"),
                              ("phone_push", "env TEXT")):
            try:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
            except sqlite3.OperationalError:
                pass  # column already exists
        _schema_ready.add(str(DB_PATH))
    # The records DB holds people, pets, and locations — keep it owner-only (audit #9).
    # Enforce on creation and self-heal if a restore/copy ever widened the mode.
    if new or (DB_PATH.stat().st_mode & 0o777) != 0o600:
        os.chmod(DB_PATH, 0o600)
    return c


def _row_entity(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "kind": r["kind"], "name": r["name"], "attrs": json.loads(r["attrs"] or "{}")}


# ----- entities ------------------------------------------------------------

def upsert_entity(kind: str, name: str, aliases: list[str] | None = None,
                  attrs: dict | None = None, *, source: str = "told", who: str | None = None,
                  why: str = "", exact: bool = False) -> dict:
    """Create or update an entity (merging attrs); register its name + aliases.

    Whatever changed is written to entity_history in the same transaction, so undo_change() can
    take it back. `source` is 'told' (a person said it, as far as the calling window reports) or
    'inferred'. A told write also settles what was only inferred about the same thing. `exact`
    skips the loose name match, for callers nobody is watching."""
    with _conn() as c:
        c.execute("BEGIN IMMEDIATE")
        return _upsert(c, kind, name, aliases, attrs, source, who, why, exact)


def _upsert(c: sqlite3.Connection, kind: str, name: str, aliases: list[str] | None, attrs: dict | None,
            source: str, who: str | None, why: str, exact: bool) -> dict:
    """upsert_entity inside a caller's transaction."""
    existing = resolve(name, conn=c, kind=kind if exact else None)
    created = not (existing and existing["kind"] == kind)
    old = {} if created else existing["attrs"]
    merged = {**old, **(attrs or {})}
    if created:
        eid = c.execute("INSERT INTO entities(kind,name,attrs,created_at) VALUES(?,?,?,?)",
                        (kind, name, json.dumps(merged), _now())).lastrowid
    else:
        eid = existing["id"]
        c.execute("UPDATE entities SET attrs=? WHERE id=?", (json.dumps(merged), eid))
    added = []
    for a in {name, *(aliases or [])}:
        a = a.strip().lower()
        if a and c.execute("INSERT OR IGNORE INTO aliases(alias,entity_id) VALUES(?,?)", (a, eid)).rowcount:
            added.append(a)
    row = _row_entity(c.execute("SELECT * FROM entities WHERE id=?", (eid,)).fetchone())
    changes = {k: ({"before": old[k]} if k in old else {}) | {"after": v}
               for k, v in merged.items() if k not in old or old[k] != v}
    if created or changes or added:
        row["change"] = _record_change(c, row, source, who, why, created, changes, added)
    if source == "told":
        _settle_inferred(c, {row["name"].lower(), name.strip().lower()}, attrs or {})
    return row


def _record_change(c: sqlite3.Connection, ent: dict, source: str, who: str | None, why: str,
                   created: bool, changes: dict, aliases: list[str]) -> int:
    return c.execute(
        "INSERT INTO entity_history(at,who,source,why,entity_id,name,created,changes,aliases) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (_now(), who or config.person() or "household", source, why, ent["id"], ent["name"],
         int(created), json.dumps(changes), json.dumps(aliases))).lastrowid


def _settle_inferred(c: sqlite3.Connection, names: set[str], attrs: dict) -> None:
    """A person's word outranks a guess: matching guesses become confirmed, differing ones
    corrected, and a held question about the thing is dropped once they have described it."""
    marks = ",".join("?" * len(names))
    for r in c.execute(f"SELECT id,field,value FROM inferred WHERE lower(name) IN ({marks}) "
                       "AND status IN ('inferred','kept')", tuple(names)).fetchall():
        if r["field"] and r["field"] not in attrs:
            continue
        same = not r["field"] or str(attrs[r["field"]]).strip().casefold() == r["value"].casefold()
        c.execute("UPDATE inferred SET status=? WHERE id=?", ("confirmed" if same else "corrected", r["id"]))
    if attrs:
        c.execute(f"UPDATE inferred SET question=NULL WHERE lower(name) IN ({marks})", tuple(names))


def entity_changes(name: str | None = None, limit: int = 20) -> list[dict]:
    """Changes to entities, newest first."""
    with _conn() as c:
        q, args = "SELECT * FROM entity_history", ()
        if name:
            ent = resolve(name, conn=c)
            q, args = q + " WHERE entity_id=? OR lower(name)=lower(?)", (ent["id"] if ent else -1, name)
        rows = c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    return [{**dict(r), "changes": json.loads(r["changes"]), "aliases": json.loads(r["aliases"])} for r in rows]


def undo_change(change_id: int, who: str | None = None) -> dict:
    """Take back one change and leave everything written since alone. Refused, with nothing
    written, when a later change touched the same attribute, or when the change made the entity
    and something else now depends on it."""
    with _conn() as c:
        c.execute("BEGIN IMMEDIATE")
        return _undo(c, change_id, who or config.person() or "household")


def _undo(c: sqlite3.Connection, change_id: int, who: str) -> dict:
    """undo_change inside a caller's transaction. Everything is checked before the first write, so
    a caller may catch the refusal and carry on."""
    h = c.execute("SELECT * FROM entity_history WHERE id=?", (change_id,)).fetchone()
    if h is None:
        raise LookupError(f"No change #{change_id}.")
    if h["source"] == "undo":
        raise ValueError(f"Change #{change_id} is itself an undo.")
    if h["undone_at"]:
        raise ValueError(f"Change #{change_id} was already undone.")
    row = c.execute("SELECT * FROM entities WHERE id=?", (h["entity_id"],)).fetchone()
    if row is None:
        raise ValueError(f"{h['name']} is no longer on record.")
    ent, changes, aliases = _row_entity(row), json.loads(h["changes"]), json.loads(h["aliases"])
    attrs = dict(ent["attrs"])
    for k, ch in changes.items():
        if k not in attrs or attrs[k] != ch["after"]:
            raise ValueError(f"{ent['name']}'s {k} changed after #{change_id}; undo the later change first.")
        if "before" in ch:
            attrs[k] = ch["before"]
        else:
            del attrs[k]
    if h["created"]:
        if _entity_in_use(c, ent["id"], change_id) or attrs:
            raise ValueError(f"{ent['name']} has other records now, so #{change_id} can't be undone whole.")
        c.execute("DELETE FROM aliases WHERE entity_id=?", (ent["id"],))
        c.execute("DELETE FROM entities WHERE id=?", (ent["id"],))
    else:
        c.execute("UPDATE entities SET attrs=? WHERE id=?", (json.dumps(attrs), ent["id"]))
        for a in aliases:
            c.execute("DELETE FROM aliases WHERE alias=? AND entity_id=?", (a, ent["id"]))
    back = {k: ({"before": ch["after"]} | ({"after": ch["before"]} if "before" in ch else {}))
            for k, ch in changes.items()}
    _record_change(c, ent, "undo", who, f"undid #{change_id}", False, back, [])
    c.execute("UPDATE entity_history SET undone_at=?, undone_by=? WHERE id=?", (_now(), who, change_id))
    c.execute("UPDATE inferred SET status='undone' WHERE change_id=?", (change_id,))
    return {"undid": change_id, "name": ent["name"], "removed": bool(h["created"])}


def _entity_in_use(c: sqlite3.Connection, eid: int, change_id: int) -> bool:
    if c.execute("SELECT 1 FROM events WHERE entity_id=? UNION ALL "
                 "SELECT 1 FROM relations WHERE from_id=? OR to_id=? UNION ALL "
                 "SELECT 1 FROM entity_history WHERE entity_id=? AND id!=? AND undone_at IS NULL AND source!='undo'",
                 (eid, eid, eid, eid, change_id)).fetchone():
        return True
    docs = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='house_docs'").fetchone()
    return bool(docs and c.execute("SELECT 1 FROM house_docs WHERE about_id=?", (eid,)).fetchone())


# Filler words stripped before the kind-scoped fuzzy match below, so a spoken "the hot pepper
# bed" reduces to its content words ("hot", "pepper") before comparing against candidate names.
_FUZZY_STOPWORDS = {"the", "a", "an", "bed", "beds", "zone", "round", "area"}


def _fuzzy_kind_match(c: sqlite3.Connection, name: str, kind: str) -> dict | None:
    """Token-substring match scoped to `kind`: every significant word of `name` (stopwords
    stripped) must appear somewhere in a candidate's name. Handles a spoken reference like 'the
    hot pepper bed' matching the canonical 'Hot Peppers Round Bed' despite the missing word and
    the plural mismatch — a plain substring check would fail both directions. Ambiguous (more
    than one candidate matches, or nothing is left after stopwords) returns None, so the caller
    falls back to minting (with its own 'wasn't a known bed' warning) rather than guessing wrong."""
    tokens = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if t not in _FUZZY_STOPWORDS]
    if not tokens:
        return None
    rows = c.execute("SELECT * FROM entities WHERE kind=?", (kind,)).fetchall()
    hits = [r for r in rows if all(t in r["name"].lower() for t in tokens)]
    return _row_entity(hits[0]) if len(hits) == 1 else None


def resolve(name: str, conn: sqlite3.Connection | None = None,
            kind: str | None = None, fuzzy: bool = False) -> dict | None:
    """Find an entity by alias (exact, case-insensitive) or fuzzy name match.

    Pass `kind` to scope the lookup to one entity kind and match ONLY on an exact handle — an
    alias of that kind, or an exact (case-insensitive) name. This is the auto-mint guard: a name
    typed into a Shortcut is deliberate, so a brand-new subject mints cleanly instead of
    false-attaching by substring — a new wildlife 'Park' won't grab the 'Park/Orchard Zone' place,
    a new pup 'Lil'/'Bo' won't grab 'Lily'/'Bodhi'. Called without `kind` (the conversational
    path), behaviour is unchanged: alias-exact, then loosely fuzzy so 'the beets bed' still matches.

    Pass `kind` AND `fuzzy=True` for a middle ground: the exact-handle match is tried first (as
    always), and only on a miss does it fall back to the stopword-stripped token match above —
    still scoped to `kind` so it can't cross-attach to an unrelated entity, but tolerant of a
    colloquial phrasing that isn't a byte-for-byte alias. Used by harvest logging, where a spoken
    bed name is common but exact-only matching was silently forcing a mint-or-guess choice."""
    own = conn is None
    c = conn or _conn()
    try:
        key = (name or "").strip().lower()
        if not key:
            return None
        a = c.execute("SELECT entity_id FROM aliases WHERE alias=?", (key,)).fetchone()
        if a:
            ent = _row_entity(c.execute("SELECT * FROM entities WHERE id=?", (a["entity_id"],)).fetchone())
            # An alias is an intentional handle — honor it, unless we're minting a different kind
            # (then fall through to a kind-scoped match so we don't cross-attach domains).
            if kind is None or (ent and ent["kind"] == kind):
                return ent
        if kind is None:
            r = c.execute("SELECT * FROM entities WHERE name LIKE ? ORDER BY length(name) LIMIT 1",
                          (f"%{name}%",)).fetchone()
            return _row_entity(r) if r else None
        # kind-scoped mint guard: exact name within the kind only — no substring match, so a new
        # subject mints rather than gluing onto a longer existing name.
        r = c.execute("SELECT * FROM entities WHERE kind=? AND name=? COLLATE NOCASE LIMIT 1",
                      (kind, name)).fetchone()
        if r:
            return _row_entity(r)
        return _fuzzy_kind_match(c, name, kind) if fuzzy else None
    finally:
        if own:
            c.close()


def _resolve_or_create(c: sqlite3.Connection, name: str, kind: str,
                       strict: bool = False, fuzzy: bool = False) -> int:
    """Find an entity by name, or mint it with `kind`. When `strict`, the lookup is scoped to
    `kind` and prefers an exact name match (see resolve()), so the auto-mint path won't
    cross-attach a new subject to an unrelated entity. Loose by default for the other callers.
    `fuzzy` (only meaningful alongside `strict`) allows a kind-scoped token match on an exact miss."""
    e = resolve(name, conn=c, kind=kind if strict else None, fuzzy=fuzzy)
    if e:
        return e["id"]
    cur = c.execute("INSERT INTO entities(kind,name,attrs,created_at) VALUES(?,?,?,?)",
                    (kind, name, "{}", _now()))
    c.execute("INSERT OR IGNORE INTO aliases(alias,entity_id) VALUES(?,?)", (name.strip().lower(), cur.lastrowid))
    return cur.lastrowid


def add_relation(from_name: str, rel: str, to_name: str) -> str:
    with _conn() as c:
        fid = _resolve_or_create(c, from_name, "thing")
        tid = _resolve_or_create(c, to_name, "thing")
        c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,?,?,?)",
                  (fid, rel, tid, _now()))
    return f"Linked {from_name} —{rel}→ {to_name}."


# ----- events --------------------------------------------------------------

def log_event(kind: str, subject: str | None = None, action: str | None = None,
              detail: str | None = None, location: str | None = None,
              ts: str | None = None, attrs: dict | None = None,
              subject_kind: str | None = None, strict_subject: bool = False,
              fuzzy_subject: bool = False) -> dict:
    """Record one timestamped event. Auto-creates the subject entity if new. Set `strict_subject`
    to scope that auto-create to `subject_kind` and prefer an exact match (used by the photo
    intake so a new subject mints cleanly instead of false-attaching across kinds). Set
    `fuzzy_subject` alongside it to allow a kind-scoped token match on an exact miss (used by
    harvest logging, where a colloquial bed name is common and exact-only was forcing a
    mint-or-guess choice)."""
    with _conn() as c:
        eid = None
        created = False
        if subject:
            skind = subject_kind or _SUBJECT_KIND.get(kind, "thing")
            # Did the subject already exist? Mirror _resolve_or_create's lookup so `created`
            # tells the caller a brand-new entity was minted (a likely typo'd/compound subject)
            # instead of attaching to an existing record — caught loudly at the photo intake.
            created = resolve(subject, conn=c, kind=skind if strict_subject else None,
                              fuzzy=fuzzy_subject) is None
            eid = _resolve_or_create(c, subject, skind, strict=strict_subject, fuzzy=fuzzy_subject)
        when = ts or _now()
        cur = c.execute(
            "INSERT INTO events(ts,kind,entity_id,action,detail,location,attrs,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (when, kind, eid, action, detail, location, json.dumps(attrs or {}), _now()))
        return {"id": cur.lastrowid, "subject": subject, "kind": kind, "created": created, "ts": when}


# domain (from the photo Shortcut) -> the entity kind to mint the subject as if it's new.
# pet=puppy/dog, garden=a bed/zone/plant (place), wildlife=a species sighting, asset=a thing.
_PHOTO_DOMAIN_KIND = {"pet": "pet", "garden": "place", "wildlife": "species", "asset": "asset"}


def attach_photo(subject: str, path: str, caption: str | None = None,
                 domain: str = "pet") -> dict:
    """Record a photo against a named entity. Reuses log_event, so the subject resolves to an
    existing entity (the pup, the bed) or is minted with the domain's kind if new. The image
    lives on disk at `path`; the event carries the reference. Returns {id, subject, kind}."""
    kind = _PHOTO_DOMAIN_KIND.get(domain, "thing")
    return log_event("photo", subject=subject, action="photographed", detail=caption,
                     attrs={"path": path, "domain": domain}, subject_kind=kind,
                     strict_subject=True)


def add_birth(name: str, dam: str | None = None, sire: str | None = None,
              born: str | None = None, litter: str | None = None,
              attrs: dict | None = None) -> dict:
    """Record a newborn properly: pup = a pet entity, linked to dam/sire + its litter.

    The litter is identified by (dam, sire, whelp-date): the first pup of the day creates
    it, later pups the same day join it. Litter puppy count is derived from the actual
    pups, so progeny totals stay correct without manual counting.
    """
    born = born or _now()
    dob = born[:10]
    attrs = attrs or {}
    with _conn() as c:
        dam_id = _resolve_or_create(c, dam, "pet") if dam else None
        sire_id = _resolve_or_create(c, sire, "pet") if sire else None
        # find-or-create the litter
        if litter:
            lit_id = _resolve_or_create(c, litter, "litter")
        else:
            lit_id = None
            for r in c.execute("SELECT id,attrs FROM entities WHERE kind='litter'").fetchall():
                la = json.loads(r["attrs"] or "{}")
                if (la.get("whelp_date") == dob
                        and (la.get("dam") or "").lower() == (dam or "").lower()
                        and (la.get("sire") or "").lower() == (sire or "").lower()):
                    lit_id = r["id"]; break
            if lit_id is None:
                lname = f"Litter {dob} ({dam} x {sire})" if dam and sire else f"Litter {dob}"
                lit_id = c.execute("INSERT INTO entities(kind,name,attrs,created_at) VALUES(?,?,?,?)",
                                   ("litter", lname, json.dumps({"whelp_date": dob, "dam": dam, "sire": sire, "puppies": 0}), _now())).lastrowid
                c.execute("INSERT OR IGNORE INTO aliases(alias,entity_id) VALUES(?,?)", (lname.lower(), lit_id))
                if dam_id:
                    c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,'dam',?,?)", (lit_id, dam_id, _now()))
                if sire_id:
                    c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,'sire',?,?)", (lit_id, sire_id, _now()))
        # create the pup
        pup_id = c.execute("INSERT INTO entities(kind,name,attrs,created_at) VALUES(?,?,?,?)",
                           ("pet", name, json.dumps({"role": "puppy", "dob": dob, **attrs}), _now())).lastrowid
        c.execute("INSERT OR IGNORE INTO aliases(alias,entity_id) VALUES(?,?)", (name.strip().lower(), pup_id))
        if dam_id:
            c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,'dam',?,?)", (pup_id, dam_id, _now()))
        if sire_id:
            c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,'sire',?,?)", (pup_id, sire_id, _now()))
        c.execute("INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,'pup',?,?)", (lit_id, pup_id, _now()))
        # derive litter size from actual pups
        cnt = c.execute("SELECT COUNT(*) n FROM relations WHERE from_id=? AND rel='pup'", (lit_id,)).fetchone()["n"]
        lrow = c.execute("SELECT name,attrs FROM entities WHERE id=?", (lit_id,)).fetchone()
        la = json.loads(lrow["attrs"] or "{}"); la["puppies"] = cnt
        c.execute("UPDATE entities SET attrs=? WHERE id=?", (json.dumps(la), lit_id))
        c.execute("INSERT INTO events(ts,kind,entity_id,action,detail,attrs,created_at) VALUES(?,?,?,?,?,?,?)",
                  (born, "birth", pup_id, "born", (f"{dam} x {sire}" if dam and sire else None), json.dumps(attrs), _now()))
        return {"pup": name, "litter": lrow["name"], "litter_size": cnt}


# ----- harvest ---------------------------------------------------------------
# A harvest is structured, not prose. "harvested the snow peas today" used to land as a
# free-text note and the quantity was lost — which meant the beds had no track record and
# the almanac had nothing to compare year over year. Crop and amount are now first-class.

# Weight units, in grams. Counts and volumes are deliberately NOT converted to weight: a
# zucchini has no honest gram value, so those totals stay in their own unit class instead of
# inventing a number. Totals therefore read "12.4 lb of Tomatoes" AND "9 Zucchini", never a
# fabricated single figure.
_WEIGHT_G = {"g": 1.0, "gram": 1.0, "grams": 1.0,
             "kg": 1000.0, "kilo": 1000.0, "kilos": 1000.0, "kilogram": 1000.0,
             "kilograms": 1000.0,
             "oz": 28.3495, "ounce": 28.3495, "ounces": 28.3495,
             "lb": 453.592, "lbs": 453.592, "pound": 453.592, "pounds": 453.592}
_COUNT_UNITS = {"", "each", "ea", "count", "ct", "piece", "pieces", "head", "heads",
                "bunch", "bunches", "bulb", "bulbs", "stalk", "stalks", "ear", "ears"}
_VOLUME_UNITS = {"pint": "pint", "pints": "pint", "quart": "quart", "quarts": "quart",
                 "cup": "cup", "cups": "cup", "gallon": "gallon", "gallons": "gallon",
                 "liter": "liter", "liters": "liter", "litre": "liter", "litres": "liter",
                 "basket": "basket", "baskets": "basket"}
# Display form for weight, so "pounds"/"lbs"/"lb" all total together and read the same.
_WEIGHT_CANON = {"g": "g", "gram": "g", "grams": "g",
                 "kg": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg",
                 "oz": "oz", "ounce": "oz", "ounces": "oz",
                 "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb"}


def normalize_unit(unit: str | None) -> tuple[str, str]:
    """(unit_class, canonical_unit) for a spoken unit. Unknown units pass through as their
    own class so an odd one still totals with itself rather than being silently dropped."""
    u = (unit or "").strip().lower()
    if u in _WEIGHT_G:
        return "weight", _WEIGHT_CANON[u]
    if u in _COUNT_UNITS:
        return "count", "each"
    if u in _VOLUME_UNITS:
        return "volume", _VOLUME_UNITS[u]
    return "other", u


_WEIGHT_TOKEN = re.compile(r"(\d+(?:\.\d+)?)\s*([a-zA-Z]+)")


def _parse_compound_weight(text: str) -> tuple[float, str] | None:
    """Parse a spoken compound weight like '2 lb 7 oz' or '1 kg 200 g' into one (qty,
    canonical_unit), converted entirely to the finer unit present (oz for a lb+oz mix, g for a
    kg+g mix) rather than truncated to one term. None if fewer than two recognized weight tokens
    are found — a plain single-unit amount isn't compound, and the caller leaves it untouched."""
    parts = [(float(n), u.strip().lower()) for n, u in _WEIGHT_TOKEN.findall(text or "")
             if u.strip().lower() in _WEIGHT_G]
    if len(parts) < 2:
        return None
    grams = sum(n * _WEIGHT_G[u] for n, u in parts)
    canon_units = {_WEIGHT_CANON[u] for _, u in parts}
    fine = "oz" if "lb" in canon_units else "g" if "kg" in canon_units else next(iter(canon_units))
    return round(grams / _WEIGHT_G[fine], 2), fine


def parse_qty_unit(qty: float | str, unit: str | None) -> tuple[float, str | None]:
    """Resolve a harvest amount that may not land cleanly in the schema's plain qty+unit shape —
    voice transcription of a mixed weight ('2 lb 7 oz') can turn up as a compound string in
    either field. Joins both into one string and looks for a compound weight first; a plain
    number falls through unchanged, so the common case never round-trips through this at all.
    Raises ValueError/TypeError on genuinely unparseable input, same as a bare float(qty) would."""
    combined = f"{qty} {unit or ''}".strip()
    compound = _parse_compound_weight(combined)
    if compound:
        return compound
    return float(qty), unit


def log_harvest(bed: str, crop: str, qty: float, unit: str | None = None,
                ts: str | None = None, detail: str | None = None) -> dict:
    """Record picking `qty` `unit` of `crop` from `bed`. The bed is the event subject (a
    `place`), so yields roll up per bed for the almanac's year-over-year comparison. Bed
    resolution is kind-scoped but fuzzy (see resolve()), so a colloquial bed name still attaches
    to the real place instead of forcing an exact match or minting a duplicate."""
    qty = float(qty)
    cls, canon = normalize_unit(unit)
    grams = qty * _WEIGHT_G[(unit or "").strip().lower()] if cls == "weight" else None
    amount = f"{qty:g} {canon}".strip() if cls != "count" else f"{qty:g}"
    return log_event("harvest", subject=bed, action="harvested",
                     detail=detail or f"{amount} {crop}".strip(),
                     subject_kind="place", strict_subject=True, fuzzy_subject=True,
                     ts=ts, attrs={"crop": crop, "qty": qty, "unit": canon,
                                   "unit_class": cls, "grams": grams})


def harvest_totals(year: int | None = None, crop: str | None = None,
                   bed: str | None = None) -> list[dict]:
    """Season yields grouped by (crop, unit_class), biggest first. Weight totals come back in
    grams AND pounds so callers don't each re-derive the conversion."""
    year = year or int(_now()[:4])
    with _conn() as c:
        rows = c.execute(
            "SELECT e.attrs, e.ts, en.name AS bed FROM events e "
            "LEFT JOIN entities en ON en.id=e.entity_id "
            "WHERE e.kind='harvest' AND substr(e.ts,1,4)=?", (str(year),)).fetchall()
    agg: dict = {}
    for r in rows:
        a = json.loads(r["attrs"] or "{}")
        cname = a.get("crop") or "?"
        if crop and _depluralize(crop.lower()) not in _depluralize(cname.lower()):
            continue
        if bed and (r["bed"] or "").lower() != bed.lower():
            continue
        key = (cname, a.get("unit_class", "count"))
        e = agg.setdefault(key, {"crop": cname, "unit_class": key[1], "unit": a.get("unit"),
                                 "qty": 0.0, "grams": 0.0, "pickings": 0,
                                 "beds": set(), "first": r["ts"], "last": r["ts"]})
        e["qty"] += float(a.get("qty") or 0)
        e["grams"] += float(a.get("grams") or 0)
        e["pickings"] += 1
        if r["bed"]:
            e["beds"].add(r["bed"])
        e["first"] = min(e["first"], r["ts"])
        e["last"] = max(e["last"], r["ts"])
    out = []
    for e in agg.values():
        e["beds"] = sorted(e["beds"])
        e["lb"] = round(e["grams"] / 453.592, 2) if e["unit_class"] == "weight" else None
        e["qty"] = round(e["qty"], 2)
        out.append(e)
    out.sort(key=lambda e: (e["grams"] or 0, e["qty"]), reverse=True)
    return out


def harvested_recently(item: str, days: int = 10) -> dict | None:
    """Have we picked `item` lately? Powers the shopping list's "you already grew this"
    check. Matching is deliberately conservative — depluralised, and the names must contain
    one another — so "tomato" hits "Tomatoes" but "corn" never hits "Corn Salad"."""
    want = _depluralize((item or "").strip().lower())
    if len(want) < 3:
        return None
    since = (dt.datetime.now() - dt.timedelta(days=max(1, days))).isoformat(timespec="seconds")
    with _conn() as c:
        rows = c.execute(
            "SELECT e.attrs, e.ts, en.name AS bed FROM events e "
            "LEFT JOIN entities en ON en.id=e.entity_id "
            "WHERE e.kind='harvest' AND e.ts>=? ORDER BY e.ts DESC", (since,)).fetchall()
    hits = []
    for r in rows:
        a = json.loads(r["attrs"] or "{}")
        have = _depluralize((a.get("crop") or "").lower())
        if not have:
            continue
        if want in have or have in want:
            hits.append((r, a))
    if not hits:
        return None
    top_r, top_a = hits[0]
    cls = top_a.get("unit_class", "count")
    total = sum(float(a.get("grams") or 0) for _, a in hits) if cls == "weight" \
        else sum(float(a.get("qty") or 0) for _, a in hits)
    return {"crop": top_a.get("crop"), "bed": top_r["bed"], "ts": top_r["ts"],
            "unit_class": cls, "unit": top_a.get("unit"),
            "total_lb": round(total / 453.592, 2) if cls == "weight" else None,
            "total_qty": round(total, 2) if cls != "weight" else None,
            "pickings": len(hits),
            "days_ago": (dt.datetime.now() - dt.datetime.fromisoformat(top_r["ts"])).days}


# ----- neonatal weights -------------------------------------------------------
# A puppy weight is structured, not prose — the same lesson the harvest section learned.
# `decide.md` used to route pup weights to a plain health event with the number living in
# free text, which reads fine to a person and is unusable to a watcher: nothing can compute
# a curve out of "6 oz, looks good". Grams are stored on the event so puppy_watch can do
# deterministic arithmetic, and the spoken amount is kept alongside so the timeline still
# reads the way it was said.

def _grams(text: str | None) -> float | None:
    """Grams from a written weight ('7.5 oz', '1 lb 2 oz'), or None if there isn't one.
    Used for legacy free-text health events and for the birth weight recorded by add_birth,
    so pups weighed before the structured path existed still have a day-0 baseline."""
    parts = [(float(n), u.strip().lower()) for n, u in _WEIGHT_TOKEN.findall(text or "")
             if u.strip().lower() in _WEIGHT_G]
    return sum(n * _WEIGHT_G[u] for n, u in parts) if parts else None


def log_weight(pup: str, qty: float | str, unit: str | None = None,
               ts: str | None = None, detail: str | None = None,
               unreliable: bool = False) -> dict:
    """Record one puppy weighing. The pup is the event subject, kind-scoped to `pet` so a
    weight can never mint a place or a species by typo. Raises ValueError when the amount
    isn't a weight — a count of a puppy is meaningless and a silently-dropped unit would
    put a wrong number on the curve the fading-pup alert reads.

    Set `unreliable=True` for readings that must stay on the timeline but must not drive
    growth curves or puppy_watch alerts (e.g. an unlevel postage scale). weight_series
    skips those rows."""
    qty, unit = parse_qty_unit(qty, unit)
    cls, canon = normalize_unit(unit)
    if cls != "weight":
        raise ValueError(f"a puppy weight needs a weight unit (oz, g, lb, kg), not {unit!r}")
    grams = qty * _WEIGHT_G[canon]
    amount = f"{qty:g} {canon}"
    attrs = {"qty": qty, "unit": canon, "unit_class": cls,
             "grams": round(grams, 2), "amount": amount}
    if unreliable:
        attrs["unreliable"] = True
    ev = log_event("health", subject=pup, action="weighed",
                   detail=detail or amount, subject_kind="pet", strict_subject=True,
                   ts=ts, attrs=attrs)
    return {**ev, "amount": amount, "grams": round(grams, 2), "unreliable": unreliable}


def weight_series(pup: str) -> list[dict]:
    """Every known weight for one pup as [{ts, date, grams, source}], oldest first.

    Three sources, in order of trust: the structured `weighed` events, the birth weight
    recorded by add_birth (day 0), and any older free-text health event that happens to
    carry a parseable weight. The last one exists so the curve isn't blind to whatever was
    logged before log_weight; it is marked `text` so a caller can tell it apart."""
    with _conn() as c:
        ent = resolve(pup, conn=c, kind="pet")
        if not ent:
            return []
        rows = c.execute(
            "SELECT ts, kind, action, detail, attrs FROM events "
            "WHERE entity_id=? AND kind IN ('health','birth') ORDER BY ts",
            (ent["id"],)).fetchall()
    out = []
    for r in rows:
        a = json.loads(r["attrs"] or "{}")
        if r["action"] == "weighed" and a.get("grams") is not None:
            if a.get("unreliable"):
                continue  # on the timeline, but not on the curve / puppy_watch
            grams, source = float(a["grams"]), "weighed"
        elif r["kind"] == "birth":
            grams, source = _grams(a.get("weight")), "birth"
        else:
            grams, source = _grams(r["detail"]), "text"
        if grams:
            out.append({"ts": r["ts"], "date": r["ts"][:10],
                        "grams": round(grams, 2), "source": source})
    return out


def active_litter(within_days: int, now: dt.datetime | None = None) -> dict | None:
    """The litter young enough to still be on daily weights, or None.

    Youngest whelped litter whose whelp date is within `within_days`. Returns its name,
    whelp date, age in days, and its pups by name. A litter row with no pups linked yet is
    still returned — "she whelped and nothing has been logged" is exactly the state the
    watcher needs to be able to say out loud."""
    today = (now or dt.datetime.now()).date()
    with _conn() as c:
        best = None
        for r in c.execute("SELECT id, name, attrs FROM entities WHERE kind='litter'").fetchall():
            whelped = (json.loads(r["attrs"] or "{}")).get("whelp_date")
            if not whelped:
                continue
            try:
                age = (today - dt.date.fromisoformat(whelped)).days
            except ValueError:
                continue
            if 0 <= age <= within_days and (best is None or whelped > best["whelp_date"]):
                best = {"id": r["id"], "name": r["name"], "whelp_date": whelped, "age_days": age}
        if best is None:
            return None
        pups = c.execute(
            "SELECT e.name AS name FROM relations r JOIN entities e ON e.id=r.to_id "
            "WHERE r.from_id=? AND r.rel='pup' ORDER BY e.id", (best["id"],)).fetchall()
        return {**best, "pups": [p["name"] for p in pups]}


# ----- watering ---------------------------------------------------------------

# Hand-placed sprinklers: inches per hour over the wetted circle, and the circle's
# diameter. These are manufacturer figures, not measurements, so everything derived from
# them is tagged basis="spec" and never blends with a catch-cup reading. The Gardeners.com
# Hi-Rise sheet gives 1.5-1.7 in/hr over a 16-18 ft circle at 25-30 PSI; the midpoints are
# used because a house bib usually runs well above 25 PSI, and three digits of false
# precision would be worse than carrying a known range.
SPRINKLERS = {"hi-rise": {"label": "Hi-Rise", "rate_in_hr": 1.6, "diameter_ft": 17.0}}

# One inch of water over one square foot: 144 cubic inches, 231 to the gallon.
_GALLONS_PER_INCH_SQFT = 144 / 231


def water_applied(seconds: int, sprinkler: str | None = None, rate_in_hr: float | None = None,
                  diameter_ft: float | None = None) -> tuple[float | None, float | None]:
    """Depth applied and volume delivered for one run, or Nones when the application rate
    isn't known. Drip lines and soaker hose have no meaningful precipitation rate, so those
    beds log a duration and nothing else instead of an invented depth — the same refusal
    log_harvest makes when it won't turn a count into a weight. Volume additionally needs a
    wetted diameter, so a known rate with unknown coverage still yields inches."""
    spec = SPRINKLERS.get((sprinkler or "").lower(), {})
    rate = rate_in_hr if rate_in_hr is not None else spec.get("rate_in_hr")
    diameter = diameter_ft if diameter_ft is not None else spec.get("diameter_ft")
    if not rate or seconds <= 0:
        return None, None
    inches = rate * seconds / 3600
    if not diameter:
        return round(inches, 3), None
    area = math.pi * (diameter / 2) ** 2
    return round(inches, 3), round(inches * area * _GALLONS_PER_INCH_SQFT, 1)


def log_watering(place: str, seconds: int, source: str | None = None,
                 sprinkler: str | None = None, rate_in_hr: float | None = None,
                 diameter_ft: float | None = None, basis: str = "spec",
                 ts: str | None = None, detail: str | None = None) -> dict:
    """Record watering `place` for `seconds`, however the water got there — a manifold zone,
    a hose-fed sprinkler carried to a spot, or a can. The place is the event subject (a
    `place`, resolved the same kind-scoped fuzzy way harvest beds are), so water and yield
    land on the same entity and the almanac can put one against the other without a join.

    A zone number is not a place: zone 3 feeds a sprinkler that stands in eight different
    spots, so `source` records the plumbing and `place` records the ground that got wet.
    Depth and volume appear only when an application rate is known, carrying the basis they
    came from so a spec sheet never reads back as a measurement."""
    seconds = int(seconds)
    if seconds <= 0:
        raise ValueError("Watering needs a positive duration")
    inches, gallons = water_applied(seconds, sprinkler, rate_in_hr, diameter_ft)
    amount = f"{seconds / 60:g} min"
    if inches:
        amount += f", {inches:g} in"
    if gallons:
        amount += f" ({gallons:g} gal)"
    return log_event("watering", subject=place, action="watered",
                     detail=detail or amount, subject_kind="place",
                     strict_subject=True, fuzzy_subject=True, ts=ts,
                     attrs={"seconds": seconds, "source": source, "sprinkler": sprinkler,
                            "inches": inches, "gallons": gallons,
                            "basis": basis if inches is not None else None})


MM_PER_IN = 25.4


def log_rain(place: str, inches: float, ts: str | None = None,
             note: str | None = None) -> dict:
    """Record rain caught at a place, read off a catch cup with a ruler.

    Deliberately its own event kind rather than a watering run with `source="rain"`. A
    watering run is a thing that was done, measured in minutes, with a depth derived from a
    sprinkler's rate sheet. This is the opposite on both counts: nothing was done, there is
    no duration, and the depth is the only fact in the row. Folding it into `watering` would
    inflate the run count for every bed and put a measured number in the same column as an
    estimated one, which is the exact confusion the catch cup was built to end. So `basis`
    is always `measured` here: there is no other way to get this number."""
    inches = float(inches)
    if not inches > 0:
        raise ValueError("A rain reading needs a positive depth")
    mm = round(inches * MM_PER_IN, 1)
    detail = f"{inches:g} in ({mm:g} mm)"
    if note:
        detail += f", {note}"
    return log_event("rain", subject=place, action="measured", detail=detail,
                     subject_kind="place", strict_subject=True, fuzzy_subject=True, ts=ts,
                     attrs={"inches": inches, "mm": mm, "basis": "measured",
                            "source": "rain", "note": note or None})


def rain_totals(year: int | None = None, place: str | None = None) -> list[dict]:
    """Rain caught per place this season, wettest first. Separate from `water_totals` for
    the same reason the event kind is separate: applied and fallen are different questions,
    and a bed's season story needs them side by side, not summed into one number."""
    year = year or int(_now()[:4])
    with _conn() as c:
        rows = c.execute(
            "SELECT e.attrs, e.ts, en.name AS place FROM events e "
            "LEFT JOIN entities en ON en.id=e.entity_id "
            "WHERE e.kind='rain' AND substr(e.ts,1,4)=?", (str(year),)).fetchall()
    agg: dict = {}
    for r in rows:
        a = json.loads(r["attrs"] or "{}")
        name = r["place"] or "?"
        if place and name.lower() != place.lower():
            continue
        e = agg.setdefault(name, {"place": name, "readings": 0, "inches": 0.0,
                                  "first": r["ts"], "last": r["ts"]})
        e["readings"] += 1
        e["inches"] += float(a.get("inches") or 0)
        e["first"] = min(e["first"], r["ts"])
        e["last"] = max(e["last"], r["ts"])
    out = []
    for e in agg.values():
        e["inches"] = round(e["inches"], 2)
        e["mm"] = round(e["inches"] * MM_PER_IN, 1)
        out.append(e)
    out.sort(key=lambda e: e["inches"], reverse=True)
    return out


def last_photo(subject: str) -> dict | None:
    """The most recent photo filed against a place, pet or asset, or None if there is none.
    The watering tap uses this to decide whether to ask for a picture, so "is a photo due"
    stays a row lookup rather than anyone's judgement."""
    with _conn() as c:
        entity = resolve(subject, conn=c, kind="place", fuzzy=True) or resolve(subject, conn=c)
        if not entity:
            return None
        row = c.execute("SELECT ts, attrs FROM events WHERE kind='photo' AND entity_id=? "
                        "ORDER BY ts DESC LIMIT 1", (entity["id"],)).fetchone()
        if not row:
            return None
        return {"ts": row["ts"], **json.loads(row["attrs"] or "{}")}


def days_since_photo(subject: str, now: dt.datetime | None = None) -> float | None:
    """Days since the last photo of `subject`, or None if it has never been photographed."""
    last = last_photo(subject)
    if not last:
        return None
    try:
        taken = dt.datetime.fromisoformat(last["ts"])
    except (TypeError, ValueError):
        return None
    return ((now or dt.datetime.now()) - taken).total_seconds() / 86400


def water_totals(year: int | None = None, place: str | None = None) -> list[dict]:
    """Water applied per place this season, wettest first. Runs whose depth is unknown still
    count their minutes, and are reported as `unmeasured` rather than being dropped or
    silently treated as zero — otherwise a drip bed looks unwatered next to a sprinkler."""
    year = year or int(_now()[:4])
    with _conn() as c:
        rows = c.execute(
            "SELECT e.attrs, e.ts, en.name AS place FROM events e "
            "LEFT JOIN entities en ON en.id=e.entity_id "
            "WHERE e.kind='watering' AND substr(e.ts,1,4)=?", (str(year),)).fetchall()
    agg: dict = {}
    for r in rows:
        a = json.loads(r["attrs"] or "{}")
        name = r["place"] or "?"
        if place and name.lower() != place.lower():
            continue
        e = agg.setdefault(name, {"place": name, "runs": 0, "unmeasured": 0, "minutes": 0.0,
                                  "inches": 0.0, "gallons": 0.0, "sources": set(),
                                  "first": r["ts"], "last": r["ts"]})
        e["runs"] += 1
        e["minutes"] += float(a.get("seconds") or 0) / 60
        if a.get("inches") is None:
            e["unmeasured"] += 1
        e["inches"] += float(a.get("inches") or 0)
        e["gallons"] += float(a.get("gallons") or 0)
        if a.get("source"):
            e["sources"].add(a["source"])
        e["first"] = min(e["first"], r["ts"])
        e["last"] = max(e["last"], r["ts"])
    out = []
    for e in agg.values():
        e["sources"] = sorted(e["sources"])
        e["minutes"] = round(e["minutes"], 1)
        e["inches"] = round(e["inches"], 2)
        e["gallons"] = round(e["gallons"], 1)
        out.append(e)
    out.sort(key=lambda e: (e["gallons"], e["inches"], e["minutes"]), reverse=True)
    return out


def recent_events(kind: str | None = None, subject: str | None = None,
                  since: str | None = None, limit: int = 20) -> list[dict]:
    with _conn() as c:
        q = ("SELECT e.*, en.name AS subject FROM events e "
             "LEFT JOIN entities en ON en.id=e.entity_id WHERE 1=1")
        args: list = []
        if kind:
            q += " AND e.kind=?"; args.append(kind)
        if subject:
            ent = resolve(subject, conn=c)
            q += " AND e.entity_id=?"; args.append(ent["id"] if ent else -1)
        if since:
            q += " AND e.ts>=?"; args.append(since)
        q += " ORDER BY e.ts DESC LIMIT ?"; args.append(max(1, min(200, limit)))
        rows = c.execute(q, args).fetchall()
        return [{"ts": r["ts"], "kind": r["kind"], "subject": r["subject"],
                 "action": r["action"], "detail": r["detail"], "location": r["location"],
                 "attrs": json.loads(r["attrs"] or "{}")} for r in rows]


def entity_profile(name: str) -> dict | None:
    with _conn() as c:
        ent = resolve(name, conn=c)
        if not ent:
            return None
        rels = c.execute(
            "SELECT r.rel AS rel, e2.name AS other, e2.kind AS okind, e2.attrs AS oattrs "
            "FROM relations r JOIN entities e2 ON e2.id=r.to_id WHERE r.from_id=? UNION ALL "
            "SELECT r.rel||' (of)' AS rel, e1.name AS other, e1.kind AS okind, e1.attrs AS oattrs "
            "FROM relations r JOIN entities e1 ON e1.id=r.from_id WHERE r.to_id=?",
            (ent["id"], ent["id"])).fetchall()
        evs = c.execute("SELECT ts,kind,action,detail FROM events WHERE entity_id=? ORDER BY ts DESC LIMIT 5",
                        (ent["id"],)).fetchall()
        # Surface progeny directly: litters this entity is dam/sire of, with puppy counts.
        litters = []
        for r in rels:
            # only litters this entity PARENTED (dam/sire of), not the litter it was born in
            if (r["okind"] == "litter" and r["rel"] in ("dam (of)", "sire (of)")
                    and r["other"] not in {x["name"] for x in litters}):
                a = json.loads(r["oattrs"] or "{}")
                litters.append({"name": r["other"], "whelp_date": a.get("whelp_date"),
                                "puppies": a.get("puppies", 0)})
        pairings = [r["other"] for r in rels if r["rel"].startswith("paired_with")]
        return {**ent,
                "relations": [{"rel": r["rel"], "other": r["other"]} for r in rels],
                "litters": sorted(litters, key=lambda x: x["whelp_date"] or ""),
                "puppies_total": sum(x["puppies"] or 0 for x in litters),
                "pairings": sorted(set(pairings)),
                "recent": [dict(e) for e in evs]}


_SCHEDULE_KEYS = ("interval_days", "annual_service_date", "service_dates")

# Words around a spoken asset name that never identify it, and ones that only might: "the master
# bedroom AC unit" is "AC Master". The second set is dropped only when keeping it matches nothing.
_ASSET_GLUE = {"the", "a", "an", "my", "our", "of", "for", "all", "both", "every", "those", "these",
               "two", "three", "four", "maintenance", "reminder", "reminders", "alert", "alerts"}
_ASSET_LOOSE = {"unit", "units", "window", "portable", "room", "bedroom"}
_COUNT_WORDS = {"both": 2, "two": 2, "three": 3, "four": 4}


def _asset_words(text: str) -> list[str]:
    t = re.sub(r"\bair[ -]?condition(?:er|ing)(s?)\b", r"ac\1", (text or "").lower())
    t = re.sub(r"\ba/c|\ba\.c\.?", "ac", t)
    return re.findall(r"[a-z0-9]+", re.sub(r"['\u2019]s?\b", lambda m: m.group()[1:], t))


def _singulars(word: str) -> set[str]:
    out = {word}
    if len(word) > 2 and word.endswith("s"):
        out.add(word[:-1])
    if len(word) > 4 and word.endswith("es"):
        out.add(word[:-2])
    return out


def match_assets(name: str, among: list[dict]) -> tuple[list[dict], bool]:
    """(the assets of `among` a spoken name means, whether it plainly means all of them).

    An exact name or alias is that one asset. Otherwise every word must be a whole word of the
    asset's name, plurals aside, so "the ACs" finds "AC Living" and "AC Guest" but never the
    furnace or the washing machine, which both contain "ac". Several hits are all meant only for
    a plural, "all", or a count that agrees; "the AC" with three of them is a question."""
    exact = resolve(name, kind="asset")
    if exact:
        return [a for a in among if a["id"] == exact["id"]], True
    words = _asset_words(name)
    wanted = [w for w in words if w not in _ASSET_GLUE]
    for drop in (set(), _ASSET_LOOSE):
        kept = [w for w in wanted if w not in drop]
        if not kept:
            continue
        hits, plural = [], any(w in ("units", "all", "every") for w in words)
        for a in among:
            have = set(_asset_words(a["name"]))
            forms = set().union(*(_singulars(w) for w in have))
            if all(_singulars(w) & forms for w in kept):
                hits.append(a)
                plural |= any(w not in have and w.endswith("s") for w in kept)
        if hits:
            count = next((_COUNT_WORDS[w] for w in words if w in _COUNT_WORDS), None)
            return hits, len(hits) == 1 or (count == len(hits) if count else plural)
    return [], False


def mentions_maintained(text: str) -> bool:
    """Does the text name something on a service schedule? Every word of the asset's name, or
    a word that several scheduled assets share as their kind ("AC" of AC Living, AC Guest)."""
    said = set().union(*(_singulars(w) for w in _asset_words(text)), set())
    names = [set(_asset_words(a["name"])) - _ASSET_GLUE for a in maintained_assets()]
    shared = {w for n in names for w in n if sum(w in other for other in names) > 1}
    return any(n and (n <= said or n & shared & said) for n in names)


def _pause_state(c: sqlite3.Connection, entity_id: int, now: dt.datetime) -> dict | None:
    """The pause in force on an asset at `now`, or None. A pause with an end date runs out by
    itself on that date: nothing has to fire for the reminders to come back."""
    r = c.execute("SELECT ts, kind, detail, attrs FROM events WHERE entity_id=? AND kind IN (?,?) "
                  "ORDER BY id DESC LIMIT 1", (entity_id, PAUSE_KIND, RESUME_KIND)).fetchone()
    if not r or r["kind"] == RESUME_KIND:
        return None
    until = json.loads(r["attrs"] or "{}").get("until")
    if until and now.date().isoformat() >= until:
        return None
    return {"since": r["ts"][:10], "until": until, "reason": r["detail"]}


def maintained_assets(now: dt.datetime | None = None) -> list[dict]:
    """Every asset with a service schedule, with the pause in force on it (or None)."""
    now = now or dt.datetime.now()
    with _conn() as c:
        rows = [_row_entity(r) for r in
                c.execute("SELECT * FROM entities WHERE kind='asset' ORDER BY name").fetchall()]
        return [{"id": e["id"], "name": e["name"], "paused": _pause_state(c, e["id"], now)}
                for e in rows if any(e["attrs"].get(k) for k in _SCHEDULE_KEYS)]


def paused_assets(now: dt.datetime | None = None) -> list[dict]:
    """What is paused, for every place that lists what is due: a pause nobody can see is a
    reminder that silently never comes back."""
    return [{"name": a["name"], **a["paused"]} for a in maintained_assets(now) if a["paused"]]


def set_maintenance_paused(assets: list[dict], paused: bool, until: str | None = None,
                           reason: str | None = None) -> None:
    """Pause or resume several assets in one transaction, so a group never ends up half done.
    Neither event is a service: the clock keeps reading from the last real one."""
    now = _now()
    with _conn() as c:
        c.executemany(
            "INSERT INTO events(ts,kind,entity_id,action,detail,location,attrs,created_at) "
            "VALUES(?,?,?,?,?,NULL,?,?)",
            [(now, PAUSE_KIND if paused else RESUME_KIND, a["id"], "paused" if paused else "resumed",
              reason, json.dumps({"until": until} if until else {}), now) for a in assets])


def due_assets(now: dt.datetime | None = None) -> list[dict]:
    """Interval or annual calendar maintenance due, derived from SERVICE events.
    annual_service_date is MM-DD; overdue annual checks carry into the next year.
    Only `_SERVICE_KINDS` count: the clock measures time since the asset was last worked on,
    not since anything at all happened to it. Photographing the mower (a `photo` event, which
    the asset-domain photo intake files against the asset itself) must not mark it maintained.
    A paused asset is left out until it is resumed or its pause runs out; whatever came due
    meanwhile is due then, because showing one check too many is safer than losing one."""
    now = now or dt.datetime.now()
    out = []
    with _conn() as c:
        for r in c.execute("SELECT * FROM entities WHERE kind='asset'").fetchall():
            attrs = json.loads(r["attrs"] or "{}")
            interval = attrs.get("interval_days")
            annual = attrs.get("annual_service_date")
            dates = attrs.get("service_dates")
            if not interval and not annual and not dates:
                continue
            if _pause_state(c, r["id"], now):
                continue
            last = c.execute(
                "SELECT ts FROM events WHERE entity_id=? AND kind IN "
                f"({','.join('?' * len(_SERVICE_KINDS))}) ORDER BY ts DESC LIMIT 1",
                (r["id"], *_SERVICE_KINDS)).fetchone()
            if last:
                age = (now - dt.datetime.fromisoformat(last["ts"])).days
                last_str = last["ts"][:10]
            else:
                age, last_str = 10**6, "never"
            common = {"name": r["name"], "days_since": age if last_str != "never" else None,
                      "last": last_str}
            if interval and age >= interval:
                out.append({**common, "interval_days": interval,
                            "schedule": f"every {interval} days"})
            if dates:
                # Multiple fixed dates need one completion per occurrence, not per year.
                try:
                    if not isinstance(dates, list):
                        raise ValueError("service_dates must be a list")
                    month_days = sorted({tuple(map(int, value.split("-"))) for value in dates})
                    start = dt.date.fromisoformat(attrs.get("service_schedule_start", r["created_at"][:10]))
                    candidates = [dt.date(year, month, day)
                                  for year in (now.year - 1, now.year)
                                  for month, day in month_days]
                    eligible = [date for date in candidates if start <= date <= now.date()]
                    due = max(eligible) if eligible else None
                    labels = [f"{dt.date(2000, month, day).strftime('%B')} {day}"
                              for month, day in month_days]
                except (ValueError, TypeError, AttributeError):
                    due = None
                if due and (not last or dt.datetime.fromisoformat(last["ts"]).date() < due):
                    out.append({**common, "interval_days": None, "due_date": due.isoformat(),
                                "schedule": "each year on " + " and ".join(labels)})
            if annual:
                # Fixed calendar date, not 365 days after the last service. An early
                # service in this calendar year satisfies this year's annual check.
                try:
                    month, day = map(int, annual.split("-"))
                    due = dt.date(now.year, month, day)
                    if due > now.date():
                        due = due.replace(year=now.year - 1)
                    first_year = int(attrs.get("annual_service_start_year", r["created_at"][:4]))
                    if due.year < first_year:
                        continue
                except (ValueError, TypeError, AttributeError):
                    continue
                if now.date() >= due and (not last or dt.datetime.fromisoformat(last["ts"]).year < due.year):
                    out.append({**common, "interval_days": None, "due_date": due.isoformat(),
                                "schedule": f"annually on {due.strftime('%B')} {due.day}"})
    return out


def roster(limit: int = 40) -> str:
    """Compact people + pets list for the system prompt, so names resolve without a tool call."""
    with _conn() as c:
        rows = c.execute("SELECT * FROM entities WHERE kind IN ('person','pet') ORDER BY kind,name LIMIT ?",
                         (limit,)).fetchall()
    if not rows:
        return ""
    lines = []
    for r in rows:
        attrs = json.loads(r["attrs"] or "{}")
        extra = ", ".join(f"{k} {v}" for k, v in attrs.items() if k in ("relationship", "breed", "dob", "role"))
        lines.append(f"  {r['name']} ({r['kind']}{': ' + extra if extra else ''})")
    return "People & pets you know:\n" + "\n".join(lines)


def garden_overview() -> str:
    """Compact 'what's planted where' from the seeded garden `place` entities, for the
    system prompt when the garden is the topic. Hierarchy: yard -> zone -> bed, each
    carrying its plantings (+ a note when a bed has a bound soil-moisture sensor).
    Places are excluded from roster() by design (they'd bloat every prompt); this is
    injected only on garden-topic requests via the garden_bed skill match."""
    with _conn() as c:
        rows = c.execute("SELECT name, attrs FROM entities WHERE kind='place'").fetchall()
    places = [(r["name"], json.loads(r["attrs"] or "{}")) for r in rows]
    if not places:
        return ""

    def plantings(a: dict) -> str:
        out = []
        for p in a.get("plantings") or []:
            if isinstance(p, dict):
                nm = p.get("plant") or p.get("name") or "?"
                ct = p.get("count")
                out.append(f"{nm} x{ct}" if ct else nm)
            else:
                out.append(str(p))
        return ", ".join(out)

    def stag(a: dict) -> str:
        return " [has soil sensor]" if a.get("sensor") else ""

    yards = sorted(n for n, a in places if a.get("area_type") == "yard") or ["Backyard"]
    zones = [(n, a) for n, a in places if a.get("area_type") == "zone"]
    others = [(n, a) for n, a in places if a.get("area_type") not in ("yard", "zone")]

    lines = ["The property garden — what's planted where (live from records; x-numbers are plant counts):"]
    for yard in yards:
        lines.append(f"{yard}:")
        for zn, za in sorted(zones):
            if za.get("yard") != yard:
                continue
            zp = plantings(za)
            lines.append(f"  {zn}:" + (f" {zp}" if zp else ""))
            for bn, ba in sorted(others):
                if ba.get("zone") == zn:
                    bp = plantings(ba)
                    lines.append(f"    - {bn}{stag(ba)}" + (f": {bp}" if bp else ""))
        for bn, ba in sorted(others):
            if not ba.get("zone") and ba.get("yard") == yard:
                bp = plantings(ba)
                lines.append(f"  - {bn}{stag(ba)}" + (f": {bp}" if bp else ""))
    return "\n".join(lines)


# Structural/generic words that must NOT drive a garden match (else "bed"/"garden"
# would hit everything). Plant nouns are deliberately NOT in here.
_GARDEN_STOP = {
    "bed", "beds", "zone", "zones", "guild", "guilds", "garden", "yard", "yards",
    "backyard", "frontyard", "round", "rectangle", "ground", "inground", "main",
    "border", "perennial", "pollinator", "mixed", "native", "plant", "plants",
    "planted", "planting", "grow", "growing", "tree", "trees", "bush", "bushes",
    "the", "and", "what", "where", "are", "is", "my", "in", "on", "have", "has",
    "any", "some", "much", "many", "how", "this", "that", "its", "you", "know",
    "list", "tell", "about", "exactly", "word", "records", "record",
}


def _depluralize(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and len(w) > 3:
        return w[:-1]
    return w


def garden_lookup(user_text: str) -> str:
    """Deterministic focused lookup: find the beds / zones / plants the user actually
    named and return their EXACT records — small, specific, and injected last (most
    recent) so the model relays them rather than confabulating a generic garden.
    Returns '' when nothing specific is named (the broad overview then carries it)."""
    text = " " + user_text.lower() + " "
    words = {_depluralize(w) for w in re.findall(r"[a-z]+", text)
             if len(w) >= 3 and w not in _GARDEN_STOP}
    with _conn() as c:
        rows = c.execute("SELECT name, attrs FROM entities WHERE kind='place'").fetchall()
    places = [(r["name"], json.loads(r["attrs"] or "{}")) for r in rows]

    def pname(p):
        return ((p.get("plant") if isinstance(p, dict) else str(p)) or "?")

    def pcount(p):
        ct = p.get("count") if isinstance(p, dict) else None
        return f" x{ct}" if ct else ""

    def plant_words(p):
        return {_depluralize(w) for w in re.findall(r"[a-z]+", pname(p).lower())
                if len(w) >= 3 and w not in _GARDEN_STOP}

    hits = []
    for name, a in places:
        place_named = name.lower() in text  # 'bed 1', 'blueberry guild', 'garden zone'
        matched_plants = [p for p in (a.get("plantings") or []) if plant_words(p) & words]
        if not (place_named or matched_plants):
            continue
        shown = (a.get("plantings") or []) if place_named else matched_plants
        loc = ", ".join(b for b in (a.get("zone"), a.get("yard")) if b)
        sensor = " (has soil sensor)" if a.get("sensor") else ""
        pl = ", ".join(pname(p) + pcount(p) for p in shown)
        hits.append(f"- {name}" + (f" [{loc}]" if loc else "") + sensor + (f": {pl}" if pl else ""))
        if len(hits) >= 14:
            break
    return "\n".join(hits)
