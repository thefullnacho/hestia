import sqlite3

import mcp_server
import pytest
import tools

import reminder_reads


def seed(db):
    with db._conn() as conn:
        conn.executemany(
            "INSERT INTO reminders(person,text,due_at,created_at,fired_at) VALUES(?,?,'2031-02-01T08:00:00','2030',?)",
            [("other", "private", None)] * 55
            + [
                ("reader", "mine", None),
                (None, "shared", None),
                ("", "legacy", None),
                ("reader", "fired", "2031"),
                ("other", "late", None),
            ],
        )


def test_scope_before_limit_and_stable_ties(db, monkeypatch):
    seed(db)
    monkeypatch.setenv("HESTIA_PERSON", "Reader")
    rows = reminder_reads.for_process()
    assert [r["text"] for r in rows] == ["mine", "shared", "legacy"]
    assert set(rows[0]) == {"id", "due_at", "text"}
    with db._conn() as conn:
        assert reminder_reads.pending(conn, person="reader", limit=2) == rows[:2]
        for who, operator in [(None, False), ("reader", True), ("", False)]:
            with pytest.raises(PermissionError):
                reminder_reads.pending(conn, person=who, operator=operator)
    monkeypatch.delenv("HESTIA_PERSON")
    assert len(reminder_reads.for_process()) == 50
    assert all(r["text"] == "private" for r in reminder_reads.for_process())


@pytest.mark.parametrize("actor", ["", " ", "bad/name", "_", "a" * 33])
def test_bad_name_never_means_operator(actor, db, monkeypatch):
    seed(db)
    monkeypatch.setenv("HESTIA_PERSON", actor)
    assert tools.dispatch("reminder", {"action": "list"}).startswith("Error:")
    text, error = mcp_server._call("reminder", {"action": "list"})
    assert error and "private" not in text


def test_no_caller_override(db, monkeypatch):
    seed(db)
    monkeypatch.setenv("HESTIA_PERSON", "reader")
    for extra in ({"person": "other"}, {"operator": True}):
        args = {"action": "list", **extra}
        assert tools.dispatch("reminder", args).startswith("Error:")
        assert mcp_server._call("reminder", args)[1]


def test_missing_store_is_not_an_empty_list(db, monkeypatch):
    monkeypatch.setenv("HESTIA_PERSON", "reader")
    assert not db.DB_PATH.exists()
    assert tools.dispatch("reminder", {"action": "list"}).startswith("Error:")
    assert not db.DB_PATH.exists()
    with db._conn():
        pass
    assert reminder_reads.for_process() == []
    assert tools.dispatch("reminder", {"action": "list"}) == "No reminders pending."
    with sqlite3.connect(":memory:") as conn, pytest.raises(sqlite3.OperationalError):
        reminder_reads.pending(conn, person="reader")


def test_continuation_is_scoped_and_nonnegative(db, monkeypatch):
    seed(db)
    monkeypatch.setenv("HESTIA_PERSON", "other")
    first = tools.dispatch("reminder", {"action": "list"})
    assert "offset=50" in first and "late" not in first
    second = tools.dispatch("reminder", {"action": "list", "offset": 50})
    assert "late" in second and "mine" not in second and "offset=" not in second
    for offset in (-1, True, 1000001):
        assert tools.dispatch("reminder", {"action": "list", "offset": offset}).startswith("Error:")
