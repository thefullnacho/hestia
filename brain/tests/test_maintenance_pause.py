"""Pausing maintenance reminders by talking: which assets a spoken name means, when a pause ends,
and that a pause hides a reminder everywhere without counting as service."""
from __future__ import annotations

import datetime as dt

import pytest

import capabilities
import guards
import routing
import tool_contract
import tools
from tools import records

NAMES = ["AC Guest", "AC Living", "AC Master", "Furnace", "Washing Machine"]


@pytest.fixture
def house(db):
    for n in NAMES:
        db.upsert_entity("asset", n, attrs={"interval_days": 30})
    db.upsert_entity("asset", "Lawn Mower")     # no schedule
    return db


def due(db, now=None):
    return sorted(d["name"] for d in db.due_assets(now))


@pytest.mark.parametrize("said", ["the ACs", "ACs", "AC's", "all the ACs", "all three ACs", "the A/Cs", "AC units",
                                  "the window AC units", "the air conditioners", "air conditioning units",
                                  "AC Guest, AC Living and AC Master"])
def test_a_plural_means_all_of_them_and_nothing_that_merely_contains_ac(house, said):
    reply = records.execute("pause", name=said)
    assert reply == ("Paused maintenance reminders for AC Guest, AC Living and AC Master "
                     "until you say to resume them.")
    assert due(house) == ["Furnace", "Washing Machine"]


@pytest.mark.parametrize("said,name", [("AC Guest", "AC Guest"), ("the guest room AC", "AC Guest"),
                                       ("master bedroom air conditioner", "AC Master"),
                                       ("the furnace maintenance reminders", "Furnace")])
def test_one_named_item(house, said, name):
    records.execute("pause", name=said)
    assert [p["name"] for p in house.paused_assets()] == [name]


@pytest.mark.parametrize("said", ["the AC", "both ACs", "the air conditioner"])
def test_an_unclear_name_asks_and_changes_nothing(house, said):
    reply = records.execute("pause", name=said)
    assert reply.startswith("Which one: AC Guest, AC Living, AC Master")
    assert house.paused_assets() == []


@pytest.mark.parametrize("said", ["the dehumidifier", "Lawn Mower", "all of them", "AC Guest and the boiler"])
def test_no_match_changes_nothing_and_mints_nothing(house, said):
    reply = records.execute("pause", name=said)
    assert reply.startswith("Not found") and "Furnace" in reply
    assert house.paused_assets() == [] and house.resolve("the dehumidifier") is None


def test_resume_brings_back_what_is_due(house):
    records.execute("pause", name="the ACs")
    assert records.execute("resume", name="the guest AC").startswith("Resumed maintenance reminders for AC Guest.")
    reply = records.execute("resume", name="the ACs")
    assert reply.startswith("Resumed maintenance reminders for AC Living and AC Master. Due now: AC Living (every 30 days")
    assert due(house) == sorted(NAMES)
    assert records.execute("resume", name="the ACs").startswith("Already active")


def test_resume_the_ac_means_the_only_paused_one(house):
    records.execute("pause", name="AC Master")
    assert "for AC Master." in records.execute("resume", name="the AC")


def test_resume_everything(house):
    records.execute("pause", name="the ACs")
    records.execute("resume", name="everything")
    assert house.paused_assets() == []


def test_a_pause_is_not_a_service(house):
    old = (dt.datetime.now() - dt.timedelta(days=40)).isoformat(timespec="seconds")
    house.log_event("service", subject="Furnace", action="serviced", ts=old)
    records.execute("pause", name="Furnace")
    records.execute("resume", name="Furnace")
    row = next(d for d in house.due_assets() if d["name"] == "Furnace")
    assert row["days_since"] == 40


def test_service_while_paused_counts_but_does_not_resume(house):
    records.execute("pause", name="Furnace")
    house.log_event("service", subject="Furnace", action="serviced")
    assert [p["name"] for p in house.paused_assets()] == ["Furnace"]
    assert "Due now" not in records.execute("resume", name="Furnace")


def test_a_pause_with_an_end_date_runs_out_by_itself(house):
    end = dt.date.today() + dt.timedelta(days=60)
    reply = records.execute("pause", name="Furnace", until=end.isoformat())
    assert f"until {end:%B} {end.day}, {end.year}" in reply
    noon = dt.datetime.combine(end, dt.time(12))
    assert "Furnace" not in due(house, noon - dt.timedelta(days=1))
    assert "Furnace" in due(house, noon)
    # Repeating the pause without a date keeps the date.
    assert records.execute("pause", name="Furnace").startswith("Already paused: Furnace (since ")
    assert house.paused_assets()[0]["until"] == end.isoformat()


