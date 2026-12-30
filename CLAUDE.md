# CLAUDE.md

Guidance for Claude Code working in this repository.

## What this is

Hestia is a local-first home assistant: **one stateful brain, many thin windows.** A local LLM
(Ollama, `gemma4:12b`) sits behind an OpenAI-compatible endpoint; the phone, the terminal, the
kitchen mic, and Home Assistant are all clients of that same brain, sharing one memory and one
tool set. The brain and its state run on your own machines. Tailscale is the network
authentication boundary, and the brain is not publicly exposed. Features that need outbound
connections are explicit operator decisions, documented in `SECURITY.md`.

`ARCHITECTURE.md` is the long version. `MEMORY-DESIGN.md` covers the memory plan. `CALENDAR-DESIGN.md` is the calendar of Hestia's own (`calendar_store.py`). `SECURITY.md`
and `AUDIT.md` hold the security posture. `PHONE-APP.md` is the draft spec for the iPhone app. Read those before proposing structural changes.

## Commands

```bash
uv sync --project brain            # install deps (uv, not pip; uv.lock is committed)
cd brain && uv run pytest          # test suite (pythonpath="." is set in pyproject)
cd brain && uv run pytest tests/test_pest_watch.py   # single file

deploy/hestiactl status            # whole estate, one screen
deploy/hestiactl health            # raw brain /health JSON
deploy/hestiactl logs brain -f     # journalctl or docker logs, by name
deploy/hestiactl vpn               # verify the qBittorrent kill-switch
deploy/hestiactl gpu ti|5080|where # move Ollama between cards (renders take the 5080)
```

Local services are `systemd --user` units (`deploy/systemd/`). Everything else is docker on
`hl-relay` over Tailscale SSH. `hestiactl up|down|restart all` touches only the Hestia-managed
pieces — the core stack (Plex, qbit/gluetun, HA, AdGuard, MQTT) predates Hestia and is never
bulk-touched. Control those one at a time, by name.

## Layout

