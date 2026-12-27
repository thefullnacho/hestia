"""capabilities: "what can you do?" is answered by code from what this box has configured."""
import asyncio

import pytest

import backend
import capabilities
import hestia


@pytest.mark.parametrize("text", [
    "What can you do?", "what can you do", "Hestia, what can you do?", "hey what can you help me with?",
    "What do you do?", "How can you help?", "how can you help me", "What are you good at?",
    "What can I ask you?", "what tools do you have?", "help", "Help!",
])
def test_bare_capability_questions_match(text):
    assert capabilities.is_question(text)


@pytest.mark.parametrize("text", [
    "what can you do about the aphids on the kale?", "help me log a harvest",
    "can you help me find a recipe", "what do you know about blueberries", "", "do it",
])
def test_real_requests_do_not(text):
    assert not capabilities.is_question(text)


@pytest.fixture
def bare_box(monkeypatch):
    for k in ("HA_TOKEN", "HESTIA_LAT", "HESTIA_LON", "SEARXNG_URL", "SONARR_KEY", "RADARR_KEY", "LIDARR_KEY"):
        monkeypatch.delenv(k, raising=False)


def test_a_pilot_box_offers_nothing_it_cannot_reach(bare_box):
    out = capabilities.answer()
    assert "reminder" in out.lower() and "library" in out.lower()
    assert "calendar" in out   # the calendar is Hestia's own now, not Home Assistant's
    for absent in ("lights", "shopping", "weather", "movies", "Search the web"):
        assert absent not in out


def test_configured_pieces_appear(bare_box, monkeypatch):
    monkeypatch.setenv("HESTIA_LAT", "41.1")
    monkeypatch.setenv("HESTIA_LON", "-73.4")
    monkeypatch.setenv("SONARR_KEY", "k")
    out = capabilities.answer()
    assert "weather" in out and "movies" in out and "lights" not in out
    monkeypatch.setenv("HA_TOKEN", "t")
    out = capabilities.answer()
    assert "lights" in out and "shopping list" in out and "calendar" in out and "Search the web" in out


def test_the_turn_never_reaches_the_model(bare_box, monkeypatch):
    async def boom(*a, **kw):
        raise AssertionError("the model was called")
    monkeypatch.setattr(backend, "ollama_chat", boom)
    monkeypatch.setattr(backend, "chat", boom)
    out = asyncio.run(hestia.run_agent([{"role": "user", "content": "What can you do?"}]))
    assert out == capabilities.answer()


def test_it_is_not_note_taken_or_claim_guarded():
    msgs = [{"role": "user", "content": "what can you do?"}]
    assert hestia._note_task(msgs, capabilities.answer()) is None


def test_a_pilot_box_is_never_offered_a_tool_it_cannot_serve(bare_box, monkeypatch):
    """Jon's box offered search with no SearXNG behind it, and the raw error reached him."""
    monkeypatch.setattr(capabilities, "unavailable_tools", capabilities._unavailable_tools)
    assert capabilities.unavailable_tools() == {"home", "shopping", "media", "search", "weather"}
    import routing
    # The calendar is Hestia's own store, so a box with no Home Assistant still offers it.
    assert "calendar" in {s["function"]["name"] for s in routing.request_schemas("what's on the calendar this week")}
    for text in ("search the web for github.com news", "turn on the kitchen lights", "what's the weather"):
        names = {s["function"]["name"] for s in routing.request_schemas(text)}
        assert not names & capabilities.unavailable_tools(), text
    monkeypatch.setenv("HA_TOKEN", "t")
    assert capabilities.unavailable_tools() == {"media"}
