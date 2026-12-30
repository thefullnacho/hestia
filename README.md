# Hestia

A local-first, self-hosted assistant for your home. One stateful "brain" runs a local LLM on
hardware you own. Your phone, a terminal, the kitchen mic, and Home Assistant all talk to that
same brain. The brain and its data stay on your own machines by default. Tailscale is the network
authentication boundary. Approved features may make outbound connections, as documented in
[SECURITY.md](SECURITY.md).

## Principles

**Own your context.** Keep your household's records, plans and approved memories
on hardware you control. Changing agents should never mean teaching a new one
your household's history from scratch.

**Choose your intelligence.** Use the local brain by default, or connect an agent
that uses a local model, a cloud service or both. You choose what to share. A
cloud-connected agent can send the records it reads to its provider.

**Extend your system.** Connect Home Assistant, add a greenhouse sensor or build
a new interface for your workshop. You should be able to do that without waiting
for someone else to put it on a roadmap.

[How the household backend can serve different agents](BACKEND.md) covers what
works today and where the built-in agent still owns household rules.

## How Hestia works today

**The idea it's built on.** Most "AI for the home" points the model at the things it's *worst*
at: remembering a schedule, watching a threshold, firing a reminder at the right minute. Hestia
does the opposite. Anything deterministic — a chore is due, the soil is dry, the trash goes out
Tuesday — is handed to something dumb and reliable: a timer, a record, a row in a database. The
LLM is left to do the one thing it's genuinely good at, which is judgment and conversation. The
goal was never a smarter brain. It's a more reliable one. ([ARCHITECTURE.md](ARCHITECTURE.md) is
the long version; [MEMORY-DESIGN.md](MEMORY-DESIGN.md) covers the memory plan.)

**What it actually is.**

- **A brain** (`brain/`) — an OpenAI-compatible endpoint (`POST /v1/chat/completions`) wrapping a
  local LLM (Ollama, `gemma4:12b`) with an agent loop. Every client speaks one dialect.
