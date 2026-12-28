"""Pending reminders visible to a trusted caller. No agent, delivery or write dependencies."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing

import config
import records_store

LIST_LIMIT = 50


def pending(
    conn: sqlite3.Connection,
    *,
    person: str | None,
    operator: bool = False,
    limit: int | None = LIST_LIMIT,
    offset: int = 0,
) -> list[dict]:
    """Adapters supply identity, never tool arguments. None as a limit is for local filtering."""
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("Invalid reminder limit")
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise ValueError("Invalid reminder offset")
    sql = "SELECT id,due_at,text FROM reminders WHERE fired_at IS NULL"
    params = []
    if operator is True and person is None:
        pass
    elif (
        operator is False
        and isinstance(person, str)
        and re.fullmatch(r"[a-z0-9_]{1,32}", person)
        and person.strip("_")
    ):
        sql += " AND (person IS NULL OR person='' OR person=?)"
        params.append(person)
    else:
        raise PermissionError("Invalid reminder caller")
    sql += " ORDER BY due_at,id"
    sql += " LIMIT ? OFFSET ?"
    params.extend((limit if limit is not None else -1, offset))
    return [
        {"id": rid, "due_at": due, "text": text}
        for rid, due, text in conn.execute(sql, params)
    ]


def for_process(*, offset: int = 0, limit: int = LIST_LIMIT) -> list[dict]:
    """Only an absent HESTIA_PERSON means the legacy trusted operator. Fail closed on typos."""
    person = config.person()
    operator = "HESTIA_PERSON" not in os.environ
    uri = records_store.DB_PATH.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn:
        return pending(conn, person=person, operator=operator, offset=offset, limit=limit)
