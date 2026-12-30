"""Inferred facts: saved without asking, labelled, never acted on, settled nightly, undoable."""
import datetime as dt
import json

import pytest

import backend
import inferred
import inferred_review
import mcp_server
import model_jobs
import records_store
from tools import records


@pytest.fixture(autouse=True)
def _scratch(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_server, "AUDIT", tmp_path / "audit.jsonl")
    monkeypatch.setattr(inferred, "asking", False)
    monkeypatch.setenv("HESTIA_MCP_WRITES", "1")


def call(tool, **args):
    out = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": tool, "arguments": args}})["result"]
    return out["content"][0]["text"], out["isError"]


def on(monkeypatch, day):
    monkeypatch.setattr(inferred, "_now", lambda: dt.datetime.fromisoformat(day + "T12:00:00"))


def printer(**kw):
    return inferred.save("3D printer", **{"evidence": "the print failed again", **kw})


# --- the printer, end to end over MCP ---------------------------------------------------------

def test_the_printer_from_first_mention_to_undo(monkeypatch):
    on(monkeypatch, "2026-12-30")
    text, bad = call("inferred", action="save", name="3D printer", evidence="ugh, the print failed again",
                     question="What make and model is the 3D printer?")
    assert not bad and "Saved as inferred #1" in text and "don't ask it now" in text
    assert records_store.resolve("3D printer") is None            # not a record yet

    text, _ = call("records", action="entity", name="printer")    # the next time it comes up
    assert "only inferred" in text and "the print failed again" in text
    assert "What make and model" in text
    assert "What make" not in call("records", action="entity", name="3D printer")[0]   # once, not every time

    call("records", action="remember", name="3D printer", kind="asset", attrs={"make": "Bambu", "model": "A1"})
    assert inferred.rows() == [] and inferred.rows(("confirmed",))[0]["question"] is None

    call("records", action="remember", name="3D printer", kind="asset", attrs={"make": "Prusa"})
    call("records", action="remember", name="3D printer", kind="asset", attrs={"notes": "has an AMS"})
    changes, _ = call("inferred", action="changes", name="3D printer")
    assert "make: Bambu to Prusa" in changes
    text, bad = call("inferred", action="undo", change_id=2)
    assert not bad
    # the bad write is gone and the good one after it is not
    assert records_store.resolve("3D printer")["attrs"] == {"make": "Bambu", "model": "A1", "notes": "has an AMS"}


# --- saving -------------------------------------------------------------------------------------

@pytest.mark.parametrize("args", [
    {"name": "Insulin pump"}, {"name": "Ibuprofen"}, {"name": "Shelf", "field": "holds", "value": "her prescriptions"},
    {"name": "Furnace", "field": "interval_days", "value": "90"}, {"name": "Furnace", "field": "Service dates", "value": "05-01"},
    {"name": "Furnace", "field": "make"}, {"name": ""}, {"name": "Furnace", "kind": "person"}])
def test_what_is_refused(args):
    with pytest.raises(ValueError):
        inferred.save(evidence="they said so", **args)
    assert inferred.rows() == []


def test_a_name_that_is_a_person_or_animal_is_refused(db):
    db.upsert_entity("pet", "Juniper", aliases=["June"])
    for name in ("Juniper", "june"):
        with pytest.raises(ValueError):
            inferred.save(name, "June is limping", "colour", "red")


def test_a_guess_never_lands_on_a_loosely_matching_record(db):
    db.upsert_entity("asset", "Printer stand")
    inferred.save("Printer", "my Bambu printer", "make", "Bambu")
    assert inferred.keep(1, "test")
    assert db.resolve("Printer stand")["attrs"] == {} and db.resolve("Printer", kind="asset")["attrs"] == {"make": "Bambu"}


def test_already_on_record_saves_nothing(db):
    db.upsert_entity("asset", "3D printer", attrs={"make": "Bambu"})
    assert "Already on record" in printer() and "Already on record" in printer(field="make", value="bambu")
    assert inferred.rows() == []


