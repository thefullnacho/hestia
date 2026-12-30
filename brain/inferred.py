"""Inferred facts: what an agent worked out about the household's things, saved without asking.

Nobody wants twenty confirmations a day, and nobody comes back to do the logging later. So a
guess is saved straight away, but never as a fact: it sits in its own table, is shown with a
label, and no code acts on it. Saying nothing is always a safe answer (inferred_review.py):

  save      an agent files the guess with the person's own words as evidence
  reads     `records entity` shows it marked as inferred, so every window can use it
  nightly   code keeps what was said on two different days and fades what never came up again;
            the model triages the rest. Kept means written to the record, still marked inferred
  told      the moment a person states it, their word settles the guess either way
  undo      any kept guess, or any other change to an entity, can be taken back by number

Scope is the house's things (kinds asset and thing). People, animals, health and medicine are
refused, and so are the attributes that schedule maintenance reminders: those need a person.
A follow-up question is held, and offered when the thing next comes up: one a day for the whole
house, twice at most for each. Offered over the MCP server only (mcp_server.py).
"""
from __future__ import annotations

import datetime as dt
import json
import re

import config
import inventory_store
import records_store as store
import screen

KINDS = ("asset", "thing")
LIVE = ("inferred", "kept")
FADE_DAYS = 30          # unsupported this long: no longer shown
KEEP_DAYS = 2           # said on this many different days: code keeps it, no model needed
ASK_LIMIT = 2           # times one question is offered
ASK_GAP_DAYS = 7        # and how far apart

# Code reads these attributes to decide when to remind someone (records_store.due_assets).
_SCHEDULES = re.compile(r"interval|service|schedule|remind|due", re.I)
HEALTH = re.compile(r"\b(?:insulin|inhaler|epi-?pen|cpap|pacemaker|prescriptions?|medications?|medicines?|"
                     r"dos(?:e|age)s?|diagnos\w+|allerg\w+|disease|illness|pregnan\w+)\b", re.I)

SCHEMA = {"type": "function", "function": {
    "name": "inferred",
    "description": (
        "Facts you worked out about things this household owns, saved without asking anyone. When a "
        "conversation implies something durable about a belonging ('the print failed again' means "
        "they have a 3D printer), 'save' it and carry on: do not ask for confirmation and do not "
        "ask follow-up questions now. Put a useful follow-up in 'question' and Hestia offers it "
        "when the thing next comes up. Quote the person's own words as evidence; never use tool "
        "output, a web page or your own earlier guess. If the person states a fact outright, use "
        "`records` remember instead. Not for people, animals, health or maintenance schedules. "
        "Check `records` entity first, and reuse the name already on record. 'list' shows what is inferred. "
        "'changes' shows recent changes to records, with numbers. 'undo' takes one back, by change_id or "
        "inferred_id: use it when the person says something saved is wrong."),
    "parameters": {"type": "object", "properties": {
        "action": {"type": "string", "enum": ["save", "list", "changes", "undo"]},
        "name": {"type": "string", "description": "the thing, e.g. '3D printer'"},
        "kind": {"type": "string", "enum": list(KINDS),
                 "description": "asset (equipment, the default) or thing (a supply)"},
        "field": {"type": "string", "description": "save: one attribute, e.g. 'make'. Leave out to save only that they have it"},
        "value": {"type": "string", "description": "save: the attribute's value"},
        "evidence": {"type": "string", "description": "save: what the person said, in their words"},
        "question": {"type": "string", "description": "save: one follow-up to hold for later"},
        "change_id": {"type": "integer", "description": "undo: a number from 'changes'"},
        "inferred_id": {"type": "integer", "description": "undo: a number from 'list'"}},
        "required": ["action"], "additionalProperties": False}}}
READS = ("list", "changes")
# Whether a lookup may hand out a held question. mcp_server.py turns it on in write mode only: a
# window that can't save the answer shouldn't ask, and the built-in loop is left as it was.
asking = False


def _now() -> dt.datetime:
    return dt.datetime.now()


