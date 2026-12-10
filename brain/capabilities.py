"""What Hestia can do, answered by code, not the model.

An open "what can you do?" is the first thing a new household asks, and a small model (the
phone's 1.7B) improvises a poor answer to it, while "what tools do you have?" works only because
the tool list sits in its prompt. The answer is a fact about this box, so it is built here from
what the box has configured: no model, no network. Lines for Home Assistant, media and search
appear only where those are set up, so a pilot box never offers lights it cannot reach.
"""
from __future__ import annotations

import os
import re

import modules

_ASK = re.compile(
    r"^(?:hey |hi |ok |so |and )?(?:hestia[, ]+)?"
    r"(?:what (?:can|could) (?:you|hestia) (?:do|help (?:me )?with)|"
    r"what (?:do|does) (?:you|hestia) do|"
    r"what are you (?:able to do|good at|for)|"
    r"what (?:can|should) i (?:ask|use) (?:you|hestia)(?: for| to do)?|"
    r"how (?:can|do|could) (?:you|hestia) help(?: me)?|"
    r"what (?:tools|features|skills) do you have|"
    r"help)"
    r"(?: me)?(?: here| today| exactly)?\s*[?.!]*\s*$", re.I)


def is_question(text: str) -> bool:
    """Only a bare capability question: anything more ("what can you do about the aphids")
    is a real request and goes to the model as usual."""
    return bool(_ASK.match((text or "").strip()))


def _has_home_assistant() -> bool:
    return bool(os.environ.get("HA_TOKEN"))


def _has_location() -> bool:
    return bool(os.environ.get("HESTIA_LAT") and os.environ.get("HESTIA_LON")) or _has_home_assistant()


def _has_media() -> bool:
    return any(os.environ.get(k) for k in ("SONARR_KEY", "RADARR_KEY", "LIDARR_KEY"))


def _has_search() -> bool:
    # The default SearXNG lives beside the operator's Home Assistant; a pilot box has neither.
    return bool(os.environ.get("SEARXNG_URL")) or _has_home_assistant()


def unavailable_tools() -> set[str]:
    """Tools this box cannot serve, so the model is never offered them. A pilot box offered
    `search` with no SearXNG behind it, and its small model called it badly and showed the
    person the raw error (Jon's box, 2026-12-08); a call that could only fail is a tool the
    model should not see. Same checks as answer(), so the two never disagree. A tool whose
    module this box has not turned on (modules.py) is off the same way."""
    return _off()


def _off() -> set[str]:
    """unavailable_tools() itself, under a name the tests leave alone (conftest stands in for
    unavailable_tools so the suite sees a fully configured box; answer() must stay real)."""
    off = modules.off_tools()
    if not _has_home_assistant():
        off |= {"home", "shopping"}
    if not _has_media():
        off.add("media")
    if not _has_search():
        off.add("search")
    if not _has_location():
        off.add("weather")
    return off


def answer() -> str:
    on = modules.enabled()
    lines = ["Remind you of things, and send the reminder to your phone"]
    if "calendar" in on:
        lines.append("Keep the household calendar: who has what, repeats, one-off changes, and alerts on each phone")
    if "records" in on:
        lines.append("Keep the house's records: harvests, animals, maintenance and service, wildlife")
    if "inventory" in on:
        lines.append("Track what you have on hand and where it was last put")
    if "library" in on:
        lines.append("Answer how-to questions from your library, and show the passage it came from")
    if "recipes" in on:
        lines.append("Save and find recipes")
    if "goals" in on:
        lines.append("Plan household goals and keep track of the steps")
    lines.append("Remember facts about your home, once you approve them on Today")
    if "library" in on:
        lines.append("Write up house guides and notes on things you own")
    off = _off()
    if "weather" not in off:
        lines.append("Check the weather, rain and frost for your place")
    if "home" not in off:
        lines += ["Turn lights and devices on and off",
                  "Keep the shopping list"]
    if "media" not in off:
        lines.append("Find and request movies, shows and music")
    if "search" not in off:
        lines.append("Search the web for you")
    return ("Here's what I can do in this house:\n"
            + "\n".join(f"- {line}" for line in lines)
            + "\n\nJust ask in plain words, like \"remind me to check the hens at 5\" or "
              "\"how do I prune blueberries?\". Today in the menu shows what's due, instantly.")
