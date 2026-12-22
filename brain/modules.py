"""Which features this box has turned on: the core every box runs, plus opt-in modules.

A household's box carries the core (chat, Today, reminders, the memory inbox, weather where the
box has a location, status) and only the modules it asked for: a friend who wants a calendar gets
the core and `calendar`, and never sees the operator's litter board or chore queue. The list is
per box, not per person, read once from HESTIA_MODULES (comma separated, set in the brain's unit
by deploy/pilot/setup.sh). Unset, or "all", turns every module on, so the operator's box is
unchanged.

Everything that lists features reads this one table: the tools offered to the model
(capabilities.unavailable_tools), the skill packs, the Today sections, the app's menu (through
/health), the API routers, and "what can you do?". A tool or skill that belongs to no module or
to two fails a test, so a new one cannot slip in unclassified. Code decides what is on; the
model only ever sees what is left.

Every path the brain serves is claimed too (PATHS, CORE_PATHS): a page or API whose module is
off answers 404, the same as one that was never there, and a test fails on an unclaimed route.
With the calendar off, phones get no calendar alerts; the MCP server lists only tools that are
on. A module's timers are whatever systemd units the box enables (a pilot enables none).
"""
from __future__ import annotations

import os

CORE = "core"

# name -> what it carries. `tools` are brain/tools names, `skills` are brain/skills pack names,
# `today` are /today section keys, `menu` are the app's data-module values (chat.html), `routers`
# are the API routers hestia.py mounts. A module's timers are systemd units, enabled per box.
MODULES: dict[str, dict] = {
    CORE: {"label": "The core: chat, Today, reminders, memory, weather, status",
           "tools": {"reminder", "memory", "weather", "status"},
           "skills": set(), "today": {"reminders"}, "routers": {"memory"}},
    "calendar": {"label": "The household calendar",
                 "tools": {"calendar"}, "skills": set(), "today": {"calendar"}, "routers": {"calendar"}},
    "home": {"label": "Home Assistant: lights and the shopping list",
             "tools": {"home", "shopping"}, "skills": {"home_control"}, "today": {"shopping"}, "routers": set()},
    "chores": {"label": "The chore and garden queue, and the e-ink board",
               "tools": set(), "skills": set(), "today": {"queue"}, "routers": set()},
    "garden": {"label": "Garden beds, the almanac, garden and pest watch",
               "tools": set(), "skills": {"garden_bed", "almanac"}, "today": set(), "routers": set()},
    "animals": {"label": "Litters: whelping, weights, puppy watch",
                "tools": set(), "skills": {"whelping"}, "today": set(), "routers": set()},
    "records": {"label": "House records: harvests, animals, maintenance, wildlife",
                "tools": {"records"}, "skills": {"wildlife"}, "today": {"maintenance"}, "routers": set()},
    "library": {"label": "The how-to library and house docs",
                "tools": {"library", "doc"}, "skills": set(), "today": set(), "routers": {"docs"}},
    "inventory": {"label": "What's on hand, and receipts",
                  "tools": {"inventory"}, "skills": set(), "today": set(), "routers": {"receipts"}},
    "recipes": {"label": "Recipes",
                "tools": {"recipe"}, "skills": {"recipe"}, "today": set(), "routers": {"recipes"}},
    "goals": {"label": "Household goals and their steps",
              "tools": {"goals"}, "skills": {"goals"}, "today": {"goals"}, "routers": {"goals"}},
    "media": {"label": "Movies, shows and music",
              "tools": {"media"}, "skills": {"media"}, "today": set(), "routers": set()},
    "search": {"label": "Web search",
               "tools": {"search"}, "skills": set(), "today": set(), "routers": set()},
    "identify": {"label": "Identify a plant from photos",
                 "tools": set(), "skills": set(), "today": set(), "routers": set()},
    "attention": {"label": "Place tags: the one open thing to do where you are",
                  "tools": set(), "skills": set(), "today": set(), "routers": set()},
}


# Every path the brain serves belongs to the core or to one module. PATHS maps a module's
# prefixes (its inline pages and its routers alike); the middleware in hestia.py answers 404 for
# one whose module is off. CORE_PATHS is what every box serves. A test walks the app's routes and
# fails on any path in neither, so a new page cannot ship ungated.
PATHS: dict[str, str] = {
    "/queue": "chores", "/board.png": "chores",
    "/whelp": "animals",
    "/nfc": "records", "/maintenance/due": "records", "/ingest/photo": "records",
    "/clips": "records", "/api/clips": "records",
    "/here": "attention",
    "/identify": "identify", "/v1/identify": "identify",
    "/v1/feed": "library", "/v1/phone/library": "library", "/api/docs": "library",
    "/v1/phone/receipts": "inventory", "/api/inventory": "inventory",
    "/calendar": "calendar", "/api/calendar": "calendar",
    "/api/goals": "goals",
    "/recipes": "recipes", "/api/recipes": "recipes",
}
CORE_PATHS = ("/", "/app", "/icon.png", "/icon-192.png", "/icon-512.png", "/manifest.json", "/sw.js",
              "/health", "/status", "/today", "/memory/inbox", "/api/memory", "/v1/chat/completions",
              "/v1/threads", "/v1/audio", "/v1/model", "/v1/operations", "/v1/phone/reminders",
              "/docs", "/redoc", "/openapi.json")


def enabled() -> set[str]:
    """The modules on for this box, always including the core. Read per call (an env lookup),
    so a test can set HESTIA_MODULES without reloading anything. Unknown names are ignored."""
    raw = os.environ.get("HESTIA_MODULES", "").strip().lower()
    if not raw or raw == "all":
        return set(MODULES)
    asked = {name.strip() for name in raw.replace(" ", ",").split(",") if name.strip()}
    return {CORE} | (asked & set(MODULES))


def _owner(kind: str, name: str) -> str | None:
    return next((m for m, spec in MODULES.items() if name in spec[kind]), None)


def _on(kind: str, name: str) -> bool:
    """Whether a tool, skill, Today section or router is on. Something no module claims is on,
    so this can never hide what it does not know about (the test catches the unclassified)."""
    owner = _owner(kind, name)
    return owner is None or owner in enabled()


def module_on(name: str) -> bool:
    return name in enabled()


def tool_on(name: str) -> bool:
    return _on("tools", name)


def skill_on(name: str) -> bool:
    return _on("skills", name)


def today_on(section: str) -> bool:
    return _on("today", section)


def router_on(name: str) -> bool:
    return _on("routers", name)


def off_tools() -> set[str]:
    on = enabled()
    return {t for m, spec in MODULES.items() if m not in on for t in spec["tools"]}


def under(path: str, prefix: str) -> bool:
    """"/queue.json" and "/queue/3/done" are under "/queue"; "/queues" is not. "/" is only itself."""
    if prefix == "/":
        return path == "/"
    return path == prefix or path.startswith(prefix + "/") or path.startswith(prefix + ".")


def path_on(path: str) -> bool:
    """Whether a request path is served on this box: off only under a PATHS prefix whose module
    is off."""
    owner = next((m for prefix, m in PATHS.items() if under(path, prefix)), None)
    return owner is None or owner in enabled()