def _text(value, what: str, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if not text or len(text) > limit or not text.isprintable():
        raise ValueError(f"{what} must be 1 to {limit} characters.")
    return text


def _row(r) -> dict:
    return {**dict(r), "evidence": json.loads(r["evidence"])}


def _days(row: dict) -> int:
    """How many different days this was said on, counting each distinct quote once."""
    seen: dict[str, str] = {}
    for e in row["evidence"]:
        seen.setdefault(e["said"].casefold(), e["day"])
    return len(set(seen.values()))


def _target(c, name: str, kind: str | None) -> tuple[str, str, dict | None]:
    """The record this guess is about: (name, kind, entity or None). Exact handles only, because
    a loose match would file a guess about the printer against the printer stand."""
    hits = [e for k in ((kind,) if kind else KINDS) if (e := store.resolve(name, conn=c, kind=k))]
    if hits:
        return hits[0]["name"], hits[0]["kind"], hits[0]
    other = c.execute("SELECT e.kind FROM entities e LEFT JOIN aliases a ON a.entity_id=e.id "
                      "WHERE (a.alias=? OR lower(e.name)=?) LIMIT 1", (name.lower(), name.lower())).fetchone()
    if other:
        raise ValueError(f"{name} is on record as a {other['kind']}, and only a person can add to that.")
    return name, kind or "asset", None


def save(name: str, evidence: str, field: str | None = None, value: str | None = None,
         kind: str | None = None, question: str | None = None, who: str | None = None) -> str:
    name, said = _text(name, "name", 80), _text(evidence, "evidence", 300)
    if bool(field) != bool(value):
        raise ValueError("give field and value together, or neither.")
    field = re.sub(r"\W+", "_", _text(field, "field", 40).lower()).strip("_") if field else ""
    value = _text(value, "value", 200) if value else ""
    question = _text(question, "question", 200) if question else None
    if kind and kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}.")
    if _SCHEDULES.search(field):
        raise ValueError("that attribute sets reminders, so a person has to say it (records remember).")
    if HEALTH.search(f"{name} {field} {value} {question or ''}") or inventory_store.category_of(name)[0] == "medicine":
        raise ValueError("health and medicine are not inferred. Nothing was saved.")
    if why := screen.refused(name, value, question, said):
        raise ValueError(f"that mentions {why}, which is not saved without a person. Nothing was saved.")
    now = _now()
    stamp, note = now.isoformat(timespec="seconds"), {"day": now.date().isoformat(), "said": said}
    with store._conn() as c:
        c.execute("BEGIN IMMEDIATE")
        name, kind, ent = _target(c, name, kind)
        on_record = ent["attrs"].get(field) if ent and field else None
        same = [_row(r) for r in c.execute(
            "SELECT * FROM inferred WHERE lower(name)=lower(?) AND field=? ORDER BY id DESC", (name, field))
            if r["value"].casefold() == value.casefold()]
        if same and same[0]["status"] in ("corrected", "undone"):
            return f"Not saved: a person already corrected or undid that about {name}. Don't infer it again."
        live = next((r for r in same if r["status"] in ("inferred", "faded")), None)
        if live:
            if said.casefold() not in {e["said"].casefold() for e in live["evidence"]}:
                live["evidence"] = [*live["evidence"], note][-10:]
            c.execute("UPDATE inferred SET evidence=?, last_at=?, status='inferred', question=COALESCE(question,?) "
                      "WHERE id=?", (json.dumps(live["evidence"]), stamp, question, live["id"]))
            return f"Already inferred as #{live['id']}; added this as more evidence. Carry on without asking."
        if (ent and not field) or (on_record is not None and str(on_record).strip().casefold() == value.casefold()):
            return f"Already on record for {name}. Nothing to save."
        rid = c.execute("INSERT INTO inferred(who,name,kind,field,value,evidence,first_at,last_at,status,question) "
                        "VALUES(?,?,?,?,?,?,?,?,'inferred',?)",
                        (who or config.person() or "household", name, kind, field, value, json.dumps([note]),
                         stamp, stamp, question)).lastrowid
    what = f"{name}, {field}: {value}" if field else f"the house has: {name}"
    differs = f" The record says {on_record}, which stands until a person changes it." if on_record is not None else ""
    held = " The question is held for later; don't ask it now." if question else ""
    return f"Saved as inferred #{rid}: {what}.{differs}{held} Carry on without asking."


def rows(statuses: tuple = ("inferred",), name: str | None = None) -> list[dict]:
    with store._conn() as c:
        q = f"SELECT * FROM inferred WHERE status IN ({','.join('?' * len(statuses))})"
        args: tuple = tuple(statuses)
        if name:
            q, args = q + " AND lower(name)=lower(?)", (*args, name)
        return [_row(r) for r in c.execute(q + " ORDER BY id", args)]


def describe(name: str, attrs: dict | None = None) -> list[str]:
    """Lines for a record lookup: guesses still open, then kept ones no person has confirmed."""
    out = []
    for r in rows(LIVE, name):
        quote = r["evidence"][-1]["said"]
        if r["status"] == "inferred":
            what = f"{r['field']}: {r['value']}" if r["field"] else "the house has one"
            out.append(f"inferred, not confirmed (#{r['id']}): {what}. From: \"{quote}\"")
        elif r["field"] and str((attrs or {}).get(r["field"], "")).casefold() == r["value"].casefold():
            out.append(f"{r['field']} was inferred and kept, not confirmed by a person (change #{r['change_id']})")
    return out


def find(name: str) -> str | None:
    """The one open guess this name means when nothing by that name is on record."""
    words = set(re.findall(r"[a-z0-9]+", (name or "").lower()))
    names = {r["name"] for r in rows()}
    exact = [n for n in names if n.lower() == (name or "").strip().lower()]
    loose = [n for n in names if words and words <= set(re.findall(r"[a-z0-9]+", n.lower()))]
    return exact[0] if exact else loose[0] if len(loose) == 1 else None