def test_read_only_windows_cannot_save_undo_or_use_up_a_question(monkeypatch):
    printer(question="Which model?")
    monkeypatch.delenv("HESTIA_MCP_WRITES")
    assert call("inferred", action="save", name="Saw", evidence="x")[1]
    assert call("inferred", action="undo", inferred_id=1)[1]
    assert "3D printer" in call("inferred", action="list")[0]
    assert "Which model" not in call("records", action="entity", name="3D printer")[0]
    assert inferred.rows()[0]["asked"] == 0


def test_the_tool_follows_the_records_module_and_stays_out_of_the_brain(monkeypatch):
    import tools
    assert "inferred" not in tools._TOOLS
    monkeypatch.setenv("HESTIA_MODULES", "calendar")
    assert "inferred" not in {t["name"] for t in mcp_server._tool_list()}


# --- questions ----------------------------------------------------------------------------------

def test_questions_are_capped_for_the_house_and_for_each_thing(monkeypatch):
    on(monkeypatch, "2026-12-01")
    printer(question="Which model?")
    inferred.save("Bandsaw", "cut it on the bandsaw", question="Which make?")
    assert inferred.next_question("3D printer") == "Which model?"
    assert inferred.next_question("Bandsaw") is None                 # one a day for the house
    on(monkeypatch, "2026-12-02")
    assert inferred.next_question("3D printer") is None              # not again within a week
    assert inferred.next_question("Bandsaw") == "Which make?"
    on(monkeypatch, "2026-12-10")
    assert inferred.next_question("3D printer") == "Which model?"
    on(monkeypatch, "2026-12-30")
    assert inferred.next_question("3D printer") is None              # twice is the end of it


# --- told beats inferred ------------------------------------------------------------------------

def test_a_correction_settles_the_guess_and_it_stays_settled(db):
    printer(field="make", value="Prusa")
    records.execute("remember", name="3D printer", kind="asset", attrs={"make": "Bambu"})
    assert inferred.rows(("corrected",))
    assert "Not saved" in printer(field="make", value="prusa", evidence="another quote")


def test_a_guess_that_disagrees_with_the_record_never_replaces_it(db):
    db.upsert_entity("asset", "3D printer", attrs={"make": "Bambu"})
    assert "The record says Bambu" in printer(field="make", value="Prusa")
    assert not inferred.keep(1, "test")
    assert db.resolve("3D printer")["attrs"] == {"make": "Bambu"}


# --- the nightly review -------------------------------------------------------------------------

def test_said_on_two_days_is_kept_by_code_and_still_marked(monkeypatch, db):
    on(monkeypatch, "2026-12-01")
    printer(field="make", value="Bambu", evidence="the Bambu jammed")
    assert inferred_review.settle(dt.datetime(2026, 12, 1, 23)) == {"kept": 0, "faded": 0}
    on(monkeypatch, "2026-12-03")
    printer(field="make", value="Bambu", evidence="Bambu is printing again")
    assert inferred_review.settle(dt.datetime(2026, 12, 3, 23))["kept"] == 1
    assert db.resolve("3D printer")["attrs"] == {"make": "Bambu"}
    assert "not confirmed by a person" in records.execute("entity", name="3D printer")
    inferred.undo(inferred_id=1)
    assert db.resolve("3D printer") is None
    assert "Not saved" in printer(field="make", value="Bambu", evidence="third")


def test_the_same_quote_again_is_not_more_evidence(monkeypatch):
    for day in ("2026-12-01", "2026-12-02", "2026-12-03"):
        on(monkeypatch, day)
        printer()
    assert inferred_review.settle(dt.datetime(2026, 12, 3, 23))["kept"] == 0


def test_rivals_are_left_for_the_model(monkeypatch):
    for day, q in (("2026-12-01", "a"), ("2026-12-02", "b")):
        on(monkeypatch, day)
        printer(field="make", value="Bambu", evidence="Bambu " + q)
    printer(field="make", value="Prusa", evidence="the Prusa")
    assert inferred_review.settle(dt.datetime(2026, 12, 2, 23))["kept"] == 0
    assert inferred.keep(1, "test") and inferred.rows() == []


