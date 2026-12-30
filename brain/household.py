"""The shared household handoff. Facts, names and links are proposals: only the local reviewer can
apply one. Open tasks, finished tasks and counts may be saved directly by a client in save mode,
marked unreviewed, and each can be undone (operator decision, 2026-12-30)."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import inventory_store
import records_store
import screen
from inferred import HEALTH

KINDS = ("person", "pet", "place", "asset")
PAGE = 20
MAX_UNREVIEWED = 20  # open tasks saved without review, so nothing can bury the real ones
DDL = """CREATE TABLE IF NOT EXISTS household_proposals(
    id INTEGER PRIMARY KEY, caller TEXT NOT NULL, request_id TEXT NOT NULL,
    payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    created TEXT NOT NULL, decided TEXT, closed_by INTEGER,
    UNIQUE(caller,request_id))"""


# A task is open when a person approved it or a client saved it, and nothing has closed it.
OPEN = (
    "status IN ('approved','saved') AND closed_by IS NULL "
    "AND json_extract(payload,'$.next_step') IS NOT NULL"
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_text(value, limit):
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise ValueError(
            f"Use 1 to {limit} printable characters without surrounding spaces."
        )


def canonical(batch):
    if not isinstance(batch, dict) or set(batch) - {
        "entities",
        "links",
        "fact",
        "next_step",
        "closes",
    }:
        raise ValueError("Invalid batch fields.")
    if not batch:
        raise ValueError("Empty proposal.")
    for field, limit in (("fact", 500), ("next_step", 240)):
        if field in batch:
            check_text(batch[field], limit)
    if "closes" in batch and (
        type(batch["closes"]) is not int or not 0 < batch["closes"] < 2**63
    ):
        raise ValueError("Use an open step's proposal id.")
    seen = set()
    for field, keys in (
        ("entities", {"name", "kind"}),
        ("links", {"subject", "relation", "object"}),
    ):
        if field not in batch:
            continue
        rows = batch[field]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
            raise ValueError(f"Supply 1 to 10 {field}.")
        for item in rows:
            if not isinstance(item, dict) or set(item) != keys:
                raise ValueError(f"Invalid {field} entry.")
            for value in item.values():
                check_text(value, 80)
            if field == "entities":
                if item["kind"] not in KINDS or item["name"].casefold() in seen:
                    raise ValueError("Use a supported kind and unique names.")
                seen.add(item["name"].casefold())
    return json.dumps(batch, sort_keys=True)


def receipt(row):
    return {
        k: row[k]
        for k in (
            "id",
            "request_id",
            "caller",
            "status",
            "created",
            "decided",
            "closed_by",
        )
    }


def check_request(request_id):
    if not isinstance(request_id, str) or not re.fullmatch(
        r"[a-zA-Z0-9_-]{1,64}", request_id
    ):
        raise ValueError(
            "Use a stable 1 to 64 character request_id with letters, digits, _ or -."
        )


def propose(caller, request_id, batch):
    check_request(request_id)
    payload = canonical(batch)
    with closing(records_store._conn()) as c, c:
        c.execute(DDL)
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM household_proposals WHERE caller=? AND request_id=?",
            (caller, request_id),
        ).fetchone()
        if row is None:
            duplicate = c.execute(
                "SELECT id FROM household_proposals WHERE payload=? AND status IN ('pending','approved','saved') "
                "AND closed_by IS NULL LIMIT 1",
                (payload,),
            ).fetchone()
            if duplicate:
                raise ValueError(
                    f"Already proposed as #{duplicate['id']}. Check pending and approved."
                )
            if (
                "closes" in batch
                and not c.execute(
                    f"SELECT 1 FROM household_proposals WHERE id=? AND {OPEN}",
                    (batch["closes"],),
                ).fetchone()
            ):
                raise ValueError("Step is not open.")
            row = c.execute(
                "INSERT INTO household_proposals(caller,request_id,payload,created) VALUES(?,?,?,?) RETURNING *",
                (caller, request_id, payload, now()),
            ).fetchone()
        if row["payload"] != payload:
            raise ValueError("Request id already used for a different proposal.")
        return receipt(row)


def save(caller, request_id, task=None, closes=None, outcome=None, item=None, amount=None):
    """Save one open task, or a finished task and/or a count, now and without review. The row,
    the task it closes and the count commit together. Retrying the same request returns the
    first receipt."""
    check_request(request_id)
    batch = {}
    if task is not None:
        check_text(task, 240)
        batch["next_step"] = task
    if closes is not None:
        if type(closes) is not int or not 0 < closes < 2**63:
            raise ValueError("Use an open task's id.")
        batch["closes"] = closes
    if outcome is not None:
        check_text(outcome, 240)
        batch["outcome"] = outcome
    if (item is None) != (amount is None):
        raise ValueError("Give item and amount together.")
    if item is not None:
        check_text(item, 80)
        check_text(amount, 80)
        batch["count"] = {"item": item, "amount": amount}
    if not batch or (outcome is not None and closes is None):
        raise ValueError("Nothing to save.")
    words = " ".join(v for v in (task, outcome, item, amount) if v)
    if HEALTH.search(words) or (
        item and inventory_store.category_of(item)[0] == "medicine"
    ):
        raise ValueError("Health and medicine need a person's review. Use propose.")
    if why := screen.refused(task, outcome, item, amount):
        raise ValueError(
            f"That mentions {why}, so it needs a person's review. Say it plainly without that, or use propose."
        )
    payload = json.dumps(batch, sort_keys=True)
    with closing(records_store._conn()) as c, c:
        c.execute(DDL)
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM household_proposals WHERE caller=? AND request_id=?",
            (caller, request_id),
        ).fetchone()
        if row is not None:
            stored = json.loads(row["payload"])
            stored.pop("counted", None)
            if stored != batch:
                raise ValueError("Request id already used for a different change.")
            return {**receipt(row), "saved": stored}
        if task is not None:
            same = c.execute(
                "SELECT id FROM household_proposals WHERE (status='pending' OR "
                f"({OPEN})) AND lower(json_extract(payload,'$.next_step'))=lower(?) LIMIT 1",
                (task,),
            ).fetchone()
            if same:
                raise ValueError(f"Already there as #{same['id']}.")
        if task is not None:
            waiting = c.execute(
                f"SELECT COUNT(*) FROM household_proposals WHERE status='saved' AND {OPEN}"
            ).fetchone()[0]
            if waiting >= MAX_UNREVIEWED:
                raise ValueError(
                    f"{waiting} unreviewed tasks are already open. Finish or undo some first."
                )
        if item is not None:
            batch["counted"] = inventory_store.count_in(c, item, amount, caller)
        row = c.execute(
            "INSERT INTO household_proposals(caller,request_id,payload,status,created,decided) "
            "VALUES(?,?,?,'saved',?,?) RETURNING *",
            (caller, request_id, json.dumps(batch, sort_keys=True), now(), now()),
        ).fetchone()
        if closes is not None:
            if not c.execute(
                f"UPDATE household_proposals SET closed_by=? WHERE id=? AND {OPEN}",
                (row["id"], closes),
            ).rowcount:
                raise ValueError("Task is not open. Check open.")
        done = {k: v for k, v in batch.items() if k != "counted"}
        if item is not None:
            done["count"] = {"item": batch["counted"]["item"], "amount": amount}
        return {**receipt(row), "saved": done}


def undo(caller, change_id):
    """Take back one directly saved change: the task goes, or reopens, and its count is removed.
    What was saved since is left alone."""
    if type(change_id) is not int or not 0 < change_id < 2**63:
        raise ValueError("Use the id of a saved change.")
    with closing(records_store._conn()) as c, c:
        c.execute(DDL)
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM household_proposals WHERE id=? AND status='saved'",
            (change_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Only a saved change can be undone. Check saved.")
        if row["closed_by"]:
            raise ValueError(
                f"That task was finished by #{row['closed_by']}. Undo that first."
            )
        batch = json.loads(row["payload"])
        if "closes" in batch:
            c.execute(
                "UPDATE household_proposals SET closed_by=NULL WHERE id=? AND closed_by=?",
                (batch["closes"], change_id),
            )
        if "counted" in batch:
            inventory_store.take_back(c, batch["counted"], caller)
        return receipt(
            c.execute(
                "UPDATE household_proposals SET status='undone',decided=? WHERE id=? RETURNING *",
                (now(), change_id),
            ).fetchone()
        )


def resolve(c, name, kind=None):
    # No fuzzy matches or alias reassignment during a reviewed operation.
    matches = c.execute(
        "SELECT DISTINCT e.id,e.kind FROM entities e LEFT JOIN aliases a ON a.entity_id=e.id "
        "WHERE a.alias=? OR lower(e.name)=lower(?)",
        (name.lower(), name),
    ).fetchall()
    if (
        len(matches) == 1
        and matches[0]["kind"] in KINDS
        and kind in (None, matches[0]["kind"])
    ):
        return matches[0]["id"]
    if matches or kind is None:
        raise ValueError(f"Unknown or conflicting household name: {name}")
    eid = c.execute(
        "INSERT INTO entities(kind,name,created_at) VALUES(?,?,?)",
        (kind, name, records_store._now()),
    ).lastrowid
    c.execute("INSERT INTO aliases(alias,entity_id) VALUES(?,?)", (name.lower(), eid))
    return eid


def decide(reviewed, approve):
    """Trusted local UI only. Commit directory, links, task transition and decision together."""
    if type(approve) is not bool:
        raise ValueError("Expected a review decision.")
    with closing(records_store._conn()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM household_proposals WHERE id=?", (reviewed["id"],)
        ).fetchone()
        if not row or entry(row) != reviewed or row["status"] != "pending":
            raise ValueError("Review has changed. Refresh before deciding.")
        batch = reviewed["batch"]
        if approve:
            for item in batch.get("entities", []):
                resolve(c, item["name"], item["kind"])
            for link in batch.get("links", []):
                triple = (
                    resolve(c, link["subject"]),
                    link["relation"],
                    resolve(c, link["object"]),
                )
                if not c.execute(
                    "SELECT 1 FROM relations WHERE from_id=? AND rel=? AND to_id=?",
                    triple,
                ).fetchone():
                    c.execute(
                        "INSERT INTO relations(from_id,rel,to_id,created_at) VALUES(?,?,?,?)",
                        (*triple, records_store._now()),
                    )
            if "closes" in batch:
                updated = c.execute(
                    f"UPDATE household_proposals SET closed_by=? WHERE id=? AND {OPEN}",
                    (row["id"], batch["closes"]),
                )
                if not updated.rowcount:
                    raise ValueError("Step is no longer open.")
        c.execute(
            "UPDATE household_proposals SET status=?,decided=? WHERE id=?",
            ("approved" if approve else "rejected", now(), row["id"]),
        )


def entry(row):
    batch = json.loads(row["payload"])
    if counted := batch.pop("counted", None):
        batch["count"]["item"] = counted["item"]
    # Only a person's approval makes something reviewed. A client saved the rest on its own.
    return {**receipt(row), "reviewed": row["status"] == "approved", "batch": batch}


def read(view="overview", offset=0):
    """An explicit shared records view. Never project private memories or arbitrary attributes."""
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise ValueError("Invalid offset.")
    if view not in (
        "overview",
        "directory",
        "links",
        "pending",
        "approved",
        "open",
        "rejected",
        "saved",
    ):
        raise ValueError("Unknown view.")
    sections = ("directory", "links", "open", "pending", "approved", "saved")
    if view == "overview" and offset:
        raise ValueError("Page a single section by name.")
    path = records_store.DB_PATH
    try:
        path.stat()
    except FileNotFoundError:
        empty = (
            {name: {"items": []} for name in sections}
            if view == "overview"
            else {"items": []}
        )
        return {"state": "uninitialized", **empty}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as c:
        c.row_factory = sqlite3.Row
        c.execute("BEGIN")
        has_queue = c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='household_proposals'"
        ).fetchone()
        kinds = "('person','pet','place','asset')"
        directory = (
            f"SELECT id,kind,name FROM entities WHERE kind IN {kinds} ORDER BY id"
        )
        links = (
            "SELECT r.id,r.from_id,a.name AS subject,r.rel AS relation,r.to_id,b.name AS object "
            "FROM relations r JOIN entities a ON a.id=r.from_id JOIN entities b ON b.id=r.to_id "
            f"WHERE a.kind IN {kinds} AND b.kind IN {kinds} ORDER BY r.id"
        )

        def page(section):
            limit = 5 if view == "overview" else PAGE
            if section in ("directory", "links"):
                query = directory if section == "directory" else links
                params = []
                render = dict
            elif has_queue:
                query = "SELECT * FROM household_proposals WHERE "
                query += OPEN if section == "open" else "status=?"
                params = [] if section == "open" else [section]
                query += " ORDER BY id DESC"
                render = receipt if section == "rejected" else entry
            else:
                return {"items": []}
            rows = c.execute(
                query + " LIMIT ? OFFSET ?", (*params, limit + 1, offset)
            ).fetchall()
            result = {"items": [render(row) for row in rows[:limit]]}
            if len(rows) > limit:
                result["next_offset"] = offset + limit
            return result

        if view != "overview":
            return page(view)
        return {name: page(name) for name in sections}