| Path | What |
|---|---|
| `brain/hestia.py` | FastAPI app, `POST /v1/chat/completions`, the agent loop, `/v1/threads`, the model-free `/today` |
| `brain/backend.py` | The only door to a model server: `chat()` for turns with tools, `complete()`/`acomplete()` for text without (the timed jobs, note-taker, recipe organizer). Ollama's native API or any OpenAI-compatible server (`HESTIA_BACKEND`). A new place to run the model is a new backend here; a test fails if another module posts to a model server |
| `brain/phone.py` | The box's end of the phone: the `/v1/model/socket` WebSocket the app dials. The phone connection is a superuser path behind Tailscale's network authentication boundary; a device token is an additional socket control. It downloads the model file and drains queued model work when a phone connects. `HESTIA_BACKEND=phone`. Wire format in `PHONE-APP.md` |
| `brain/chat_format.py` | For a model run as plain text completion (the phone): renders the prompt with the model's own chat template and reads its tool calls back out. Matches llama-server byte for byte (`benchmarks/phone-render/`) |
| `brain/model_jobs.py` | Model work that waits for a phone: with `HESTIA_BACKEND=phone` the timed jobs and note-taker queue their model step here, and a registered finisher completes the job when the answer comes. Facts, reminders and thresholds never wait |
| `brain/push.py` | The content-free APNs ping that wakes the app: fixed words only, sent when model work queues or a reminder is made elsewhere with the app closed, debounced per device. Device token arrives in the socket hello. Dry run without a key (`secrets/push.env`) |
| `brain/guards.py` | Code's checks on the model's words: the claim guard ("done" with no tool run) and the medication and wild-food referrals. These stay code; never hand them to a model |
| `brain/capabilities.py` | "What can you do?" answered by code from what this box has configured (Home Assistant, media, search, a location), never the model; a pilot box never offers lights it cannot reach. `unavailable_tools()` applies the same checks to the model: a tool the box can't serve is never offered |
| `brain/modules.py` | Which features this box has on: the core every box runs plus opt-in modules (calendar, chores, garden, animals, records, recipes, ...), from `HESTIA_MODULES` (unset or `all`: everything). The one table the offered tools, skill packs, Today sections, menu, routers and "what can you do?" read. A new tool, skill pack or route must be claimed (a route by `PATHS` or `CORE_PATHS`), or a test fails |
| `brain/routing.py` | Which tools and context a turn gets: skills, garden focus, intent words, explicit commands. English keywords, no model, no network. A learned router would replace this module |
| `brain/tools/` | One module per scoped tool: calendar, doc, goals, home, inventory, library, media, memory, records, recipe, reminder, search, shopping, status, weather. `skill.py` dispatches skill packs |
| `brain/skills/` | The brain's own skill packs (almanac, garden_bed, home_control, media, recipe, whelping, wildlife). **Not** Claude Code skills |
| `clients/` | The app at `/app`: `chat.html` shell, `theme.css` shared with `/recipes`, one script per view (chat, today, status, library, plus feed.js for Library's picks and bridge.js for the iPhone app's native bridge). Plain files, no build step. See `HARNESS.md`, "The app" |
| `phone/` | The iPhone app (Swift, Xcode project): runs the model with llama.cpp and answers the box's `/v1/model/socket`. The llama.cpp framework is fetched, not committed. See `phone/README.md` |
| `brain/inventory_store.py` | The house's supplies over the records tables: amounts read by code (fuzzy counts kept approximate, vague ones never numbered), counts replayed from events, age from a table, location only "last noted". See `INVENTORY.md` |
| `brain/calendar_store.py`, `brain/calendar_text.py` | The household calendar: local wall time plus a zone, repeats as rules expanded on read, cancel and move as exception rows, every change in `cal_history` with who and undo; a roster with aliases that asks which Matt. `calendar_text` turns repeat phrases into rules and back. See `CALENDAR-DESIGN.md` |
| `brain/receipts.py`, `brain/receipts_api.py` | A receipt the phone read becomes proposed inventory items: lines read by code, no model; each waits on Today for Keep, Edit or Not this |
| `brain/docs_store.py`, `brain/docs_api.py` | House docs: the `doc` tool proposes a guide, an account or a note on something owned; code checks the kind, the records entity and that every source is a passage the library returned that turn; a person keeps it on Today and it is filed into the library as `house:<id>` with a one-way `.md` copy in `data/house-docs/`. See LIBRARY-DESIGN.md |
| `brain/memory_api.py` | Keep or drop the note-taker's proposals from the app's Today page; the same `review_notes.promote()`/`discard()` as the terminal, behind a header, same-origin and JSON guard. No model |
| `brain/nfc.py`, `brain/whelp_form.py` | No-LLM capture surfaces: plain forms that POST straight to the stores. **Never** route these through the model |
| `brain/here.py` | Place tags at `/here`: a tap shows the oldest open item labelled `@<place>`, or maintenance due there, and logs useful, not now or wrong. No model, sends nothing. The test of whether Hestia picks well before it may interrupt |
| `brain/identify.py` | Species ID at `/identify`: the forager_ml router and experts on CPU, loaded from the field station checkout with its two-photo rule. No model. Keeps each sighting for a person to label (`sightings_store.py`, `/identify/review`): the local in-field dataset |
| `brain/inferred.py`, `brain/inferred_review.py` | Guesses about the house's things: saved over MCP without asking, shown as inferred, triaged nightly by code then the model, undone by number. A held follow-up question is offered at most once a day. Every `upsert_entity` change is in `entity_history`. See BACKEND.md, "Inferred writes" |
| `brain/household.py`, `brain/household_mcp.py` | The shared handoff between agents (`HESTIA_MCP_HANDOFF=read`, `propose` or `save`): names, links and facts wait for a person in `review_household.py`; in `save` mode tasks and counts apply at once, with undo. See HANDOFF.md |
| `brain/screen.py`, `deploy/agent-guard/` | What keeps a web page an outside agent read from causing a save: a content check on everything saved without review, and a hook for the agent's own app that holds saves to the person's words. See SECURITY.md, "Shared household trial" |
| `brain/mcp_server.py` | Stdio MCP server offering the same tool registry to the operator's Claude Code, or a household member's Claude Desktop (`HESTIA_PERSON` names them). Read-only unless `HESTIA_MCP_WRITES=1`; writes are audited with who. A tool added to `brain/tools/` must be classified in its `READ_ONLY` or `EXCLUDED`. `recipe_review` (chat approval of recipe drafts) lives only here, never in the brain |
| `brain/*_store.py` | SQLite stores: records, memory, reminders, threads (chat history), feed (picks and reactions), goals (plans and steps), library (extension passages and their vectors), sightings (identified photos and their labels), all in `hestia.db` |
| `brain/voice/` | Whisper STT, Chatterbox-Turbo TTS, Piper CPU fallback. Separate venv and pyproject |
| `deploy/firewall/` | The network guard: the tailnet address answers only through Tailscale (an nftables table of its own) |
| `deploy/pilot/` | A pilot household's Pi 5: `setup.sh` (phone mode, EmbeddingGemma on CPU, their own tailnet), the nightly USB backup, the runbook; `PROXMOX.md` for the same in a container on a household's own server |
| `deploy/systemd/` | Units and timers: brain, ollama, briefing, journal, inferred-review, feed, reminders, garden-watch, puppy-watch, box-watch, backup, whisper, chatterbox, piper |
| `benchmarks/`, `brain/eval_*.py` | Model evaluation. `MODEL_EVAL.md` records results |