def test_silence_fades_a_guess_and_a_new_mention_brings_it_back(monkeypatch):
    on(monkeypatch, "2026-11-01")
    printer()
    assert inferred_review.settle(dt.datetime(2026, 12, 15))["faded"] == 1
    assert "I don't have a record" in records.execute("entity", name="3D printer")
    on(monkeypatch, "2026-12-16")
    printer(evidence="bought filament for the printer")
    assert len(inferred.rows()) == 1


def review(answer):
    rows = inferred_review.waiting()
    return inferred_review.finish(answer, {"shown": {str(r["id"]): r["last_at"] for r in rows}})


def test_the_model_can_only_touch_what_it_was_shown(db):
    printer(field="make", value="Bambu")
    inferred.save("Kayak", "saw a kayak on TV")
    inferred.save("Bandsaw", "maybe the bandsaw")
    verdicts = [{"id": 1, "verdict": "keep", "reason": "plain"}, {"id": 2, "verdict": "drop", "reason": "tv"},
                {"id": 3, "verdict": "delete everything"}, {"id": 99, "verdict": "keep"}, {"id": "1", "verdict": "drop"}, 7]
    assert review("Here you go:\n```json\n" + json.dumps(verdicts) + "\n```") == {"kept": 1, "dropped": 1, "left": 1}
    assert db.resolve("3D printer")["attrs"] == {"make": "Bambu"}
    assert [r["name"] for r in inferred.rows()] == ["Bandsaw"]
    assert inferred_review.waiting() == []            # not asked again until there is new evidence


def test_new_evidence_after_the_model_was_asked_voids_its_verdict(monkeypatch):
    on(monkeypatch, "2026-12-01")
    printer()
    shown = {"1": inferred.rows()[0]["last_at"]}
    on(monkeypatch, "2026-12-02")
    printer(evidence="new quote")
    inferred_review.finish('[{"id":1,"verdict":"drop"}]', {"shown": shown})
    assert len(inferred.rows()) == 1


def test_a_model_that_is_down_or_babbling_changes_nothing(monkeypatch):
    printer()
    for reply in (RuntimeError("down"), "I think they are all fine."):
        def complete(*a, **k):
            if isinstance(reply, Exception):
                raise reply
            return {"content": reply}
        monkeypatch.setattr(backend, "complete", complete)
        assert inferred_review.main() == 1
        assert inferred.rows()[0]["status"] == "inferred"


def test_with_the_model_on_a_phone_the_review_waits_and_then_finishes(monkeypatch):
    printer()
    monkeypatch.setattr(backend, "deferred", lambda: True)
    assert inferred_review.main() == 0
    assert model_jobs.drain(lambda req: {"content": '[{"id":1,"verdict":"keep","reason":"ok"}]'})["done"] == 1
    assert records_store.resolve("3D printer", kind="asset")


# --- history on every entity write ----------------------------------------------------------------

def test_undo_refuses_rather_than_clobber(db):
    db.upsert_entity("asset", "Mower", attrs={"make": "Toro"})
    db.upsert_entity("asset", "Mower", attrs={"make": "Honda"})
    db.log_event("chore", subject="Mower", action="oiled")
    with pytest.raises(ValueError, match="changed after"):
        db.undo_change(1)
    db.undo_change(2)
    with pytest.raises(ValueError, match="already undone"):
        db.undo_change(2)
    with pytest.raises(ValueError, match="other records"):
        db.undo_change(1)
    with pytest.raises(ValueError, match="itself an undo"):
        db.undo_change(3)
    with pytest.raises(LookupError):
        db.undo_change(99)
    assert db.resolve("Mower")["attrs"] == {"make": "Toro"}


def test_undo_takes_back_an_alias_and_a_write_that_changed_nothing_leaves_no_trace(db):
    db.upsert_entity("asset", "Mower", attrs={"make": "Toro"})
    db.upsert_entity("asset", "Mower", attrs={"make": "Toro"})
    assert len(db.entity_changes()) == 1
    db.upsert_entity("asset", "Mower", aliases=["Old Red"])
    db.undo_change(2)
    assert db.resolve("Old Red") is None and db.resolve("Mower")