- **Fifteen scoped tools** — `calendar` (the household calendar, Hestia's own store: people, repeats, one-off changes, undo),
  `doc` (human-approved house documents), `goals` (household goals: the model drafts a dated plan, a person approves it, code tracks it),
  `home` (control Home Assistant), `inventory` (house supplies), `library` (searchable house documents),
  `media` (Plex + *arr), `memory`, `records`, `recipe` (the household's recipe collection),
  `reminder`, `search`, `shopping` (the household shopping list, backed by HA's todo list),
  `status`, `weather`. There is deliberately **no shell tool**: the brain can act in your house
  but cannot run arbitrary commands.
- **Memory that grows** — markdown soft-facts plus a SQLite record of the things in your life
  (pets, garden, wildlife, chores), and a background note-taker that *proposes* durable facts for
  you to approve rather than writing them silently.
- **A media appliance** — Plex + the *arr stack + Bazarr subtitles + qBittorrent behind a
  fail-closed VPN kill-switch.
- **Voice** — a fully local pipeline: wake the kitchen satellite (HA Voice PE) or talk through
  Assist or the browser; Whisper does STT on the second GPU, Chatterbox-Turbo does TTS (Piper as
  CPU fallback), and the brain holds the conversation open when a follow-up is coming
  (`continue_conversation`), so a recipe walks step by step without re-waking.

**What it does day to day** (each of these is a timer or a tool, not a hope):

- 7:10 — the daily briefing lands on the phone and the kitchen speaker: weather, what's due,
  and anything the garden pest model flagged overnight (`brain/briefing.py`, `hestia-briefing.timer`;
  a timer fires it, the model only narrates — and there's a fallback if the model is down)
- "We're out of olive oil" by voice → the shopping list (HA `todo.shopping_list`), deduped
- "Put Matt's practice on the calendar every Tuesday at 3:30" → a repeating event for Matt in
  Hestia's own calendar; code resolves the date and the repeat and says back what it understood,
  the phones get alerts and a subscribable feed, and the daily briefing reads the day's events
  back. Trash day is a repeat rule, not a fact the model is asked to remember
- "Vaccinated the dogs today" / "got a new puppy, Biscuit, she's a corgi" → real entities and a
  dated event log in SQLite
- Growing-degree-day pest watch for the garden (`brain/pest_watch.py`, biofix observed in the field)
- A drain-the-rain-barrels nudge on the season's first forecast freeze (`brain/garden_watch.py`),
  said when it first appears and again the morning before, then silent for the winter
- Neonatal puppy watch for the kennel (`brain/puppy_watch.py`): pup weights are logged as
  grams, and a twice-daily timer does the arithmetic a person is not doing at 3am — lost
  weight, no gain for two days, still under birth weight, or off its own peak. The earliest
  sign of a fading pup is a number that stops going up, so a number nobody took is an alert
  of its own
- Whelping-box watch (`brain/box_watch.py`): a Heltec board by the box reads a Govee
  thermometer in it over Bluetooth (`deploy/esphome/`), and a two-minute timer compares the
  reading to the band for the litter's age in days, taken from its whelp date in records. Too
  hot, too cold, or no reading at all each push after a few minutes. Silent between litters
- A whelping board at `/whelp` (`brain/whelp_form.py`): the litter as a row of coloured
  collar buttons, a weight box on each, and a birth form. No model in the path, because at
  3am every name in the house is one the model has never heard, and that is exactly when it
  says "logged" over an empty table
- 23:15 — guesses agents saved during the day are triaged, without asking anyone: kept, dropped, or
  left labelled (`brain/inferred_review.py`; [how it works](BACKEND.md#inferred-writes))
- 23:45 — the nightly house journal writes itself from the day's records, and the household
  almanac page regenerates (`brain/journal.py`, `brain/almanac.py`); "how late was the last
  freeze this year?" is answerable by voice
- "Grab the new season of X" → the media stack does the rest

**What it isn't.** A cloud service, a wrapper around someone else's API, or anything you should put
on the public internet. It runs rootless on your own box, and the only traffic that ever leaves it
is the weather tool calling two keyless public forecast APIs (Open-Meteo and api.weather.gov), web
searches through your own SearXNG, and, if you set up the optional nightly feed, plain reads of
the public pages those searches turn up. No account, no key, no telemetry, and nothing about your
house goes with the request.

> ⚠️ **Read [SECURITY.md](SECURITY.md) before running it.** The brain has no built-in
> authentication and can control your devices, so it must stay on a private network (Tailscale or
> LAN). That's a deliberate trade-off, not an oversight — the doc explains the trust model.

Hestia is part of the **Forager / Homesteader Labs** constellation, alongside `forager_ml`,
`forager-field-station`, and the Homesteader Labs site.

## Status

- **Phase 0 — Reach + brain** ✅ — talk to your home model from your phone (details below).
- **Phase 1 — Media appliance** ✅ — Plex + qBittorrent + gluetun VPN kill-switch (verified) + the
  *arr automation layer (Prowlarr/Sonarr/Radarr + FlareSolverr + Bazarr subtitles). Full loop:
  search → download (via VPN) → hardlink → Plex.
- **Phase 2 — House (Home Assistant)** ✅ — HA running; lights and devices reachable via the `home` tool.
- **Phase 3 — Voice** ✅ — the kitchen HA Voice PE satellite + browser voice loop, through HA's
  Assist pipeline: Whisper STT (GPU) → brain → Chatterbox-Turbo TTS, Piper as CPU fallback. The
  agent sets `continue_conversation` when it expects a follow-up, so multi-step exchanges
  (recipes, especially) don't need re-waking.
- **Phase 4 — The seam (memory + tools)** ✅ *core in place, still growing* — the brain is a
  tool-calling agent with the twelve tools above plus deterministic skill injection, and **HA's
  conversation agent points at Hestia**, so Assist and voice route through the brain (which can
  control HA back). It also gets smarter over time via the note-taker (see *Memory & learning*).
  Next: vision (Eyes).
- **Daily rhythm** ✅ — timer-fired, model-narrated: daily briefing (7:10, phone + kitchen
  speaker), growing-degree-day pest watch, nightly house journal + almanac (23:45). True to the
  design: the schedule belongs to systemd, the model only gets the last word.
- **Ops** ✅ — nightly on-site snapshots + off-site restic pulls (3-2-1), an external watchdog
  probing `/health`, critical HA entity availability, and household DNS from off-site, a weekly
  drift check (unsubstituted placeholders, pinned addresses vs. reality), and failure alerts
  via ntfy. It's expected to keep working when nobody is looking at it.

---

## Phase 0 — Reach + brain

> *Win: talk to your home model from your phone.*

The brain (`brain/`) is a thin OpenAI-compatible proxy onto Ollama. Every client —
terminal, phone, kitchen mic — speaks one dialect (`POST /v1/chat/completions`).
In Phase 0 it forces the chosen model, injects Hestia's system prompt (persona +
the hardened safety rules from the benchmark A/B), and streams the reply back.
Memory and tools land in Phase 4 behind this same URL.

### What runs (GPU box)

| Service | What | Bind | GPU |
|---|---|---|---|
| `hestia-ollama` | Ollama inference engine | `127.0.0.1:11434` (localhost only) | RTX 5080 only |
| `hestia-brain`  | Hestia `/v1` proxy | `<tailnet-ip>:8730` (tailnet only, never `0.0.0.0`) | — |

Both are **user** systemd services (no root), defined in `deploy/systemd/` and
installed into `~/.config/systemd/user/`. Linger is enabled, so they survive
logout/reboot. Ollama is pinned to the 5080 (`CUDA_VISIBLE_DEVICES`), leaving the
4060 Ti free for the voice pipeline (Whisper STT + TTS) per the benchmark verdict.

Model: **`gemma4:12b`** (resident, thinking off), promoted from trial on 2026-10-20 after six
weeks live. `qwen3:14b` stays on disk as the fallback. See `MODEL_EVAL.md`.

### Operate

Day to day, use `deploy/hestiactl` (symlinked into `~/.local/bin`) — one command
for the whole estate, run from the GPU box:

```bash
hestiactl status              # brain health + local units + every container on hl-relay
hestiactl health              # raw /health JSON
hestiactl up|down|restart X   # X: brain ollama | arr services | plex qbit ha adguard ... | all
hestiactl logs X [-f]         # journalctl (local) or docker logs (remote)
hestiactl vpn                 # verify the qBittorrent kill-switch
```

`all` covers only the Hestia-managed pieces (local units + arr stack); core
containers (AdGuard = house DNS, gluetun, HA) are controlled one at a time and
ask for confirmation before stopping.

The underlying commands, for when you need them directly:

```bash
# status / logs
systemctl --user status hestia-ollama hestia-brain
journalctl --user -u hestia-brain -f

# restart after editing brain code or a service file
systemctl --user daemon-reload          # only if you edited a .service
systemctl --user restart hestia-brain

# health (Ollama up + model present?). The brain binds this box's tailnet IP, not
# localhost, so address it that way.
BRAIN=$(tailscale ip -4):8730
curl -s $BRAIN/health | jq

# talk to it
curl -s $BRAIN/v1/chat/completions -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hello Hestia"}]}' | jq -r .choices[0].message.content
```

If you edit a `deploy/systemd/*.service` file, re-copy it into
`~/.config/systemd/user/` before `daemon-reload`. `hestia-brain.service` ships with
`TAILSCALE_IP` in place of a real bind address: substitute this box's tailnet IP when you
install it. The unit fails to start until you do, which is deliberate, since a loopback
default would start cleanly and silently cut off the phone, HA and the Voice PE.

### Reach it from the phone (Tailscale)

Tailscale is the one piece that needs root, so it isn't auto-installed. On the GPU
box:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Then on the phone: install the Tailscale app, sign in to the same tailnet. The
brain is then reachable at `http://<gpu-box-tailscale-name>:8730/v1` from any app
that speaks OpenAI (set that as the base URL; any API key string works, and Ollama
ignores it). Tailscale provides the network authentication boundary; the brain is
not publicly exposed.

### Brain layout

```
brain/
  hestia.py       # the agent loop: /v1/chat/completions + /health, tools, memory, note-taker hook
  backend.py      # the model calls: Ollama native or OpenAI-compatible, one contract
  guards.py       # code's checks on the model's words: claim guard, safety referrals
  routing.py      # which tools and context a turn gets, from the words and local data
  config.py       # single source of paths + secret loading; makes the brain relocatable
  prompt.py       # SYSTEM_PROMPT — persona + hardened safety rules
  records_store.py / memory_store.py   # SQLite entities+events / markdown soft facts
  note_taker.py   # background "gets smarter over time" extractor
  review_notes.py # CLI to review + promote the note-taker's proposals
  tools/          # 15 scoped tools: calendar, doc, goals, home, inventory, library, media, memory,
                  # records, recipe, reminder, search, shopping, status, weather (+ skill router)
  tests/          # pytest: stores, dispatch, note-taker (run: uv run --project brain pytest)
  pyproject.toml  # deps + dev (pytest) + pytest config (uv-managed, isolated venv)
```

**Relocatable.** Every path derives from `config.py`'s own location, so moving or
restoring the repo to a new path needs no edits; `HESTIA_ROOT` overrides if needed. All
service URLs, tokens, and thresholds stay env-overridable next to the tools that use them.

---

## Phase 1 — Media appliance (Dell Micro = `hl-relay`)

> *Win: the media stack runs, independent of the brain.*

Most of this already existed on the Micro before Hestia: **Plex** (`hl-plex`),
**qBittorrent** behind **gluetun** (Surfshark, OpenVPN, NL) with a **fail-closed VPN
kill-switch**, plus AdGuard, MQTT, and Home Assistant. The kill-switch is verified:
qBittorrent's traffic egresses via the VPN datacenter IP, not the host's. Don't
`docker compose up` the existing `/opt/home/compose.yml` blindly — its volume paths
are literal `/path/to/...` host dirs that the running containers depend on.

Hestia added the missing **automation layer** as a separate, isolated stack
(`deploy/media/compose.yml`, deployed to `/opt/home/arr/`): **Prowlarr** (:9696,
indexer manager), **Sonarr** (:8989, TV), **Radarr** (:7878, movies). All reachable
over Tailscale.

Also added **FlareSolverr** (:8191) so Prowlarr can reach Cloudflare-protected
indexers, wired as a Prowlarr indexer-proxy (tag `flaresolverr`).

Wired via API: root folders point at the existing Plex library
(`/data/TV Shows`, `/data/Movies`); a remote-path mapping (`/downloads` →
`/data/downloads`) lets Sonarr/Radarr **hardlink** from qBittorrent's downloads into
the library (instant, no copy — both are one filesystem under `/mnt/media`); Prowlarr
is connected to Sonarr + Radarr (`fullSync`). Five reputable **public indexers** added
(The Pirate Bay, Knaben, LimeTorrents, plus 1337x + EZTV via FlareSolverr) and synced
down to the apps. YTS deliberately excluded (history of feeding user data to copyright trolls).

**qBittorrent** is wired as the download client in both Sonarr (category `tv-sonarr`)
and Radarr (`radarr`), tested OK. The full loop works: search → download through the
VPN → hardlink into the Plex library. Both apps report no health warnings.

⚠️ Media currently lives on the Micro's 98 GB root disk (~66 GB free). Fine to start;
plan a dedicated disk or NAS before the library grows.

### Operate (on `hl-relay`)

```bash
cd /opt/home/arr
docker compose ps
docker compose pull && docker compose up -d   # update *arr
```

---

## Phase 4 — the seam: HA conversation agent → Hestia

`deploy/ha/custom_components/hestia/` is a thin custom HA integration: it registers a
conversation agent (`conversation.hestia`) that forwards each utterance to Hestia's
`/v1` and speaks the reply. Hestia owns the loop (memory + tools, incl. controlling
HA back); HA is just input + a tool. This is the architecture's keystone made real.

Wiring on `hl-relay` (not in this repo — lives in HA's config):
- Integration files installed to `/opt/home/ha_config/custom_components/hestia/`.
- A config entry points it at `http://127.0.0.1:8730/v1/chat/completions` (Hestia
  over Tailscale; the HA container can reach it).
- The preferred Assist pipeline's `conversation_engine` is set to `conversation.hestia`,
  so the Assist chat and voice satellites route through the brain.

Verified: via HA's conversation API, "turn on the TV light" drove the real light and
"what coffee should I buy?" recalled a memory — HA → Hestia → HA round trip.

## Memory & learning — it gets smarter over time

Two stores back the brain: `memory_store` (markdown soft facts/preferences, git-auditable)
and `records_store` (SQLite entities + a uniform event log: pets/lineage, wildlife, chores,
service reminders, the garden). Both are injected into the system prompt per request, scoped
to what the request implies.

The brain also learns passively. After each exchange — once the answer is already on the
wire — a background **note-taker** (`note_taker.py`) reads the turn and proposes durable
facts it heard ("trash pickup is Tuesday mornings"). True to *propose, don't dispose*, those
land in a review inbox (`memory/inbox/`), **not** straight into live memory. Keep or drop each
one on the app's Today page (Keep, Edit, Not this), or at the terminal:

```bash
uv run --project brain python brain/review_notes.py list
uv run --project brain python brain/review_notes.py promote <id> | --all
uv run --project brain python brain/review_notes.py discard <id> | --all
```

It reuses the resident model by default and never blocks or breaks a request. Tuning knobs:
`HESTIA_NOTETAKER=0` disables it. Background proposals always require inbox review; the old
`HESTIA_NOTETAKER_AUTOWRITE` flag no longer bypasses approval. `HESTIA_NOTETAKER_MODEL` and
`HESTIA_NOTETAKER_OLLAMA` select a separate local model/server to keep extraction off the
foreground inference device. Extraction is best-effort and skipped while its worker is busy.
See [HARNESS.md](HARNESS.md) for request budgets, retry receipts and isolated evaluations.

## License & security

Hestia is licensed under the **GNU Affero General Public License v3.0** — see [LICENSE](LICENSE).
The AGPL is deliberate: Hestia is built to be self-hosted, so the copyleft keeps it open even for
anyone who runs a modified version as a network service, while imposing nothing on you for running
it at home.

Before running it, read **[SECURITY.md](SECURITY.md)**: the brain has no built-in authentication
and can control your Home Assistant devices, so it must stay on a private network (Tailscale/LAN)
and must never be exposed to the public internet. It deliberately has no shell tool.

The printable models in [hardware/](hardware/), the `.scad` files and the STLs made from them,
are CC BY 4.0 instead, so they can be printed, remixed and sold with credit. See
[hardware/LICENSE.md](hardware/LICENSE.md).

© 2026 TheFullNacho and contributors.

### Seasonal maintenance

Asset `interval_days` tracks elapsed days since service. For a fixed yearly check,
set `annual_service_date` to `MM-DD` and `annual_service_start_year` to its first year.
The check becomes due on that date and remains overdue across New Year until serviced.
A service logged in the due year (including an early check) satisfies that year's check;
the next annual date does not move. Usage and photo logs never count as maintenance.
The briefing, records tool, and maintenance dashboard share this calculation.

Pause the reminders of anything on a schedule by saying so: "I pulled the ACs out, pause their
maintenance", "pause the furnace maintenance until May", and later "the ACs are back in". Code
matches the name to the assets (a plural means all of them, "the AC" with three of them gets a
question) and reads the date. A paused asset leaves the briefing, the board, Today and "what's
due", and is listed as paused on Today and Status and in "what's due" so it is not forgotten.
A pause is not a service: when it ends, whatever came due meanwhile is due.

For multiple fixed dates per year, use `service_dates: ["01-04", "06-01"]` and
`service_schedule_start: "YYYY-MM-DD"`. Each occurrence requires service on or after
its due date; completing one does not clear the next. The start date avoids
creating retroactive obligations when a schedule is first configured.