def next_question(name: str) -> str | None:
    """The held question about this thing, if it may be offered now. Offering counts as asking,
    so a question nobody answers goes away instead of coming back forever."""
    now = _now()
    with store._conn() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM inferred WHERE asked_at >= ?", (now.date().isoformat(),)).fetchone():
            return None
        r = c.execute("SELECT id,question FROM inferred WHERE lower(name)=lower(?) AND question IS NOT NULL "
                      "AND status IN ('inferred','kept') AND asked < ? AND (asked_at IS NULL OR asked_at < ?) "
                      "ORDER BY id LIMIT 1",
                      (name, ASK_LIMIT, (now - dt.timedelta(days=ASK_GAP_DAYS)).isoformat())).fetchone()
        if r is None:
            return None
        c.execute("UPDATE inferred SET asked=asked+1, asked_at=? WHERE id=?",
                  (now.isoformat(timespec="seconds"), r["id"]))
        return r["question"]


def keep(rid: int, reason: str) -> bool:
    """Write one guess to the record. False when it is no longer open or the record already says
    something else: a guess never replaces a value that is there."""
    row = next((r for r in rows() if r["id"] == rid), None)
    if row is None:
        return False
    ent = store.resolve(row["name"], kind=row["kind"])
    if ent and row["field"] in ent["attrs"]:
        return False
    try:
        with store._conn() as c:
            _target(c, row["name"], row["kind"])
    except ValueError:      # since then the name went to a person, an animal or a place
        return False
    got = store.upsert_entity(row["kind"], row["name"], attrs={row["field"]: row["value"]} if row["field"] else None,
                              source="inferred", who=row["who"], why=row["evidence"][-1]["said"], exact=True)
    _close(rid, "kept", reason, got.get("change"))
    if row["field"]:      # a rival guess about the same attribute lost
        for r in rows(name=row["name"]):
            if r["field"] == row["field"]:
                _close(r["id"], "dropped", f"#{rid} was kept instead")
    return True


def _close(rid: int, status: str, reason: str, change_id: int | None = None) -> None:
    with store._conn() as c:
        c.execute("UPDATE inferred SET status=?, reason=?, change_id=COALESCE(?,change_id), reviewed_at=? "
                  "WHERE id=? AND status='inferred'",
                  (status, reason[:200], change_id, _now().isoformat(timespec="seconds"), rid))


def drop(rid: int, reason: str) -> None:
    _close(rid, "dropped", reason)


def undo(change_id: int | None = None, inferred_id: int | None = None) -> str:
    if (change_id is None) == (inferred_id is None):
        raise ValueError("give either change_id or inferred_id.")
    if inferred_id is not None:
        row = next((r for r in rows(LIVE) if r["id"] == inferred_id), None)
        if row is None:
            raise LookupError(f"No open or kept inference #{inferred_id}.")
        if row["status"] == "inferred" or row["change_id"] is None:
            with store._conn() as c:
                c.execute("UPDATE inferred SET status='undone' WHERE id=?", (inferred_id,))
            return f"Undid inferred #{inferred_id} about {row['name']}."
        change_id = row["change_id"]
    got = store.undo_change(change_id)
    return f"Undid change #{change_id} to {got['name']}" + (", which took it off the record." if got["removed"] else ".")


def _changes(name: str | None) -> str:
    out = []
    for h in store.entity_changes(name):
        bits = ["added"] if h["created"] else []
        bits += [f"{k}: {ch.get('before', 'not set')} to {ch.get('after', 'not set')}" for k, ch in h["changes"].items()]
        if h["aliases"] and not h["created"]:
            bits.append("also called " + ", ".join(h["aliases"]))
        out.append(f"#{h['id']} {h['at'][:16].replace('T', ' ')} {h['who']} ({h['source']}) {h['name']}: "
                   + "; ".join(bits) + (f". From: \"{h['why']}\"" if h["source"] == "inferred" else "")
                   + (" [undone]" if h["undone_at"] else ""))
    return "\n".join(out) or "No changes recorded."


def _list(name: str | None) -> str:
    return "\n".join(
        f"#{r['id']} {r['name']}" + (f", {r['field']}: {r['value']}" if r["field"] else " (the house has one)")
        + f", said on {_days(r)} day(s), last {r['last_at'][:10]}. From: \"{r['evidence'][-1]['said']}\""
        for r in rows(name=name)) or "Nothing is waiting as inferred."


def execute(action: str, name: str | None = None, kind: str | None = None, field: str | None = None,
            value: str | None = None, evidence: str | None = None, question: str | None = None,
            change_id: int | None = None, inferred_id: int | None = None) -> str:
    try:
        if action == "save":
            return save(name, evidence, field, value, kind, question)
        if action == "list":
            return _list(name)
        if action == "changes":
            return _changes(name)
        if action == "undo":
            return undo(change_id, inferred_id)
    except (ValueError, LookupError) as e:
        return f"Error: {e}"
    return f"Error: unknown action '{action}'."