Modules in `brain/` are flat and import each other flatly (`import config`, `import records_store`)
because the service runs with `WorkingDirectory=brain`. Keep it that way.

## Design invariants: crossing one requires a human operator decision

1. **Deterministic work does not go to the model.** A chore being due, a threshold being crossed,
   the trash going out Tuesday: those are timers, rows, and records. The LLM is for judgment and
   conversation only. If a change would hand scheduling, counting, or thresholding to the model,
   stop and request a human operator decision. This is the thesis of the project, not a preference.
2. **There is no shell tool, deliberately.** The brain can act in the house but cannot run
   arbitrary commands. Do not add one without a human operator decision.
3. **The brain has no application authentication of its own; Tailscale is the network
   authentication boundary.** It binds to a private address and is never exposed publicly. The
   phone connection is a superuser path and must remain behind that boundary.
4. **A guess is never stored as a fact without a label and an undo.** Agents may save what they
   infer about the house's things without asking (`brain/inferred.py`, operator decision
   2026-12-30): labelled, never acted on by code, triaged nightly, undoable by number. In the
   handoff profile's `save` mode they may also save open tasks, finished tasks and counts
   directly (`brain/household.py`), marked unreviewed and undoable. Facts about people,
   animals, health and anything that sends a message or controls a device are outside that. The
   built-in note-taker still only proposes to its inbox. Widening either requires a human
   operator decision.
5. **Outbound network calls are feature-specific operator decisions.** The model cannot add a new
   external destination on its own. `SECURITY.md` is the detailed reference for approved
   connections and their constraints. Crossing this policy requires a human operator decision.

## This repo is public

`github.com/thefullnacho/hestia`. Several paths are gitignored **on purpose**, and their content
must never be moved, quoted, or summarized into a tracked file: `secrets/`, `.env`, `memory/*`,
`data/`, `deploy/media/slskd.env`, `deploy/glance/glance.env`, and the operator's personal
working documents. The ignore rules are the authority, not this list. Treat ignored or sensitive
untracked paths as private by default: do not copy their contents into tracked files or name them
in tracked documentation without a human operator decision. Ordinary untracked source files are
not covered by this rule.

The matching `*.example` templates **are** tracked deliberately. When adding config, add the real
file to `.gitignore` and commit an example alongside it.

Never read, print, or echo anything under `secrets/` — it holds live HA tokens, *arr API keys,
WireGuard config, and the restic passphrase.

## Conventions

- **Commits**: conventional prefix and scope, lowercase, imperative, and where it helps, a clause
  saying why. Matching the existing log:
  `perf(almanac): fold the wildlife section into one line, so it stops growing per species`
  `feat(garden): harvest logging, so the beds get a yield track record`
  `fix(pest-watch): never open a window for pests with no emergence event`
- **Docs are part of the change.** A behavioral change updates the relevant `.md` in the same
  commit. `docs(...)` commits are first-class here.
- **Tests**: pytest under `brain/tests/`, one file per tool or subsystem. New tool, new test file.
- **Style**: no em dashes in prose written for this repo.