def test_until_reads_months_and_refuses_what_it_cannot_read(house):
    today = dt.date.today()
    for month in range(1, 13):
        got = dt.date.fromisoformat(records._until_date(f"in {dt.date(2000, month, 1):%B}"))
        assert (got.month, got.day) == (month, 1) and 0 < (got - today).days <= 366
    for bad in ("spring", "yesterday-ish", "2020-05-01", "today"):
        assert records.execute("pause", name="Furnace", until=bad).startswith("Error: couldn't read")
    assert house.paused_assets() == []


def test_fixed_dates_missed_while_paused_are_due_afterwards(db):
    db.upsert_entity("asset", "Boiler", attrs={"annual_service_date": "10-01", "annual_service_start_year": 2020})
    records.execute("pause", name="Boiler")
    assert db.due_assets() == []
    records.execute("resume", name="Boiler")
    assert [d["name"] for d in db.due_assets()] == ["Boiler"]


def test_paused_items_stay_visible(house):
    pytest.importorskip("fastapi.testclient")
    from fastapi.testclient import TestClient
    import hestia
    records.execute("pause", name="the ACs", detail="out of the windows")
    said = records.execute("due")
    assert "Paused, not reminding: AC Guest (since" in said and "AC Living: every" not in said
    body = TestClient(hestia.app).get("/maintenance/due").json()
    assert body["count"] == 2
    assert body["paused"][0] == {"name": "AC Guest", "since": dt.date.today().isoformat(), "until": None,
                                 "reason": "out of the windows"}


def test_the_board_drops_it_at_once(house):
    import board
    now = dt.datetime.now().astimezone()
    assert "Furnace" in {i["title"] for i in board._assets(now)}
    board._home_cache = (0.0, [])
    records.execute("pause", name="Furnace")
    assert board._home_cache is None
    assert "Furnace" not in {i["title"] for i in board._assets(now)}


def test_log_cannot_write_a_pause_by_hand(house):
    assert records.execute("log", kind="maintenance_pause", subject="Furnace").startswith("Error")
    assert house.paused_assets() == []


def test_receipts(house):
    def status(**args):
        return tool_contract.receipt("records", args, records.execute(**args)).status
    assert status(action="pause", name="the ACs") == "succeeded"
    assert status(action="pause", name="the ACs") == "succeeded"      # already paused
    assert status(action="resume", name="the ACs") == "succeeded"
    assert status(action="pause", name="the AC") == "failed"
    assert status(action="pause", name="the boiler") == "failed"
    assert status(action="pause", name="Furnace", until="spring") == "failed"
    assert tool_contract.validate("records", {"action": "pause"}, tools.SCHEMAS)


@pytest.mark.parametrize("text", ["I pulled the ACs out, pause the reminders", "stop reminding me about the AC filters",
                                  "the ACs are back in, turn the reminders back on", "pause the maintenance reminders"])
def test_the_records_tool_is_offered(house, monkeypatch, text):
    monkeypatch.setattr(capabilities, "unavailable_tools", lambda: set())
    assert "records" in {s["function"]["name"] for s in routing.request_schemas(text)}


@pytest.mark.parametrize("text", ["remind me to put the bins out", "set a timer to start the rice",
                                  "stop the timer", "turn the living room lights off and put on the lamp"])
def test_other_requests_do_not_gain_it(house, monkeypatch, text):
    monkeypatch.setattr(capabilities, "unavailable_tools", lambda: set())
    assert not routing.pauses_maintenance(text)


def test_a_claimed_pause_needs_a_tool():
    for said in ("I've paused the AC maintenance reminders.", "AC maintenance is now paused.",
                 "Paused the reminders for the ACs."):
        assert guards.claims_action(said)
    assert not guards.claims_action("The furnace needs maintenance every year.")
    assert not guards.claims_action("I could pause those reminders if you like.")


def test_after_web_content_only_an_explicit_pause_may_write(house):
    assert "records" in routing.asked_writes("pause the AC maintenance reminders")
    assert "records" not in routing.asked_writes("how do I start maintenance on a furnace")
