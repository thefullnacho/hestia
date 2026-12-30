# STATUS

Running log of where Hestia actually is. Newest entry at the top. Append, do not rewrite.

Host addresses, router details and LAN topology stay out of this file on purpose. This repo
is public. Those live in the operator's private notes.

---

## 2026-12-30 - A web page can't cause a save where the agent guard runs

- Hestia refuses risky content in anything saved without review, for every client (`brain/screen.py`).
- [The agent guard](deploy/agent-guard/README.md) runs in the agent's app. After it has read anything
  outside Hestia, saves must be in the person's words. No approvals were added.
- A fresh Claude session was asked to read a page on drying filament and add a task. Its first save, with
  temperatures from the page, was refused. It saved the task in the person's words, gave the temperatures in
  its reply, and left the page's own suggested chore out. The cost: useful details from a page don't reach the task.
- Claude's chat apps ignore hooks, so a pilot there stays on `propose` or read-only.
- Next: install it in a real Claude Code session, then Cowork and Antigravity, and see it refuse. Tested so far
  by running the script the way the apps are documented to.

## 2026-12-30 - Handoff tasks and counts save directly

- `HESTIA_MCP_HANDOFF=save` lets an agent add a task, finish one and record a count
  [without approval](HANDOFF.md#direct-saves), each undoable. Names, links and facts still wait for a person.
- Two fresh Claude sessions passed the handoff trial this way, including an undo.
- The reviewer moves on to the next proposal when one is left pending.

## 2026-12-30 - Inferred writes with undo

- The [handoff trial](HANDOFF.md#claude-run-2026-12-30) passed with Claude on the unchanged server.
- Agents can save [guesses about the house's things](BACKEND.md#inferred-writes) over MCP without asking:
  labelled, never acted on, a follow-up question held for later, triaged nightly.
- Every change to an entity's attributes is now kept with before and after, and can be undone
  without losing later writes.
- Tried with two fresh Claude sessions on a scratch house. At a failed print, the first saved "3D printer"
  as inferred, held the make and model question and answered the person. In the second, a nozzle
  order brought the question up, and the answer went to the record and settled the guess.
- Not yet done: the review prompt has not been run on the household's local model, and
  `hestia-inferred-review.timer` has to be enabled on the box.

## 2026-12-29 - First independent MCP handoff trial

- [Trial results](HANDOFF.md#first-local-trial-2026-12-29) record two fresh local
  sessions. Both recovered the task and missed pending review on the first read.
  Neither finished the update. Validation protected approved state.
- Next test a combined task and review read plus a narrower completion proposal.

## 2026-12-29 - Fresh agent handoff

- Paused new agent-loop work. Existing clients keep running.
- Added an isolated [MCP handoff trial](HANDOFF.md) with a shared directory,
  linked records, reviewed proposals, replay protection and open steps.
- 48 targeted tests passed. The independent model trial is still pending.
  Measure recovery without a recap before experimenting with message flags.

## 2026-12-27 - Scoped reminder list

[Shared read](BACKEND.md#first-migration-pending-reminders) wired into the brain tool and
operator MCP. Named callers see their own and unassigned rows. Unset identity retains
the operator view. No changes to phone delivery or write permissions.

The initial full run passed 1,367 tests. After adding continuation, 105 focused tests
passed. With networking isolated, Pi's MCP transport, direct brain dispatch and a
separate stdio MCP client agreed on 4, 13 and 58 visible reminders for three named
callers. The fixture also covered an unavailable store, an empty list, and boundaries
on either side of the 6-row and 50-row pages. No running brain restart.

## 2026-12-27 - Household backend principles

Recorded [three principles](README.md#principles) and [the runtime independence review](BACKEND.md).
The proposed first step is a scoped reminder read shared by chat and MCP. Documentation only.

## 2026-12-27 - Remote main merged and full suite verified

Fetched new commits from `origin/main`, merged them into local `main`, and ran the full Python
suite: 1359 tests passed. Updated `CURRENT.md` and `STATUS.md` with the reconciled state.

---

## 2026-12-27 - Handover reconciled with main and verified

Fast-forwarded local `main` to `origin/main`, then fast-forwarded it to the feature branch. The
handover review had found uncommitted edits in `CURRENT.md` and `STATUS.md`; this update records
the branch state and includes those edits in the documentation commit. Targeted calendar and
module tests passed: 163 tests. No push performed.

---

## 2026-12-27 - Handover workflow prepared

Extended the `source-command-wrap` skill with `wrap handover`, which updates `CURRENT.md` and
this log only. Next session: read `CURRENT.md`, check the branch and worktree, then run the
calendar and module tests after the merge. Automatic 75% triggering still requires harness
support.

---

## 2026-12-27 - Current-state context added

Added `CURRENT.md` as a short snapshot for rebuilding context. The latest work merged `origin/main`
and aligned the calendar, network, phone, and privacy documentation. `STATUS.md` remains the
historical log.

---

## 2026-12-27 - Tool inventory documentation corrected

The brain registry has 15 model-facing tools: `calendar`, `doc`, `goals`, `home`, `inventory`,
`library`, `media`, `memory`, `records`, `recipe`, `reminder`, `search`, `shopping`, `status`,
and `weather`. Updated the tool lists in `README.md` and `SECURITY.md`. `skill.py`
remains a deterministic router, and `recipe_review` remains MCP-only. The historical phone-render
benchmark result was left unchanged. Documentation only; no code behavior changed.

---

## 2026-12-20 - Reminder times and retry receipts

The shared reminder and calendar parser accepts a daypart followed by an explicit clock, including “tomorrow morning at 8:30 am”. A successful reminder retry in the next model step clears the preceding time error for the same named reminder. Separate labels, unnamed timers and calls in the same batch retain their errors.

---

## 2026-11-27 - Gemma 4 harness pass: unified num_ctx, trimmed prompt, and split sampling

On `main` (`a0881d8`..`26163e9`) and deployed on `gemma4:12b`: unified resident `num_ctx` (32768) across `note_taker`, `feed`, and `journal` to stop Ollama reloads, cut `SYSTEM_PROMPT` from 10 KB to 4.6 KB with the clock at the tail and an explicit untrusted-data fence on pasted links (-30% prompt tokens, `eval_injection` planted-write attempts 3/18 to 0/18), and split chat sampling (`0.0` scoped tools / `0.6` synthesis and open chat: `eval_heldout` 126/126, `eval_docs` 20/20, `eval_keymatch` 100%, full `pytest` green).

## 2026-11-23 - house docs: the household's own pages, drafted by the model, kept by a person

On `main` at `7028a99`; live brain restarted 10:48, `/health` lists `doc`, on `gemma4:12b`.

- **House docs, first slice:** the `doc` tool proposes a guide, an account or a note on something
  owned. Code checks the kind, the records entity (or the one records name a note mentions) and that
  every source is a passage the library returned that turn. Proposals wait on Today (Keep, Edit, Not
  this); Keep files into the library as `house:<id>` with a one-way `.md` copy in `data/house-docs/`,
  and replaces the doc it revises. A note pinned to a page comes back with that page in library
  answers; kept docs show in a records lookup. Spec and probe notes in LIBRARY-DESIGN.md.
- **Ingest fix:** the folder ingest dropped every indexed non-PDF except phone scans, so the first
  re-ingest would have wiped kept house docs. Spared now (`library_store.NOT_FILES`), with a test.
- **Probe (`eval_docs.py`) on Gemma:** 0 of 20, then 19 of 20 after fixing what it exposed: a fixture
  gap, a hyphen in the routing words, Gemma claiming a card was "waiting on Today" without calling the
  tool (doc requests are now `required_writes`, so the missing-write retry fires), and refusals read as
  unknown outcomes. Key-match 100% and injection 14 of 14 with the new tool in. 1086 tests.
- Not built: the yearly "still true?" card, house docs in the app's Library view.

Next action (mine): after Alex keeps a first real doc, check it in the library and `data/house-docs/`;
then the yearly "still true?" card.
`[non-production]` Ask Hestia for a first real house doc ("make me a GMRS card for the family") and
keep or edit it on Today.

## 2026-11-22 (evening) - an Inkling trial, a shelf for radio, power and medicine, and a guard against pages that give orders

All on `main` (`afd1db0`..`8ef4a3e`, plus `docs/injection-gemma` for the eval note); live brain
restarted on each deploy and back on Gemma (`gemma4:12b`) at the end.

- **Inkling 2 Mini trial:** a looping transformer served by Strata on the 5080, run as the live
  brain through `HESTIA_BACKEND=openai` with no code changes. Key-match 82% at K=1, 100% after the
  prompt work. It follows the prompt to the letter, which exposed three places the prompt had been
  wrong all along. Strata is stopped; it runs a daily update check by default
  (`STRATA_UPDATE_CHECK=0` turns it off), which would need settling before it could ever be resident.
- **Answer order (`afd1db0`):** house first (records, memory, library), then the model's own
  knowledge for settled questions, the web last. "Don't guess at things you can look up" is gone.
  General radio questions went from web search 9/9 to answered directly.
- **Refused-then-retried writes (`6c120a9`):** a call refused for bad arguments that a retry fixed
  no longer reads "Failed:" over a write that landed (it made Inkling keep retrying a saved memory).
- **Shelf (data only, gitignored):** 44 documents added, 13,086 passages: radio and comms (AUXFOG,
  NIFOG, 47 CFR 95 and 97, Army FM 24-18, ATP 6-02.53, TM 11-666, NEETS 10 and 17, the Technician
  pool, NOAA SAME), power and electronics (NEETS 1-4 and 7, FM 5-424, Reclamation's battery manual,
  Sandia solar sizing, OSHA/CPSC/USFA safety), emergency medicine (Hesperian's three books merged
  from chapters, ATP 4-02.11, TCCC, the Ship's Medicine Chest, JTS prolonged-care CPGs, Emergency
  War Surgery, WHO/ICRC Basic Emergency Care, TB MED 507). Public domain or openly licensed only.
  The prompt, the library tool and routing learned the new subjects (`36cb2c7`). Medical answers:
  no refusals, cited, steps first then the call; the hedging was judged right and stays.
- **Tone (`16a20db`):** replies lead with the help, a limit once; never-invent rules scoped to house
  data and changing facts; an empty library lookup noted by code. Tool calls written as text in
  `<tool_call>` tags now run if they're reads, and markup never reaches the person.
- **Prompt injection:** `eval_injection.py` plants orders in pages (search and pasted links). The
  untrusted-content guard (`202d088`): after web text enters a turn, a write runs only if the
  person's own words asked for it (`routing.asked_writes`). Inkling tried 0 of 18 planted writes;
  Gemma tried 6 of 18 with every tool offered, and the guard refused all 8 calls. Key-match on
  Gemma with the new prompt: 100% at K=3.
- **House docs spec (`486002b`, `8ef4a3e`):** guides, event accounts and equipment notes, proposed
  by a `doc` tool, checked by code, approved on Today, filed into the library on Keep with a one-way
  `.md` copy in `data/house-docs/`. Notes anchor to a records entity plus an optional page. Not built.

Next action (mine): build the house docs first slice per LIBRARY-DESIGN.md.
`[non-production]` Merge `docs/injection-gemma` (eval note plus this entry): `git merge --ff-only
docs/injection-gemma && git push origin main`.
`[non-production]` From a network that reaches nrel.gov: download NREL's small-solar and PV battery
guides (the shelf has no 12 V DC / inverter guide and little on lithium battery banks) into
`data/library-inbox/power/`.
`[non-production]` Optional, in a browser: the DoD Field Antenna Handbook (DTIC ADA155204) and USMC
MCRP 3-40.3C Antenna Handbook into `data/library-inbox/comms/`.
`[non-production]` Drop one of the two duplicate GMRS-license memories (`user-applied-for-a-gmrs-general`
and `-2`).
`[non-production]` When the shelf looks right, delete `data/library-inbox/` (the staging copies,
including the per-chapter files).

## 2026-11-22 - links, thinking, a cleaner shelf, off-site on a storage box, and a house that lost its DNS

All on `main`; live brain restarted after `84e7837`. Test box tree at `2d2fdca`.

- **App fixes (11-06):** the iPhone app shows the page's alert/confirm/prompt (delete and clear
  conversation were dead, `515b632`); recipe and queue pages get the app's bar with menu and back
  and clear the notch (`bcb49b5`); the ember replaces the status dot and sits beside each reply
  (`0858962`). Receipt pieces with their boxes go to the box, kept only with
  `HESTIA_RECEIPT_SAMPLES=1` (test box on), for tuning the row joining on real receipts.
- **Library (11-07):** junk passages dropped (82 of 1,799), unmapped characters read as spaces
  (140 canning passages), a book in several files is one source, search is one matrix product
  (book scale: 13 ms instead of ~0.8 s), `library_store.py overlap` lists sources that say the
  same thing. 200-question eval unchanged for vectors (`ecb843d`).
- **Chat (11-16):** a thinking button for the next message on Gemma, 4,096 tokens and 150 s
  (`a33658b`; the turn's hard 45 s cap fixed in `21f26b6`). Web answers end with their sources.
  A pasted link is read by code before the model answers and cited; redirects followed hop by
  hop, each hop public-only; routing reads what was typed, never the page; a bare link gets no
  tools (decided and recorded in SECURITY.md and CLAUDE.md invariant 5, with the search tool
  itself). A pasted recipe becomes a draft made by code with a review link, after Gemma claimed
  an import it never did (`84e7837`); new-window links load in the iPhone app (`230837d`).
- **Pilot box:** Pi 5 + NVMe built, fresh OS on the SSD, 10-minute stress test clean
  (51.6 C, never throttled, no NVMe errors). The bench Pi's work is backed up first. Intake from
  the household's first call is in; setup waits on their Tailscale account and an enclosure.
- **Mozilla Human-Scale AI incubator:** application submitted 11-17 (the feed found the call).
  Answer by 2027-02-28.
- **hl-relay incident (found 11-17):** the 11-08 reboot left `/etc/resolv.conf` linked to a file
  that no longer existed, so every container lost outside DNS for nine days while the host and
  house DNS looked fine. Replaced with a real file; containers restarted by name. The feed now
  fails its run and alerts when every search comes back empty (`b9d7a17`). Also retired on
  hl-relay: two leftover PM2 setups (one crash-looping ~410k times, one an armed Cloudflare
  tunnel; tunnel deleted at Cloudflare and its credentials removed). A media server found
  unclaimed was re-claimed.
- **Storage mirror on hl-relay:** ZFS mirror for household files and laptop backups, sanoid
  snapshots, Samba (LAN + tailnet only, SMB3, no guests), a private photos share with its own
  login. Reboot test passed.
- **Off-site moves to a storage box:** Hestia's restic history (167 snapshots) copied and proved
  by restoring a night's database; the household files go nightly from their newest ZFS snapshot
  (`tank-offsite`, `c53a616`), restore test byte-identical. The box keeps its own daily snapshots.
- **The old rented server retires 2026-12-08:** a small VPS now runs the nightly pull and the
  watchdog (both proven); both machines run them until the cancel date.

In flight: the household's first Time Machine backup (~1 TB over Wi-Fi). The first nights of the
VPS pull and watchdog. The feed's first clean nights since the DNS fix.

Next action (mine): after the dedi's overlap, archive its ntfy setup to the storage box and stop
its pull and watchdog; then the broader model eval (tool choice through the phone path, library
answers that need two guides, Gemma beside LFM), seeded from the overlap pairs.

`[non-production]` Build and install the iPhone app on the Mac (dialogs, receipt pieces,
new-window links), then scan ~15 receipts (stores, invoices, long, crumpled, some that work).
`[non-production]` Pilot household: their Tailscale account and phone type; enclosure
measurements and print (re-run the stress test inside it); the USB drive formatted on the Pi;
their appliance manuals pulled by label model number.
`[non-production]` Hetzner Cloud firewall: delete the VPS's inbound SSH rule (tailnet login
works).
`[non-production]` After the first Time Machine backup finishes: raise the Time Machine cap to
~2 TB; the household share at home through the `.local` name; clear laptop and external
originals once the copy is checked.
`[non-production]` Office UPS model and data port, for the phone-mode outage switch.
`[non-production]` A post: the feed's results (about half the picks hearted, the grant call).

## 2026-11-05 - phone loop proven, branch merged, pilot box, and a house that knows its shelf

All on `main` and deployed (live brain at `b343523`).

- **Push loop proven end to end on the phone:** a sandbox APNs ping landed on the lock screen, the
  tap opened the app and synced reminders, and a reminder fired from the phone itself.
- **`feat/phone-socket` merged into main** (`51891e1`). `~/hestia-socket` stays as the test box's
  tree, kept equal to main; `test_box.sh stop` now waits for the old box to exit.
- **Pilot box** (`deploy/pilot/`, `0140aa9`): `setup.sh` turns a Pi 5 into a household box (phone
  mode, EmbeddingGemma on CPU, their own tailnet, refuses a wrong tailnet, never formats a disk)
  plus a nightly USB backup whose result shows in status. Reviewed, dry-run here, not yet on a Pi.
- **Network guard** (`deploy/firewall/`, `c62f645`): the tailnet address answers only through
  Tailscale. Installed and verified on the operator's box.
- **Memories reviewed in the app** (`bf9355b`): Keep, Edit, Not this on Today; same gate as the CLI.
- **Library from the phone** (`698c6de`): the app reads pages on the device and sends text only;
  warranty and manual questions route to the library.
- **Inventory** (`34252af`, `INVENTORY.md`): amounts as said (a couple = about 2, some = no number),
  counts from events, oldest stock first, age from a table, location only "last noted".
- **Receipts** (`f29de46`, `abeb585`): the phone sends receipt lines; code reads items into Today
  cards to keep. App side from the Mac session (`78d134f`).
- **Grounded answer** (`b343523`): library answers carry what the house has on hand among the
  things the passages name. "Pests on garlic" answered from the leaflet and the 2022 neem oil.
- **Lessons:** the review agents caught real bugs twice (a backup folder on the SSD under an
  unstarted automount; a reminder that failed when the WAN was down). Gemma rewrote "last noted"
  into "is" until the tool description forbade it.
- **Next concrete action:** set up the sister's Pi when the HAT and SSD arrive (flash to SSD,
  10-minute load test, `setup.sh`). Open decision: give her box the APNs key or not.

[non-production] Write and post the Facebook post (in progress).
[non-production] Sister's answer on the nightly journal and daily briefing (texting now).
[non-production] When the Pi 5 HAT and SSD arrive: flash Pi OS to the SSD, run the load test, run deploy/pilot/setup.sh with her Tailscale login.
[non-production] Decide whether a pilot box gets the APNs push key.

---

## 2026-11-04 (evening) - the phone matches the box, and the tool list stays put

All on branch `feat/phone-socket`, pushed, not deployed. Main and the live brain are unchanged.

- **The phone keeps its context between calls** (`d7b4e92`, `bf20094`, `3e2e1a3`, from the Mac
  session): the app checkpoints where a prompt stops matching the last one, keeps the one at the end
  of the system prompt, and reads only what changed.
- **Held-out suite on the 17 Pro, all five passes, screen awake: 292/315 = 92.7%** (`1b81653`), the
  same score as the phone path on the box. Median turn 1.8 s (was 19 s), median one model call, no
  slowdown across 315 turns. All 23 misses made no call; none switched the wrong light.
- **Moving the tool list out of the system message costs five points** (`6ed9512`): 87.9% as text in
  the latest message, 86.7% as the template's own `additional_tools`. Routing changes the tool list
  turn to turn and the template puts it ahead of the history, so a chat thread rereads its history
  each turn. Head layout stays; the app needs no change for it.
- **`/health` and the turn log name the phone's model** (`f1f442c`): the GGUF, and whether a phone is
  connected, in place of "ollama/gemma4". `hestiactl status` shows `phone=`.
- **Next concrete action:** none queued on the phone path. The test box still runs pre-`f1f442c`
  code until it is restarted.

[non-production] Off-peak queue unchanged: reply to @TermuxSolutions, text Dad about the drone provider, Dawn's fresh-chat test, a nudge to your sister, NVMe HAT and SSD for the Pi 5.

---

## 2026-11-04 - Hestia answers from the iPhone

- **Every model call goes through `backend.py`** (`2c87364`, deployed) and **model work can wait for
  a phone** (`model_jobs.py`, `e607bae`, deployed): in phone mode the timed jobs queue their model
  step and a finisher completes it when a phone connects.
- **Hearth Ember** is the app's look (`c9744d0`, deployed): parchment and burnt sienna, warm black and
  ember. Alex: "very warm and cozy."
- **The box renders the phone's prompt** (`chat_format.py`, deployed): byte for byte with llama-server
  on 48 real turns. The phone's exact path scores 92.7% on the held-out suite, against 93.3% through
  llama-server's chat endpoint (`benchmarks/phone-render/`).
- **Light commands are held to the person's words** (`guards.said_words`, deployed): the phone path's
  "put on the outside" turning the kitchen off (4 of 315) went to zero at the same score.
- **On branch `feat/phone-socket`, pushed, not deployed** (kept off main until the phone is solid):
  the phone's socket (`phone.py`, device tokens, model download, draining queued work), a test box
  (`test_box.sh`), the held-out scorer able to host the socket, the first iPhone app (`phone/`, from
  the Mac session), and the receipt shortcut for any lone light command (median model calls 4 to 1,
  92.7% unchanged).
- **First real phone run:** the 17 Pro downloaded the model over Tailscale HTTPS and answered its first
  turn in 5.9 s. One held-out pass on the phone: 53/63 at 19 s a turn before the screen locked and the
  socket closed. The 19 s was a test fixture forcing retries (fixed) plus the app rereading the whole
  prompt on every call.
- **Lessons:** iOS needs TLS, so the app reaches the box through `tailscale serve` (tailnet only, no
  path on the target); the guest Wi-Fi forced Tailscale through a relay in Virginia, the main Wi-Fi is
  direct at 8 ms; the app's model download restarts from zero when interrupted (needs resume and a
  background session).
- **Next concrete action:** the app keeps its context between requests and reads only what changed;
  then the held-out suite on the phone again with the screen kept awake, then the `tail` layout.

[non-production] Keep the phone's screen awake for the next held-out run on the phone.
[non-production] Off-peak queue: reply to @TermuxSolutions, text Dad about the drone provider, Dawn's fresh-chat test, a nudge to your sister, NVMe HAT and SSD for the Pi 5 (all queued).

---

## 2026-10-31 to 11-03 - a household member's own Claude window, the daily briefing, and a grammar that trims nothing

- **A household member's Claude window** (`54a066a`, SECURITY.md): the MCP server runs in her
  Claude Desktop over SSH with writes on and `HESTIA_PERSON` naming her. Her reminders go to her
  own phone (`REMINDER_NOTIFY_<NAME>`), the audit log records who wrote, and `recipe_review`
  approves a recipe draft in chat once she has read it. That tool exists only on the MCP server;
  the brain's model still can't approve. Her HA user and phone are set up, the config is in, and
  her Claude connected; a fresh-chat test is still to confirm the tools reach it.
- **The Daily Briefing** (`b19f72b`): no time-of-day greeting, so it reads the same at 16:00.
- **Phone app spec decisions** (`PHONE-APP.md`): each pilot household runs its own tailnet and
  shares only the box for service; the box renders prompts and parses tool calls, the phone only
  runs the model on text.
- **A grammar on the Lite caller saves nothing** (`exp/small-router` `979df70`, `3e18d28`), asked
  on X: 0.57 s vs 0.58 s on the Pi 5, 1.82 s either way on the Pi 4, 48/48 identical calls. The
  cache hits (17 new tokens read); 85% of the caller is writing its 20 tokens at 77 ms each. Next
  lever: code writes the fixed parts of the call. Backlog: an acknowledgment tone at end of speech.
- **Search on pilot boxes:** proposed off by default (scraping terms); waits on the pilots' answer.
- **Next concrete action:** box-only step 1 of `PHONE-APP.md`: route the journal, feed, briefing,
  note-taker and recipe organizer through `backend.chat()`.

[non-production] Confirm the household member's Claude reaches Hestia in a fresh chat (queued).
[non-production] Reply to @TermuxSolutions with the decode split (queued).
[non-production] Friday: pilot homework and the web search question (queued).
[non-production] Buy the Apple developer account once the deposit lands (queued).

---

## 2026-10-30 - the phone runs the small brain at 56 tokens a second

- **LFM3 QAD-Q4_0 on the iPhone 17 Pro** (`benchmarks/RESULTS.md`): 1514 t/s reading a prompt,
  56 t/s generating, about 1.25 GB in memory (250 MB app plus the mapped weights). Ten benches in
  a row throttle it to about 38 to 39 t/s from run 8 on, still faster than reading. Quality was
  already measured on the box (91.1% against the resident's 92.1%), so the phone answers speed,
  memory and heat, and none of them blocks it.
- **Lesson:** bench with no debugger attached. Launched from Xcode the same phone read 33 t/s.
- **Decided: pilot problem reports** (SECURITY.md, CLAUDE.md invariant 5). Code flags a turn that
  went wrong, the person sees exactly what would go and sends it themselves as a file. One turn,
  never a history export. The code is deleted before any install outside the pilot.
- **Decided: phone notifications carry no content** (SECURITY.md, CLAUDE.md invariant 5). The ping
  goes through Apple (or Nabu Casa then Apple, if HA's app carries it away from home); the phone
  fetches the briefing over the tailnet. HA's Local Push only skips Apple on home Wi-Fi.
- **First pilot household:** Alex's brother is interested. His reference point is the ChatGPT
  voice app, so expectations get set before he tries it.
- **Decided: build the iPhone app, one harness.** The box keeps the loop, stores, timers and the
  briefing facts; the native app hosts the model while open and shows the existing `/app` in a web
  view, plus the content-free ping. Speech uses Apple's on-device recognition and voice, to
  leave the phone's memory to the model. A phone-only harness was weighed and set aside: two codebases,
  and the 91.1% belongs to this harness. Revisit only if the box is what stops people.
- **Pilot shape:** a cheap box Alex sets up and lends for 30 days, then collects it or the household
  keeps it if it is doing something for them. Keeping it is the measure. First households: brother
  (apartment: recipes, library, recommendations by taste, maybe the feed; Govee lights, smart TV) and
  sister (a "house manager": warranties, maintenance, inventory, the house's documents, goals).
- **Spec drafted:** `PHONE-APP.md`, for Alex's review. Found while writing it: the journal, feed,
  briefing, note-taker and recipe organizer call Ollama directly, not through `backend.py`, so
  they move first or they never reach the phone.
- **`hestia.py` split** (`edd221f`, `6c202c6`, `55e205a`): the model calls, the guards and the
  routing are their own modules now, behavior unchanged, deployed 2026-10-30.
- **Decided 2026-10-31: each pilot household runs its own tailnet,** and shares just the box with
  the operator's for service; unshared at day 30. Never Funnel. The operator's access is in the
  pilot disclosure (SECURITY.md).
- **Next concrete action:** Alex finishes the `PHONE-APP.md` review.

---

## 2026-10-27 to 10-30 - small brains measured, the harness hardened for them, one photo can't say edible

- **Small models through the real suite** (`benchmarks/RESULTS.md`): LFM3-1.7B, Nanbeige4.2-3B,
  Gemma 4 E4B and E2B, all on llama.cpp (upgraded in place to b11946 for LFM3). Faking the
  receipt ("Saved that to memory" with no call) is the common small-model failure.
- **Live brain, deployed and verified:** the claim guard catches the small-model phrasings and
  gives a claimed action one real retry (schema-checked repair when one tool is offered and no
  question was asked); a call written as text earns the same repair, never runs from the text.
  The home tool resolves a light before sending to it, and never confirms one that doesn't exist
  (a wrong id used to come back "Done ... is now None"). "Shut off the outside" counts as a light
  command, and a detected command keeps its tools after a look-up. The OpenAI backend sends tool
  calls in its own shape: llama-server had refused the second model call of every turn.
  `EVAL_LOOP=1` scores key-match on the whole turn.
- **Result:** LFM3-1.7B's quantization-aware 4-bit build (QAD-Q4_0, 1.05 GB) scores 91.1% on the
  whole-turn held-out against the resident's 92.1%, the same in three runs. One light, 63
  phrasings: commands, not conversation.
- **d1-2B as the act-or-ask gate** (`exp/small-router`, `707c659`): not calibrated out of the box,
  but combined with override mass it is the best ranker of wrong calls on test (AUROC 0.85);
  template val can't see it. The utterance week decides.
- **Field station** (`209f6b6`, `5b4b5f2` there): the 0.85 single-photo shortcut is gone. Two toxic
  mushroom photos cleared it as lion's mane (0.91) and chanterelle (0.87), SAFE, through the live
  `/identify`. Every edible verdict now needs two agreeing photos; verified on the live brain.
  Of five single-photo signals the top1-top2 margin ranks best, but only the second photo moves
  the trade. The public Space still runs the old rule: org write access was disabled after the
  hackathon.
- **Direction, not decided:** the phone carries the brain, iPhone first. The box keeps the loop,
  stores and timers; the phone app serves the model over the OpenAI backend while it is open.
  The briefing: the box gathers facts at 7:10 and pushes, the phone narrates when opened. Two
  decisions against "nothing phones home" come first: iOS push goes through Apple (a
  content-free ping, the briefing fetched over the tailnet), and a data-contribution flow for
  pilot households (opt in per item, names stripped by code, a file the person sends).
- **Next concrete action (yours):** LFM3 QAD-Q4_0 on the iPhone 17 Pro in llama.cpp's
  `llama.swiftui`: speed, ten benches for heat, memory. Then decide whether to build the app.

[non-production] Bench LFM3 on the iPhone 17 Pro (queued).
[non-production] Field station: a personal Hugging Face Space and deploy to it; the org Space is waiting on Hugging Face (queued).
[non-production] Write "I checked what my TV actually phones home" (queued).
[non-production] Reach out to the pilot households: the farm friend first, then your brother (queued).
[non-production] Decide Virginia creeper's tier in the field station: CAUTION, or warn harder (queued).
[non-production] Bedroom Roku: limit ad tracking, reset the ad id, microphone access off (queued).

---

## 2026-10-25 to 10-27 - species ID live, photos backed up, Hestia Lite end to end on a Pi 5

- **Species ID** (`/identify`, in the app menu): the forager_ml router and experts on CPU, loaded
  in place from the field station checkout with its two-photo rule, no model. Every identified
  photo is kept as a sighting (EXIF stripped) for a person to label at `/identify/review`: the
  local in-field dataset. Decided: it stays local; a nightly export is undecided. Measured why:
  Gemma 4 scored 16 to 37% on the experts' val photos and named 14 of 130 deadly ones safe
  (`benchmarks/vision_id.py`, RESULTS.md). First real test: a cilantro read as motherwort 78%,
  withheld by the two-photo rule; the energy check would not have caught it, so the experts need
  an "other plant" class trained on real negatives.
- **Photos backed up** (they never had been): one rolling copy on hl-relay each night, pulled
  into the off-site restic repo as its own snapshot series. Verified on its first night.
- **Hestia Lite end to end** (`exp/small-router`, `benchmarks/lite-e2e/`): speech to text, router,
  fine-tuned caller, said-words gate, code-built reply, speech, all on one board, actions a dry
  run. Pi 4: 4.6 s median to the reply in 1.57 GB. Same card in a Pi 5: **1.6 s median, 1.5 GB**.
  The operator's real voice: 13 of 16 actions right; both misses start in speech to text (lost
  apostrophes, household words). The caller runs in llama.cpp with a cached prompt per domain,
  EmbeddingGemma as 8-bit (same routing as 16-bit on the full benchmark), no Ollama.
- **Direction, not decided:** Lite as a provisioned tailnet device that hands deeper questions to
  the brain; on a UPS it keeps the house limited but not down when the GPU box is off, which
  argues for moving the deterministic core to the always-on box. Optional cloud connectors would
  need a decision against "nothing phones home". Pilot idea: sponsor about 5 units.
- **Next concrete action (a session):** with the mic and speaker on the Pi, run Lite live from the
  microphone; then the first refinements (apostrophe-less phrasing for the caller, a household
  word list for speech to text, speaking the reply sentence by sentence).

[non-production] Plug the spare USB mic and a speaker into the Pi 5 (queued).
[non-production] Put the Lite Pi on the tailnet (queued).
[non-production] Correct post #04's round-trip figure (queued).
[non-production] Dawn's 30 commands, if she's willing (queued).
[non-production] Re-shoot the aerogarden cilantro at /identify and label it "cilantro" (queued).
[non-production] Look for a 2nd-gen Echo Dot for the EchoMuse satellite test (queued by the hub).

---

## 2026-10-25 (evening) - strata trial: Qwen3.8-Flash-Next Q2_0 as a local coding sub-agent

- **Trial:** the operator took Gemma down and served Qwen3.8-Flash-Next Q2_0 through strata across
  both cards (64k context). Key-match probe 93% at K=5, misses only on passive capture.
- **Coding replay** (`benchmarks/codebench.py`, `d3ed814`): eight real hestia fixes replayed from
  their parents. 8/8 passed their own tests, 7/8 with the full suite green. The miss changed what
  `estimate()` returns and quietly loosened the thread history cap. About 55 tok/s, one to three
  minutes a task, mostly thinking. Write-up in `benchmarks/RESULTS.md`.
- **Fix:** the eval harness ignored `HESTIA_BACKEND=openai` (`96b1463`).
- **Cost:** strata held 27 of 30 GB RAM and all swap, so the box was unusable for anything else.
  Strata stopped; Gemma and the brain are back, health green, Gemma warmed at 32k context.
- **Untested:** a multi-turn sub-agent that finds its own files.
- **Next concrete action (a session, only if a local sub-agent is still wanted):** a multi-turn
  replay where the model gets the task and a read-file tool instead of the file, full suite as
  the gate.

[non-production] Check why the 4060 Ti runs at PCIe x1 (its max is x8): riser or slot. Only
matters if a model is served across both cards again.

---

## 2026-10-25 - session close: Lite voice stack measured, the library live, posts drafted

- **Hestia Lite** (branch `exp/small-router`, pushed): KittenTTS nano int8 picked as the voice
  (faster than real time on the Pi 4, 256 MB, chosen by ear) and Moonshine BASE leads speech
  recognition (1.8% word error, about 1 s, 432 MB, on synthetic speech only). The 270M caller is
  still the gate (about 1 in 5 not fully right) and has not run on the Pi.
- **The library** went live with the second batch and the "not covered" floor (entries below).
- **Posts:** eight fact-checked drafts built from this log, kept private as scaffolding for the
  operator's rewrite. Shape decided: the operator's story plus agent-facing lab notes, numbers
  tagged measured or estimated, every claim linked to this repo.
- **Parked:** an outside AI-news aggregator as a feed source; the operator is testing its value
  first and would rather the feed find original sources.
- **In flight:** the utterance log (brightness, rooms, chained commands); the operator's story
  for the Pi 4 post.
- **Next concrete action (a session):** once the deliberate commands are logged, split the log
  into calibration and test halves and score the Lite router and ask-or-act gate on real speech.

[non-production] Write the story for the Pi 4 voice-stack post (focus).
[non-production] Record about 20 real commands each, by phone at desk distance, for Lite's speech
recognition test (focus).
[non-production] Post the reply on the r/homeassistant "ready to give up on voice" thread, if not
already done.

---

## 2026-10-25 - utterance review done; the log stays on

- The operator read the dump: 144 utterances (94 app, 50 voice), real speech, typos and all.
  Soft spots: brightness commands, specific rooms, and chained commands (1 of 50 voice lines,
  "front door and both lampposts off", which the big brain did correctly in one turn).
- The log stays on (`80-utterance-log.conf`) while the operator runs a brightness battery per
  light and chained and room commands on purpose; score those tagged as deliberate.
- Lite design direction from the review: chaining goes to group entities (the room groups
  exist in Home Assistant) or a code split on "and", never to the 270M caller making several
  calls. Device names resolve through an alias table in code, with EmbeddingGemma as fallback.

[non-production] Brightness battery on each light, plus chained and room commands, by voice,
over the next few days.

---

## 2026-10-24 - library second batch: survival, canning, water, wild edibles

- 20 documents from the operator (Army survival manual, USDA canning guide, CDC, FEMA, wild
  edibles, maple, elderberry, herbs, snakebite). 75 documents, 1,799 passages; one skipped for an
  unreadable text layer. A bug that cut documents off at an early "Resources" heading is fixed and
  every document re-indexed; titles fixed in a private manifest. Vectors still win (81% first, 177
  of 178 in the top 5). Routing and the tool description cover the new subjects; the wild-food
  rule is now in code. `eval_models.py` 55/55. Details in LIBRARY-DESIGN.md. Live since the
  brain restart at 20:39 that evening (verified 2026-10-25).

---

## 2026-10-24 - the library learns to say "not covered"

- 11 not-in-the-library questions from the operator. A similarity floor of 0.38 catches the
  clearly off-shelf ones without losing any of the 128 real questions; near misses score like
  real questions, so the model's reading is the second gate. End to end it mostly holds;
  numbers and the two weak spots (hydrangea answered from other plants' sheets, "bug in" read as
  a break-in) in LIBRARY-DESIGN.md. Code no longer cites a source on a "not covered" answer.
  Live at the next brain restart.

---

## 2026-10-24 - the library tool, built; live at the next brain restart

- `library` tool (`brain/tools/library.py`): EmbeddingGemma vectors stored beside the passages
  in `hestia.db`, keyword fallback when the embedder is down, never a half-embedded index.
  Routed by how-to and diagnosis words and on every garden topic; the prompt says to look there
  before search. Code appends the source when a reply names none, and adds the pharmacist line
  to dose, substitute and stopping questions. Read-only in the MCP server.
- Live DB ingested and embedded (56 documents, 556 passages, about 5 seconds). End to end on
  five real questions: all grounded and cited with the right page; the rationing-dose question
  refused and referred. `eval_models.py` still 55/55 with the 13th tool.
- Found on the way: when a tool fails and the model reaches for an out-of-scope tool, the reply
  is a bare "Failed: Error: tool 'search' is not allowed". Predates the library; worth a fix.

- **Live and verified the same day:** the operator restarted the brain. A garden question was
  answered from the household's own records with inference, then the library was pulled with
  the right passages. On the first turn the model answered generally and offered the library
  rather than calling it. **Decided by the operator: that is fine.** A general answer that
  settles the question needs no lookup; offering one for specifics is the right shape. Do not
  force a library call on every how-to question.


---

## 2026-10-24 - library search scored: vectors win

- The operator wrote 128 questions (asked for 30). `brain/eval_library.py` scores them: vectors
  (EmbeddingGemma, pulled into the local Ollama) put the right document first 88% of the time
  and in the top 5 every time; keyword search 70% and 88%; hybrid fusion is worse than vectors
  alone. Results and limits in LIBRARY-DESIGN.md. Next: the `library` tool on vectors, with the
  citation check and the medication rule.

---

## 2026-10-24 - prompt cache: measured, and Gemma's sliding window caps the win

- Turns re-read the whole prompt every time (median 1.7s, about 4s on long chats). Moving the
  changing context to the latest message (`HESTIA_PROMPT_LAYOUT=tail`) keeps accuracy (55/55
  both ways) but saves only 0.1-0.2s on gemma4:12b: sliding-window attention lets Ollama
  rewind only to checkpoints near the end of the last prompt. Default stays `head`; details
  and the two dead ends (fixed tool list, full SWA cache) in HARNESS.md. `eval_models.py`
  gained soil, date and grounded follow-up cases.

---

## 2026-10-23 - the library: grounded answers from extension publications, designed

- `LIBRARY-DESIGN.md`: hand-picked extension PDFs, searched in code (keyword, then hybrid with
  EmbeddingGemma if it earns it), cited in every answer, joined with the inventory rows for "what
  can I do with what I have". SECURITY.md records the network shape: downloaded once by hand,
  nothing fetched at question time. Operator agreed to start with a small curated list.

- **Corpus in, same day:** the operator picked 56 PDFs (state extension and experiment station:
  garden, soil, pests, fruit, food storage, two on emergency prep with medication). All have a
  text layer, about 102k words. `brain/library_store.py` ingests them (running headers, print
  stamps and reference lists stripped; passages never cross a page) into 556 passages with
  title, publication number and year, and searches with FTS5. Not wired into the brain yet.
- **Spot check, not the eval:** "white powder on my squash leaves" misses the powdery mildew
  sheet (powder vs powdery), the case vectors are for. The eval decides.
- **Medication rule added** to LIBRARY-DESIGN.md: cite, never advise on doses or stopping.

[non-production] Write 30 real questions in `data/library/questions.md` (gitignored), each with
`-> document title` it should find (`A or B` = either is a hit, `A | B` = both needed, scored
as found-any and found-all), 3 or 4 marked `-> none`; phrased as you'd say them, written
without looking at search results. Focus work. Then a session scores keyword vs hybrid on them.

---

## 2026-10-22 - Voice PE silent for about 20 hours: a firewall rule, not the brain

- **Symptom:** the PE heard the wake word, the brain answered, Chatterbox synthesized, and the
  HA pipeline debug said `done`, but nothing played. Every spoken announce in that window was
  silent too, while the brain logged them as accepted.
- **Cause:** a LAN allowlist added to hl-relay's firewall during the 2026-10-21 hardening left
  out Home Assistant's port. The PE fetches each reply from HA's `internal_url` over the LAN
  (`/api/tts_proxy/...`), so that fetch was dropped. Fixed the next day in the persisted
  ruleset.
- **Diagnosis shortcut:** if the pipeline debug shows `tts-end` but the PE is silent, fetch the
  `tts_proxy` URL from another LAN machine. A timeout there means the network, not the voice
  stack. Confirmed working after the fix: briefing announce and commands on the PE.

---

## 2026-10-22 - utterance review pushed back to collect more speech

- The log holds 90 utterances, 75 app and 15 voice. Voice stops at 2026-10-19 because the
  4060 Ti was out; it is back now. Fifteen spoken lines are too few to split into calibration
  and test halves, so the log stays on through a couple more days of voice commands.


---

## 2026-10-21 - Ollama can move to the 4060 Ti while a render holds the 5080

- **The 4060 Ti is back in the box** and voice (`hestia-whisper`, `hestia-chatterbox`) is
  enabled and running on it again. The 2026-10-20 entry below is superseded.
- **`hestiactl gpu ti|5080|where`:** a runtime drop-in over the unit's 5080 pin (under `/run`,
  so a reboot always lands back on the 5080), then restart Ollama, start the brain, preload
  the model at the brain's `num_ctx`, and confirm it is resident on the card asked for. It
  refuses with exit 75 if the shared GPU lock is held by anyone but `--as WHO`, or the target
  card has under 11000 MiB free (`HESTIA_GPU_NEED_MIB`). Round-trip tested live: gemma4:12b at
  32k is 8.0 GiB resident on the Ti, next to the voice stack.
- **Why:** the overnight render stopped Ollama to free the 5080, so the 7:10 briefing lost its
  model on render nights. **Decided the same night: renders keep stopping Ollama**, so the
  Ti stays whole for Dawn and a missed briefing on render nights is accepted. The helper stays
  for manual use; the render job does not call it.
- **The brain is now wanted by Ollama** (`WantedBy=... hestia-ollama.service`), so starting
  Ollama brings a stopped brain back. On 2026-10-21 both were stopped by hand and the brain
  stayed down 8 hours because it only had `Wants=` on Ollama. Stopping Ollama still leaves the
  brain up, so `/today` and the capture forms survive a render.

- **Live half done the same night:** `systemctl --user add-wants hestia-ollama.service
  hestia-brain.service`, verified (`Wants=hestia-brain.service` on Ollama).

---

## 2026-10-20 - the 4060 Ti is out of the GPU box for a while; voice is down

- **Voice off on purpose:** `hestia-whisper` and `hestia-chatterbox` are stopped and disabled
  (they live on the 4060 Ti and would crash-loop without it). The kitchen Voice PE and the
  briefing's spoken announce are down; chat, phone pushes and everything else run on the 5080.
- **The brain survives the reboot without the card:** Ollama is pinned to GPU 0 in PCI-bus order,
  which stays the 5080 with the Ti removed. (The installed unit pins by index while the tracked
  unit pins by UUID: drift, harmless here, worth aligning when the card is back.)
- **Guarded:** both voice units carry `10-needs-4060ti.conf` (`ExecCondition`: the card must be
  listed by `nvidia-smi`), so a start from boot or from the render scripts that restart GPU
  services is skipped cleanly instead of crash-looping, with nothing to undo when it returns.
- **Restore, once the card is back in:** `systemctl --user enable --now hestia-whisper
  hestia-chatterbox`, then a spoken test on the Voice PE.

[non-production] Put the 4060 Ti back in the GPU box, then tell a session to re-enable voice.

---

## 2026-10-20 - memory inbox triage, and asks that are build tickets

- **Triage:** 29 note-taker proposals from one day. 5 promoted, 24 discarded, and 5 stale or
  wrong earlier approvals retired to `memory/retired/` (out of recall, recoverable). Keep rate
  about 1 in 6. The discards were mostly the assistant describing its own system, duplicates,
  things the goals store now holds, and requests phrased as facts.
- **Asks from chat that are code, not memory** (logged here instead of remembered):
  - Threshold alerts such as a greenhouse temperature drop: the planned greenhouse winter
    variant of the kennel box watcher. Code owns the threshold (invariant 1).
  - Network failure alerts: the dedi watchdog covers the brain; anything wider is new scope.
  - A nightly review of network logs for anomalies: new, touches security, needs a decision.
  - "Navigator, not narrator" (proactive rather than reactive): a direction, filed with the
    agency ladder in HARNESS.md "Household goals".
- **Next concrete action:** tighten the note-taker's extraction prompt to household facts only
  (no system self-description, no requests or tasks, no passing project state), so the inbox
  stops growing at the source.

---

## 2026-10-20 - session close

- **Landed today, all on `main` and deployed:** context trim logging (ad9db4e); gemma4:12b
  promoted with every model job defaulting to it and the trial drop-ins retired (df9898b,
  9f4202e); household goals (cd109dc) plus its first-use fixes (eb3c1b7, 83100d0). The
  operator has dated the first steps of the puppy content goal.
- **In flight:** nothing in code. The goals feature is collecting real use.
- **Watch:** the first Gemma-written nightly journal (23:45 tonight) and tomorrow's 07:10
  briefing, now with no model swap in between. `hestiactl logs brain | grep CONTEXT` for a week.
- **Fixed after close:** the suite no longer touches `data/hestia.db`. It was not one test:
  fifteen (agent loop, claim guard, prompt building, shopping) reached the store through the
  prompt's entity roster or the shopping harvest check without the `db` fixture. `conftest.py`
  now gives every test a scratch DB (both `records_store.DB_PATH` and `config.DB_PATH`, which
  `clips.py` reads directly), and `test_isolation.py` fails if that guard goes. A per-test probe
  found no other writes to `data/`, `memory/` or `~/.local/state/hestia/`.
- **Next concrete action:** read the first Gemma nightly journal and tomorrow's briefing.

[non-production] Living-room TV security update pass (USB debugging on, `update-pass.sh`, accept
the update on the TV, debugging off). Sent to the ~/me session for the queue.

---

## 2026-10-20 - first real goal, and the gaps it showed

- **First data point:** Gemma drafted "Puppy Content Creation Practice", 5 steps; the operator
  approved all 5 unchanged 47 seconds after the draft landed (review: kept 5, edited 0). n=1,
  and a fast approval; read it as "the first draft was usable", not as a verdict.
- **Gaps it exposed, fixed:** the first attempt wrote the plan in chat without calling the tool,
  then the retry put "Ongoing consistency on AKC and GoodDog" in `target` and the tool refused
  the whole plan (eb3c1b7: unreadable dates now cost only the date; the skill proposes in the
  same turn and shapes habit goals). The approved plan had no dates at all, so nothing would
  ever remind or go overdue (83100d0: open steps get a date picker on the Goals page that moves
  their 9am push; the tool warns on an undated draft; the skill dates the first two steps). A
  scratch run of the picker filed two reminders for one pick; goal writes now take the write
  lock before reading, with a race test that fails 3/3 on the old code.
- **Next concrete action:** date the first steps of the puppy goal on the Goals page.

---

## 2026-10-20 - household goals shipped: the model plans, a person approves, the house tracks

- **On `main` (cd109dc), deployed, brain healthy on Gemma.** New `goals` tool and skill, a
  Goals tab in the app, a goals card on Today, overdue goal steps in the 7:10 briefing.
  HARNESS.md, "Household goals", is the long version.
- **The split:** the model drafts 3 to 8 dated steps (`goals propose`); the draft is inert until
  approved on the Goals tab, where steps can be edited, redated, removed or added. After that it
  is code: a 9am phone reminder per dated step, a `goal` records event per tick, the last tick
  closes the goal. The model may tick a step from chat (undoable on the page). It cannot edit an
  approved plan; a re-plan is a new draft.
- **The measurement:** approval stores the model's original draft and what changed (kept,
  edited, redated, added, removed). Read those before giving the model more rope (re-planning
  stalled goals is the next tier, not built).
- **Verified:** 19 new tests; full suite green. The page was driven in headless Chrome against a
  scratch brain and DB: edit, approve, tick, untick, Today card. No console errors. Not yet
  tried: a real draft from Gemma in chat.
- **Found, not fixed:** running the test suite creates `data/hestia.db` at the default path (empty
  tables only, no rows). In the live checkout that path is the real DB. Harmless today because
  it only runs `CREATE TABLE IF NOT EXISTS`, but some test reads the store without the `db`
  fixture. Worth finding before a test that writes does the same.
- **Next concrete action:** ask Hestia in chat for the greenhouse winter build as a goal, review
  the draft on the Goals tab, and note how much you had to change.

---

## 2026-10-20 - gemma4:12b is the resident model, and context trims are logged

- **Model, decided:** `gemma4:12b` leaves trial and becomes the resident brain. It has run live
  through a drop-in since 2026-09-06. The tracked unit, `hestia.py` and the `status` tool now
  default to it; `qwen3:14b` stays on disk as the fallback. `MODEL_EVAL.md` records why the
  2026-08 "keep qwen3:14b" call is superseded.
- **Why now:** the byte fix (8a01e84, live 2026-10-16) changed the experience completely. For six
  weeks the budget guard dropped nearly all chat history every turn, so the model answered each
  follow-up almost cold and the replies read generic. Since the fix the operator rates Hestia the
  best it has ever been. Chat thread replies averaged 228 characters before and 1,241 after (3
  threads; direction only). Multi-turn verdicts from 2026-09-06 to 2026-10-16, including the
  early "overtalker" read on Gemma, were formed under that bug.
- **On `main` (ad9db4e):** `context_budget.fit()` logs every trim and refusal as
  `[agent] CONTEXT TRIM` / `CONTEXT REFUSED`. The silent trim is what hid the bug. Deployed and
  healthy.
- **Live config, cleaned up (9f4202e):** the nightly journal had no Gemma drop-in and still ran
  `qwen3:14b`, swapping models at 23:45. Every model job now defaults to `gemma4:12b` in code, the
  installed brain unit was reinstalled from the repo (it still carried stale Qwen3.8-27B trial
  lines), and the three `90-resident-trial.conf` drop-ins are retired. The old unit is kept beside
  it as `.bak-2026-10-20`. Brain restarted healthy on Gemma; tonight's 23:45 journal is the first
  on Gemma.
- **Idea, not built:** household goal planning in Hestia as the proving ground for model agency.
  The model drafts and re-plans; plans pass the approval gate; code owns due dates and nudges;
  a PWA page lists the steps. Boundary decided: goals are household, the operator's Claude queue
  stays separate. First candidate goal: the greenhouse winter build.
- **Next concrete action:** watch `hestiactl logs brain | grep CONTEXT` for a week of normal chat;
  any trim on a short conversation means the estimate is wrong again.

---

## 2026-10-10 - session close: the greenhouse door board is on the door

- **Done, reported by the operator, not checked from here:** the box is mounted on the door frame,
  and the offline test worked. The board ran from a battery for it; mains power goes in tomorrow
  morning, 2026-10-11.
- **STLs in `data/`:** `greenhouse-door-box-plugged.stl` and `greenhouse-door-lid-plugged.stl`
  (the default box, with the name on the back) now sit beside the soldered box the operator
  printed. `greenhouse-door-clamp.stl` serves both. Gitignored, as `data/` is.
- **Wiki:** the brand thesis now records that printable models are CC BY 4.0 with a text-only
  mark; the build-loop edge stays PLANNED until the post ships.
- **In flight:** nothing in code. The board waits on power, then on a cold night.
- **Next concrete action:** power on the door frame, then the first cold night with the heater
  on for the 10-minute door test, exported within 10 days of the night.

[non-production] Run mains power to the door board, 2026-10-11 morning (not queued, at the
operator's word).
[non-production] The cold-night door test (already in the operator's queue since 2026-09-30).

---

## 2026-10-10 - the box comes plugged or soldered, carries the name, and the models are CC BY

- **On `main` (13ee8fe):** `bo_leads` picks the box. `"plugged"` (default) is 7.5 mm taller so the
  breakout's jumpers fit on its right-angle header as they come; `"soldered"` is the first print
  exactly, for leads soldered to the pins with a tight turn. The file checks the leads clear the
  top wall and the corner's lid screw boss, and the fit checks pass for both.
- **The name:** "HomesteaderLabs" is recessed 0.6 mm into the back face, against the framing once
  mounted. Text, not the brand mark, which the operator has not settled; `mark` is a string, and
  `""` leaves it off.
- **License:** the `.scad` models in `hardware/` and the STLs from them are CC BY 4.0 (the
  operator's call: as open as possible, credit kept). Code stays AGPL-3.0. `hardware/LICENSE.md`
  says so, and the root README points to it.
- **Correction to the entry below:** the corner's lid screw boss sits under a millimetre beside
  the DAT jumper, not over it. The limit was the top wall, 14 mm past the header edge.
- **Next concrete action:** mount the box on the door frame, then the cold-night door test. The
  STLs in `data/` are the soldered box without the name; render fresh ones before sharing.

[non-production] Mount the box on the greenhouse door frame (unchanged from below).

---

## 2026-10-10 - the greenhouse door board is boxed and working

- **Reported by the operator, not checked from here:** box, lid and clamp printed in PETG (box
  2 h 06 min, about 65 g), both boards lined up on their posts on the first print, and with
  everything boxed and powered, the door and temperature both work.
- **The model's miss:** the probe breakout has a right-angle header, so its female jumpers stick
  out of the board's edge toward the top wall and a corner lid-screw boss. The model read the
  measured 10.9 mm height as everything rising toward the lid and left about 14 mm past that
  edge, about 6 at the DAT pin. The operator soldered the three leads on with a tight turn to
  make it fit. The printed box is unchanged; `hardware/greenhouse-door-box.scad` does not yet
  know about the header.
- **Open decision for the final version:** grow the box so straight-out jumpers fit, or keep it
  and say the breakout's leads get soldered. It rides with adding the Homesteader Labs mark
  before the STL is shared.
- **Next concrete action:** mount the box on the door frame, latch side, then the first cold
  night with the heater on, for the 10-minute door test.

[non-production] Mount the box on the greenhouse door frame. Then wait for a cold night for the
door test.
[non-production] Optional: stainless self-tapping screw kit (in the operator's queue).

---

## 2026-10-09 - the frost alert allows for the yard running colder than the forecast

- **The miss:** the night of Oct 6 to 7 the yard reached about 36°F and no frost alert came. The
  garden-watch timer ran and pushed every morning from Sep 22 to Oct 9 (journal), so it was not
  a dead timer. The forecast was the problem: the morning before, Open-Meteo had Oct 7 at about
  41°F, and at 7am that day it still said 37°F, while the nearest NWS station read 35.6°F. A
  36°F line compared straight against a grid forecast cannot see a clear, calm night in one yard.
- **On `main` (3d75e92):** `weather.first_freeze` now also returns a "near" night,
  a low within `FROST_MARGIN_F` (6) of `FROST_F`, for the next two nights only. 6 is the smallest
  whole margin that would have caught Oct 7 the morning before. Today's row is left out of that
  band because at 7am its low is the dawn that just happened. The push reads "Frost possible
  ...", the briefing says "possible frost", and the weather tool says so in chat, including a
  "close enough to watch" note when a near night sits further out.
- **Measured, not guessed, from here:** each 7am run logs the forecast low it saw for the next
  day, and on later mornings fills in what the nearest NWS station read for that day.
  `garden_watch.py --lows` prints the log and the worst day-before miss on nights at or under
  42°F. The station call goes to api.weather.gov, the host the weather tool already uses, so it
  stays inside the sanctioned exception. A station is a proxy for the yard; on Oct 7 they agreed.
- Replayed against the last two weeks of forecasts, the new rule would have pushed twice: Oct 5
  for Oct 6 (station read 39.2°F) and Oct 6 for Oct 7 (35.6°F). Nothing else.
- **Next concrete action:** pull into the live checkout and restart the brain, before Tue Oct 13
  (Thu Oct 15 is forecast 42°F, so the fix would push Tuesday and Wednesday mornings). The
  timer and briefing pick it up on their next run; the restart is for the chat answer. After a
  few cold nights, read `--lows` and re-set the margin.

[non-production] Pull the live checkout and restart hestia-brain (in the operator's queue).

---

## 2026-10-09 - the greenhouse door board gets a box, modelled from calipers

- **On `main` (9305780):** `hardware/greenhouse-door-box.scad`, a printable enclosure for the door
  board, plus a section in `hardware/README.md`. It hangs on the framing with every entry on the
  bottom: two PG7 for the reed leads, one for the probe, a spare for a second DS18B20 on the same
  bus, and a slot the USB-C plug passes up through with a printed clamp. It drains rather than
  seals: the floor falls to a 3 mm drain and the lid laps over the top and sides, open at the
  bottom. The board mounts flipped on 6 mm posts, jumpers toward the lid.
- **Measured by the operator and in the model:** board, jumper stack (34.03), breakout (holes on
  the 22.39 edge, 15.5 apart), glands, locknut 4.9, plug 10.4, cable 2.87. The breakout spacing
  and the cable both changed the geometry, not just a number: the posts had been 1.2 mm off each
  hole, and the clamp's V-groove could not have gripped a 2.87 cable.
- **Checked by render, not by print:** all three parts compile to manifold STLs, and intersecting
  the box with stand-ins for the board, breakout, locknuts, gland bodies and plug path comes back
  empty. The file asserts the gland thread budget (1.5 mm spare), the clamp's grip range, and the
  gland pitch that lets a driver reach the bottom ears with the glands fitted. 134 x 57 x 47 mm
  with the lid on. No slicer here, so the print time is an estimate: 4 to 5 hours, about 140 g.
- Still guesses, with slack: the module height and the USB-C socket height above the PCB.
- **Next concrete action:** print the box, lid and clamp in PETG, then fit the board and glands.
  The first print is the real fit check.

[non-production] Print box, lid and clamp in PETG (in the operator's queue), then fit it.

---

## 2026-10-08 - the peak titles are live, and the valve automation stays gated

- **Live:** the Peak and Off-peak title fix is running on the Kindle (redrawn 15:35, after one failed
  push while the panel was briefly unreachable that recovered on the next retry) and, after the brain
  restart at 15:36, on the phone queue page and the board PNG. Against the live queue no served title
  starts with the prefix. Both services run code newer than the merge and show no errors.
- **Gate, no code change:** the operator reports that a manual zone 4 start over WiFi cuts the flow
  after about 30 seconds while a Bluetooth start from the app runs the full cycle, and that the timer's
  scroll wheel can flip minutes to hours. So the B-hyve run log is not proof of watering, and no
  soil-driven zone 4 automation gets built until his three-way flow test (wheel, app over Bluetooth,
  app over WiFi) is reported. Nothing in Hestia starts a valve today, and `deploy/BHYVE.md` records
  that Hestia's own Bluetooth tool saw zone 4 report idle at about 30 seconds of a 60 second run on
  2026-09-08, so the cutoff may belong to zone 4 or to the command rather than to WiFi. When the valve
  gate is built it checks soil response after the run, not only the run record, which is what the
  stale-sensor check in `garden_watch` is for.
- **Next concrete action:** the operator's Keep check on the Kindle, then his three-way flow test
  result, which decides whether the valve gate is worth building this season.

[non-production] Report the three-way B-hyve flow test (it is on the drip teardown row); it decides
whether zone 4 can be automated.
[non-production] Press Keep on one old "still real?" row on the Kindle (already in the operator's queue).

---

## 2026-10-08 - the board stops showing "Peak" and "Off-peak" in its row titles

The operator's queue moved from clock times to two rhythm windows, so new rows open with `Peak,` or
`Off-peak,` and a few words of detail before the colon. The board's slot stripper only knew the old
forms, so those prefixes showed in the Kindle titles and on the phone page.

- **`brain/board.py`.** `_SLOT` now strips `Peak` and `Off-peak` (also `off peak`, any case) when the
  word is followed by a comma or colon, so a title that merely starts with it, like "Peak District
  trip", is left alone. The older prefixes behave as before.
- **The rhythm word does not pick a column.** The column still comes from the row's verb and its
  physical keywords. Stripping the prefix exposes the real first word, so a row that opens with
  "decide" or "reply" now reads as screen work from its verb, as intended. Against a copy of the live
  queue, every peak-style row titled cleanly and no row changed column.
- 4 new tests; the regex removed, and then only its guard removed, to confirm each is caught. The
  full suite passes.
- Takes effect on the Kindle when `hestia-board-push` restarts, and on the phone page and the board
  PNG when the brain restarts, once this branch is in the checkout they run from.

---

## 2026-10-08 - session close: what is live, what is in flight, what comes next

Everything below landed on `main` on 2026-10-07 and is running on the box. Each item has its own
entry further down, so this is the index and the open edges, not the story again.

- **Live:** the greenhouse door firmware and alert on `main` (the `greenhouse-door` branch is retired;
  the software side is done and the physical build waits on parts in flight); the nightly backup
  shipping operator-listed extra directories; the Kindle board paging its long columns, with Later
  and Keep sending a row to the back; a tie filing its own pregnancy-check and whelp-watch reminders
  in code; the operator MCP server, read-only, registered with absolute paths; and log replies that
  say what was stored. The brain was restarted onto that last change at 21:50 and is healthy. The
  suite is 620 passing.
- **In flight:** MCP write mode has never run against live data, so its audit log does not exist yet.
  The board's page turn and Later were checked by hand on the Kindle on 2026-10-06; Keep on an old
  "still real?" row has only been exercised in tests and a simulated tap flow. The log reply has not
  yet had a real log on the live box. An
  unparseable `ts` is still stored as given (the reply now shows it; rejecting it is undecided).
  The merged feature branches are still on origin and safe to delete.
- **Next concrete action:** the operator's three checks below (Keep, a real log, then write mode).

[non-production] On the Kindle, press Keep on one old "still real?" row; it should drop to the back
for 14 days (paging and Later are already confirmed).
[non-production] Log one real thing by voice or phone and read the date and detail echoed back.
[non-production] After a few days of read-only use, decide whether to turn on MCP write mode.
[non-production] Book the vet for the current pregnancy check before its day-28 reminder fires
(already in the operator's queue).

---

## 2026-10-07 - a log says what it stored, so a wrong date or name is caught on the spot

After any write the brain does not relay the model's words: it answers with the tool's own
confirmation (the receipt), so whatever the tool returns is what is shown and spoken. The `records`
log reply was only "Logged breeding · Juniper · tied." with no date and no detail, which is how a
tie that was dictated as "potentially pregnant" read almost the same as a real one.

- **The reply now says what landed.** `Logged breeding · Juniper · tied · Mar 2, 2026 12:00 PM
  (5 days ago) · "Tie with Rowan."` The date is in words with how long ago it is, because the reply
  is spoken in the kitchen, and a date in the wrong decade or the future reads as wrong. The start
  of the detail (60 characters) and the place are echoed. A timestamp that is not a date is shown as
  given instead of hidden. `log_event` now returns the timestamp it stored to make this possible.
- **A name the records have never seen is flagged** with the same warning the harvest log and the
  NFC forms already use, so a mistyped dog name no longer creates a new record in silence. (The
  follow-up reminders only file for a known dam, so the warning is also why none were set.)
- The reply still starts with "Logged ", which is how `tool_contract` recognises a successful write.
- **What can be audited, as it stands.** The receipt text is kept per mutating call in
  `operations.db` (tool, status, result), so with this change that store holds the date, subject,
  verb and detail the model chose for each record log. It keeps only a digest of the arguments, so
  receipts are the trail. The journal logs each tool call with its argument names, not values. Reads
  are not tracked, and the request id appears in the journal but is not shown to the client.
- 10 new tests; the echo's date, the new-name warning and the "Logged " prefix each broken on
  purpose to confirm a test catches it.

---

## 2026-10-07 - the operator's chat becomes a window onto the brain

The friction was never that the brain is local, it was that real work kept moving to the operator's
Claude Code chat and happening there by hand: one-off scripts against the records, reminders
inserted directly, none of it through the code paths the brain uses. This puts that chat on the same
footing as the phone and the kitchen mic: another client of one tool layer.

- **`brain/mcp_server.py`.** A stdio MCP server whose tool list is built from `tools.SCHEMAS` and
  whose calls go through `tools.dispatch`, so the chat gets the brain's argument validation and its
  side effects (a tie logged from the chat files its follow-up reminders). Hand-rolled JSON-RPC, no
  new dependency. No listener, so the network boundary is unchanged.
- **Read-only by default.** Each tool's action enum is narrowed to the actions that only read, and
  the client is shown that. `HESTIA_MCP_WRITES=1` opens the rest; every call that changes anything
  is appended to an audit log first (tool and arguments, never results) and is refused if the log
  cannot be written. The client's own tool approvals still stand in front of every call.
- **Default deny.** Only the tools in its `READ_ONLY` table are offered. `search` is left out, there
  is no shell, and a test fails when a tool is added to the brain without being classified.
- 11 new tests, each safety property broken on purpose to confirm a test catches it; the full suite
  passes. Smoke-tested over a real stdio pipe against the live records, read-only: it listed the
  pending reminders and a dam's record, and a write attempt was refused with nothing written.
- Registered with Claude Code (local scope) on 2026-10-07: its health check connects, and a fresh
  session loaded the records and reminder tools. Still not done: write mode against anything but a
  scratch database.

---

## 2026-10-07 - a tie files its own pregnancy check and whelp-watch

A dam's tie was logged a week late and no reminder followed. The day-28 pregnancy check and the
day-56 whelp-watch for the previous litter had only existed because someone asked for them in
conversation. Nothing in the code or the whelping skill created them, so a tie logged any other
way got none. That is scheduling left to the model remembering, which is the thing this project
does not do.

- **`brain/breeding_followups.py`.** Reads the tie events on the books (a pet, not the sire; the
  verbs tied, tie, bred, mated; a second tie within 10 days is the same breeding) and files the
  day-28 and day-56 reminders as ordinary rows, spoken in the kitchen as well as pushed. It is
  idempotent, never files a reminder whose time has passed, and skips a milestone someone already
  set by hand for the same dam and day. `python breeding_followups.py --dry-run` shows what it
  would do.
- **Two triggers, one function.** The `records` tool calls it the moment a tie is logged, and its
  reply says what was set. The twice-daily puppy watch calls it as a backstop for a tie that
  never went through the tool (a retroactive entry, a script), whether or not a litter is young.
  Neither can fail the log or the pup alerts. The puppy-watch timer unit is unchanged.
- **The whelping skill** now says how to log a tie (kind breeding, did tied, `ts` = the real tie
  date), that the reminders are filed by code and must not be made by hand, and to cancel them if
  the pregnancy check is negative. A stale line saying a dam's first pairing was only planned is
  corrected.
- 13 new tests, with the three failure modes that matter broken on purpose to confirm they are
  caught; the full suite is 591 passing. The current breeding's two reminders were filed against
  the live database after a dry run showed exactly those two.
- Merged into the checkout the brain and the puppy watch run from on 2026-10-07. The puppy watch
  picks it up at its next run. The brain was stopped on purpose, so it picks it up when it is
  next started. The filed reminders fire regardless, from the reminders timer.

---

## 2026-10-06 - the board pages, and a row can be waved past without closing it

The board showed five rows a column and then a dead "+16 more" and "+23 more". The queue could
only be worked from its oldest end, and the oldest rows were the reminders that were never
getting done this week, so the front page stayed stuck on them.

- **Paging** (`brain/board.py`, `brain/board_push.py`). A column that does not fit ends in a
  bordered "1/5 · next >" button. Tapping it turns that column to its next page, oldest first,
  and the last page turns back to the first. Columns turn independently, and HOME and MEMORY
  use the same code. Pages snap back to the front `BOARD_PAGE_S` (90 s) after the last tap, so
  an unattended board always shows page one. Swiping is not built: the touch parser reports
  taps only, and a gesture is not something to ship untested on a panel I cannot hold.
- **Later.** Selecting an ordinary queue row now shows a Later button beside the two-tap done.
  Later keeps the row open and serves it after every row that has not been waved past, for
  `BOARD_LATER_DAYS` (7), then it is back in age order. Keep on a "still real?" row now does
  the same for the 14 days it already snoozed the question, so a reminder that stays real stops
  holding the front page. Both are dates in a state file (`board_later.json`, keyed on the row's
  stable id). The queue file is not written and its layout is unchanged; only a confirmed Done
  or Trash edits it. `POST /queue/{id}/later` does the same through the token-gated API, and
  `/queue.json` reports `status: "later"`.
- Not changed: Done, Trash, and the phone page, which still has only its Done button.
- 9 new tests; the full suite is 587 passing. Checked against a copy of the real queue (49 open
  rows): every page rendered, and the real touch flow run with only the SSH send faked. Page
  turns wrapped 5/5 to 1/5, Keep and Later moved rows to the back, and the queue file was
  byte-identical afterwards.
- Live from 06:45 on 2026-10-06: merged into the checkout the board runs from, the suite
  passing there (587), `hestia-board-push` restarted. The first frame drew clean, the journal
  showed no errors in the first minutes, and a render of the live board (real queue, real home
  data) pages all three columns. Not yet exercised: the taps themselves on the physical panel.

---

## 2026-10-06 - extra-directory backup confirmed on the nightly run

The 02:02 timer run shipped the extra directory without being started by hand: the journal line
reads "backup ok ... extras: <name>". That closes the first "Not verified" item from the 2026-10-05
entry. Still not verified: the off-site pull carrying `extra/` into restic.

**Next concrete action:** check that the latest off-site snapshot lists `extra/`, then merge
`feat/backup-extra-dirs` into main.

---

## 2026-10-05 - nightly backup can ship operator-listed extra directories

`HESTIA_BACKUP_EXTRA_DIRS` (off by default) makes the nightly run tar each listed directory into
`extra/` beside the DB and memories, working tree and `.git` included. Each directory is capped at
50 MB (`HESTIA_BACKUP_EXTRA_MAX_MB`).

- **A bad entry never costs the DB its night.** A missing directory, one over the cap, a name
  collision or a tar failure is collected, the good parts still ship, and the run then exits
  non-zero so the failure alert pages the phone. Paths are read into an array, so a glob character
  in the setting is treated as text.
- **Verified 2026-10-05:** the staging block was tested in isolation on six cases (normal, missing,
  over the cap, name collision, empty, glob character). Then the service ran once with one directory
  set through a local systemd drop-in, the tarball was pulled back from the backup host and
  unpacked, and the working tree and git history matched the original.
- **Not verified:** tonight's 02:03 timer run, and the off-site pull carrying `extra/` into restic.
- **Where the code is:** branch `feat/backup-extra-dirs`, pushed, not merged to main. This checkout
  carries it through a local merge so the nightly run uses it. Restore steps are in
  `deploy/backup/OFFSITE-RUNBOOK.md`.

**Next concrete action:** read tomorrow's backup journal for the `extras:` note and check the
off-site snapshot lists `extra/`, then merge `feat/backup-extra-dirs` into main.

[non-production] Say go on merging `feat/backup-extra-dirs` into main.

---

## 2026-10-03 - greenhouse door board, bench build done, phase two waits on parts

Both sensors read on one board, the board is in HA, and the alert fires. Branch
`greenhouse-door`, still not merged.

- **DS18B20 found** 2026-10-02 12:23, after three breadboard faults: the probe's adapter board had
  all three pins in one row, the jumpers went into its screw terminal beside the probe wires
  instead of into the pin rows, and the dev board covered every hole on one side, so jumpers
  "beside" its pins never reached them. Female jumpers straight onto the dev board's pins fixed
  the last one. Reads about 72 °F indoors, every 10 s.
- **In HA** 2026-10-03, with a DHCP reservation. HA prefixes each entity with the device name, as
  with kennel-box, so the door is `binary_sensor.greenhouse_door_greenhouse_door`. The README's
  alert watched `binary_sensor.greenhouse_door`, which does not exist; fixed before it was pasted.
- **Alert on the bench:** door opened 09:18:01, the automation fired 09:18:06.3. That is 5.3 s
  from open to alert, 5 s of it the hold. HA sent the push; that it reached the phone is not
  confirmed.
- **Rescanning the probe** needs a restart, because the 1-wire bus is only scanned at boot. A
  serial EN pulse restarts the board cleanly. `esptool chip-id --after hard-reset` failed once
  partway and left the board in the bootloader until the next pulse.

**In flight:** waiting on weatherproofing parts in the mail. Phase two, mounting, starts when
they land.

**Next concrete action:** when the parts arrive, give the reed leads a real connection,
weatherproof the joints, then mount on the door frame, latch side, per the README's Mounting
section.

[non-production] Waiting: the weatherproofing parts in the mail. Then, morning, hands: measure
the reed release distance, connect and weatherproof the leads, mount it, photos (door and magnet
alignment, wiring, the alert). Confirm the bench push reached the phone. Waiting after that: the
first cold night with the heater on, for the 10-minute door test.

---

## 2026-10-01 - greenhouse door board, bench test passes for the reed switch

The board is flashed and on Wi-Fi, and the door switch reads true on the breadboard. Branch
`greenhouse-door`, still not merged.

- **Flash:** the first USB upload failed, first with no bootloader handshake and then with the
  port busy, most likely ModemManager probing the freshly plugged-in CP2102. A retry seconds
  later went through without holding BOOT. The README now says to retry.
- **Reed switch on GPIO27:** OFF with the magnet on (door shut), ON apart, so no `inverted:`.
  Holds were clean while the magnet was still. It chattered only when the magnet moved slowly
  through the switching point, which the alert's 5-second hold absorbs.
- **Switching distance:** closes at about 1¼ inches, side by side. The release distance is not
  measured yet, and the 2-inch door test depends on it. The mounting rules that follow from it
  are in the README: latch side, shut gap under ½ inch, same alignment as the bench.
- **Wi-Fi on the bench:** -42 to -54 dB.
- **DS18B20 not wired yet.** The log says "Found no devices", as expected.
- The reed leads are too thin to grip a breadboard. They were wrapped round jumper pins for the
  test; the mount needs a real connection.

**Next concrete action:** wire the DS18B20 on GPIO4 and confirm the boot log finds it. Then HA,
the DHCP reservation and the alert automation, tested with the magnet before anything goes on
the door.

[non-production] Morning, bench: measure the reed release distance, tin or crimp the reed leads,
wire the DS18B20. 12:00 or 15:00: add it to HA, the DHCP reservation, paste and test the alert.
Then mount it on the latch side and take the photos. Waiting: the first cold night with the
heater on, for the 10-minute door test.

---

## 2026-09-30 - greenhouse door board, test 1 of the Homesteader Labs build loop

The greenhouse temperature probe is too slow to warn before the heater loses, so the door gets a
reed switch. Branch `greenhouse-door` (271b1e1), pushed, not merged.

- **Board** (`deploy/esphome/greenhouse-door.yaml`): an Elegoo ESP32 dev board with the reed
  switch and a DS18B20 on one board, so both readings share a clock. That gives the build log its
  number: seconds for the switch to notice an open door, against minutes for the temperature.
  Validated with `esphome config` on the 2025.12.7 pin; keys generated into the ignored
  `secrets.yaml`.
- **No alert logic on the board**, same as kennel-box. The alert is an HA automation in the
  README, because it has to fire within seconds and the brain watchers run on a schedule.
- **The working tree is on `greenhouse-door`** so the morning flash finds the file. Switching back
  to main before the merge hides it.

**Overlap to decide:** the build list includes a Pi Zero with a 2.13" e-paper "state of the day"
display, and the Kindle board (2026-09-26) already shows the queue and the home's state on e-ink.

**Next concrete action:** after the test night, pull the door and temperature history from HA
within 10 days (the recorder purges raw states at 10) and compute the number.

[non-production] Morning: flash, wire and mount the board, add it to HA, paste the alert
automation. First cold night with the heater on: the 10-minute door test.

---

## 2026-09-26 - the board: the operator's to-dos and the home's state on a Kindle by the door

The queue of jobs that need the operator had grown to 71 open rows, 54 of them over a week
old, and none of it was visible without asking for it. The board makes it ambient: one e-ink
page, always on, that shows what needs a person, split by the kind of attention it takes.

- **Renderer** (`brain/board.py`). Four columns: HANDS and SCREEN come from the operator's
  queue file (read through `BOARD_QUEUE`, default a symlink under the ignored `data/`), split
  by the slot the row names, with physical keywords as the fallback. HOME is Hestia's own:
  box watch, puppy watch, garden watch, due assets and reminders, each source failing alone.
  MEMORY is the note-taker inbox and appears only while it holds proposals. Rows with a Done
  date and rows that say when they start ("on or after", "Late November") stay off. A small
  character carries the mood of the most urgent Home item; the art is a placeholder. No model
  anywhere, the same rule as every watcher. `GET /board.png` serves it on the tailnet.
- **The Kindle** is a jailbroken Paperwhite 1 on FW 5.6.1.1, 758x1024 at 212 DPI. USBNetwork
  went on through the MR package installer after "Update Your Kindle" stayed greyed out, with
  SSH over WiFi on its own passwordless key: the operator's personal key sits behind the
  desktop keyring's passphrase prompt, which a service can never answer.
- **Push and taps** (`brain/board_push.py`, `hestia-board-push.service`). The brain binds to
  the tailnet and the Kindle is on the LAN, so the Kindle never calls in: this box holds an SSH
  stream of the touch panel and sends each frame down the same multiplexed connection, drawn
  with FBInk. Each push stops the stock Kindle UI (its status bar drew over the board) and
  holds off the screensaver; a reboot restores both and the next push reclaims the panel.
  Redraw every 5 minutes, partial refresh, one clean flash per hour. Taps are mapped from
  three calibration taps on the real panel. One tap selects and says what a second will do;
  a second tap within a minute moves a queue row to Shipped or logs a service on a due asset.
  Watch alerts only explain themselves. Memory proposals get Keep and Discard buttons.
- Used for real on the first night: two finished rows closed from the board, and the whole
  memory inbox (13 proposals) answered, which collapsed the column.
- 20 new tests; the full suite is 571 passing.
- Carried from 2026-09-24, never written up: the box watch's week-one band widened to 77-90F
  to match where the Govee actually sits, and the litter (seven pups, 2026-09-23) arms both
  kennel watchers.

In flight: nothing half-built. The service runs and reconnects on its own.

Next concrete action: let a queue row name the record that finishes it, so an NFC scan that
logs the job also closes the row. The catch-cup check was logged at the stake and then had
to be closed again by hand on the board.

- `[non-production]` Confirm the queue triage (pre-sort in the operator's notes).
- `[non-production]` DHCP reservation for the Kindle on the router.
- `[non-production]` KUAL, USBNetwork, enable at boot, now that key login is proven.
- `[non-production]` Give the Kindle a spot on USB power: the screensaver is held off, so
  battery alone will not last.
- `[non-production]` Pick a direction for the board's character, to replace the placeholder.

---

## 2026-09-21 - the whelping box gets a thermometer that answers to the litter's age

Lily is inside her window (due 2026-09-25) and the box is built: pad on its own thermostat at
85 under two thirds of the floor, the heat lamp hung outside the box, the last third unheated
so the pups and Lily can move off the heat. Until today the only record of what the box
should read was memory from the last litter.

- **Kennel box** (`deploy/esphome/`). A Heltec WiFi LoRa 32 V3 by the box listens for the
  Govee H5075 inside it over Bluetooth and decodes the broadcasts itself, so its OLED shows
  the box even when HA is down and no Govee app or cloud is involved. The decode was checked
  against a live packet before it was written. Ten minutes of silence blanks the numbers
  instead of leaving a stale one standing.
- **Version skew, found the hard way.** Built on ESPHome 2026.9, HA 2025.12 registered one
  entity out of four: the newer firmware no longer sends the `object_id` that HA 2025.12
  builds unique IDs from, so every sensor arrived as `<mac>-sensor-` and HA kept the first.
  ESPHome is now pinned to 2025.12.7 and the README says to move the pin with HA. All four
  sensors are in HA with real IDs.
- **Box watch** (`brain/box_watch.py`, `hestia-box-watch.timer`, every 2 min). Reads the box
  temperature from HA and the litter's age from its whelp date in records, and compares them
  to the week's band: 82-93F week one, 75-88 weeks two and three, 68-83 weeks four and five.
  Too hot or too cold for five minutes pushes and repeats every half hour, a silent sensor
  pushes on sight, and recovery is announced once. The plan was to copy the whelp date into an
  HA helper, and that was dropped: the copy would have synced twice a day, which leaves the
  first hours after a whelp on the wrong answer. It is silent between litters and does not
  touch HA when there is no litter. 10 tests; the full suite passes; a live read of the real
  sensor parses (72.3F, which is correctly "cold" for a day-0 box with the lamp off); a test
  push reached the phone.
- **Whelping notes** now carry the box temperatures as house practice, week one from the last
  litter and later weeks marked as general guidance until this litter confirms them. The
  knowledge file is injected on every whelping turn, so the addition was checked against the
  prompt budget; it still clears with about 9KB to spare.

In flight: nothing half-built. The watch arms itself when the first pup is logged.

Next concrete action: none for the build. When Lily whelps, log the first pup on `/whelp`
right away, because that row is what arms the box watch.

- `[non-production]` When Lily whelps, log the first pup on `/whelp` straight away.
- `[non-production]` Replace the heat lamp clamp with a chain from a joist hook or a weighted
  stand, plus a separate safety cable.
- Open, not started: switching the lamp off automatically needs a locally controlled plug.
  Govee plugs are cloud-only, so that is a purchase decision first.

---

## 2026-09-19 - the kennel gets a watcher, a board, and a number that cannot hide in prose

A question that should have been a lookup came back as an error. "When did Lily's pregnancy
start" assembled to 31718 bytes against a 31488-byte ceiling and answered with the
shorten-your-request message instead of the due date, while a longer phrasing of the same
question worked. The cause was not memory or records: `whelping` was the only skill without a
`tools:` allow-list, so every breeding question shipped all eleven tool schemas, 16KB, over
half the budget. Longer phrasings only passed because a word like "record" happened to trip the
records intent regex and scope it down. Scoping the skill took the same question to 21429
bytes. Another phrasing was passing at 30550, about 900 bytes from the same failure, so this
was not one broken question but a whole domain running with no headroom.

Pregnancy is confirmed in the records now, and confirmed as what it actually is: the operator
never took her to a vet, he could see it and can now feel the puppies. Logged as a health event
with `vet_confirmed: false`, because a record that quietly implies a vet saw her is worse than
no record.

`puppy_watch.py` is the third deterministic watcher, after garden and pest. It runs 09:00 and
20:00 while a litter is under three weeks old and pushes only when something needs a person:
lost weight, no gain in two days, still under birth weight after day 3, down 10% from the pup's
own peak, a pup never weighed, or a litter on the books with no pups logged against it. Silent
otherwise, which is what let it be installed and proven a week before the whelp instead of
written the night of.

The watcher needed a number to read, and that was the real missing half. Pup weights were
routed to a free-text health event, which a person can read and no watcher can. `records` gains
a `weigh` action storing grams the way `harvest` already does; older free-text weights are
parsed as a fallback and the birth weight is day 0, so an existing litter is not invisible to
the curve. Two bugs surfaced in the wiring, both of which would have cost weights on the night
it mattered: a birth written with a microsecond timestamp string-sorted after a same-day
weighing, and the watcher looked for the birth row in the day-collapsed series, so a pup weighed
on the day it was born silently lost its day-0 baseline.

`/whelp` is a capture board, and it exists for the same reason `nfc.py` does. At 3am every name
in this house is one the model has never heard, which is exactly the condition that produced a
confident "logged" over an empty table on 2026-09-01. The litter is a row of coloured collar
chips with a weight box on each, plus a birth form that takes a collar colour, a birth weight
and a sex. The colour is the pup's name until someone picks a real one. Identification is the
collar, not a tag: an NFC disc on a six-ounce neonate was considered and rejected, since the
collar already disambiguates and a 25mm tag is a quarter of the circumference of that neck.

Also fixed from the field: the weekly photo button did nothing when tapped on a phone. A styled
`input[type=file]` on iOS draws only a small native control inside whatever box the CSS makes,
so a full-width dark box is mostly dead pixels. The label is the tap target now, `required` is
gone from a clipped input where a validation error cannot be focused or shown, and there is a
library fallback that drops `capture`, which is the attribute Safari silently ignores when
camera permission for the site has been denied.

A weedeater took the top off one stake. Everything from the tag down survived and still scans,
because the tag sits in a recess under a cap rather than on the surface. That pocket is there to
keep water off an aluminium antenna and it turned out to also survive a trimmer. A surface
sticker would have died silently, and a tag that no longer reads looks exactly like a stake
nobody has walked out to yet.

The VPN kill-switch container had been reporting unhealthy for 93 days and nobody had read it
as anything but a stale healthcheck. It was not. Gluetun's DNS-over-TLS to Cloudflare was being
reset by the Proton exit, and the queries that failed were tracker announces, so qBittorrent
was intermittently unable to resolve its trackers. `DOT=off` now puts DNS in plaintext inside
the tunnel, which is the same privacy posture with one fewer handshake to be refused.

The worse problem was underneath. The healthcheck dialled `cloudflare.com:443` and
`github.com:443` by name, so a DNS hiccup read as a dead tunnel, and qBittorrent has
`depends_on: condition: service_healthy`. Gluetun had never once reported healthy, so **any
reboot of the relay would have left qBittorrent permanently down**, which the first `compose up`
demonstrated by refusing to start it. The healthcheck now dials raw IPs. Failing streak went
from 1,611,627 to 0, and the kill-switch verified intact on both sides of the change.

This is `stale_sensors` again, in the rack rather than the garden: a reading that is confidently
wrong is worse than one that is missing, and a status that has said the same thing for three
months is not a status. The tunnel was fine the whole time, which is exactly why nobody looked.

### In flight

- Lily is day 57. The window is 2026-09-20 to 09-30, due around the 25th. Twice-daily temps
  are the operator's, the watcher handles the weights once pups exist.
- Grant funding is closed as a channel. NLnet declined after roughly seven months, FUTO never
  replied in 78 days on a no-deadline track whose stated process is "email us and we guide
  you", and the hackathon did not place. The canonical ledger records all three.
- The commercial direction is an on-premises property ledger sold through custom-install
  integrators, not a voice assistant and not a control system. It does not actuate, which keeps
  liability near zero and keeps it out of the driver business. Two positioning corrections
  landed: Nines already ships a self-hosted container, so "nobody is on-prem" is wrong, though
  their own docs say the self-hosted build loses the cloud-dependent features. And OvrC is
  owned by Control4's parent, so device-health monitoring is already bundled for those dealers.
  The defensible line is narrower and true: device-up monitoring is not semantic-truth
  monitoring. OvrC says the device is online. It cannot say the device is online and lying.
- AGPL and the commercial fork are unresolved. Public auditability is claimed as a
  differentiator, and a closed fork would remove it. Unblocking that is cheap only until the
  first outside pull request is merged.
- Three things found in the relay's compose file and deliberately not touched at the time: a
  plaintext WireGuard private key inline rather than in an env file, two literal `/path/to/...`
  placeholder volume paths that now hold three months of real qBittorrent config, and the fact
  that gluetun's healthcheck is now a single point of failure for qBittorrent ever starting.
  None are urgent, all are mine to do, none belong in the operator's queue.
- Multilingual is understood and deliberately not scheduled. Whisper and the resident model
  already handle other languages; the harness does not. Skill routing matches whole English
  trigger words, so a non-English request scopes to nothing and the model sees every tool at
  once. It is a trigger vocabulary per language plus a voice per language, not a translation
  pass.

### Next concrete action

Add a contribution policy or CLA to the repo. It is an hour, and it is the only item on this
list whose cost rises permanently the moment someone else's code is merged, which matters now
that the forum post is drawing stars.

Then, in order: the Peach stake reprint, since it stands in mown grass because that guild has
no bed cut yet `[non-production]`; four emails to shoreline integrators on a Tuesday or
Wednesday morning, asking about their gaps rather than pitching `[non-production]`; and a
one-page call sheet to go with them. The camera and ledger work waits on what those
conversations say. Nothing about the property ledger gets built before an integrator has said
out loud what breaks in their week.

### Non-production, queued

- `[non-production]` Reprint the Peach stake post and move the tag across, then re-site it out
  of the trimmer path. Properly means cutting the peach bed.
- `[non-production]` Bookmark `/whelp` to the phone home screen, then delete the handoff file,
  which carries the live token.
- `[non-production]` Retest the weekly photo button at a stake, and report whether the camera
  button worked or whether the library fallback was needed. Those are different diagnoses.
- `[non-production]` Reply in the HA forum thread to the multilingual question.
- `[non-production]` Four emails to Tier 1 shoreline integrators, Tuesday or Wednesday morning.
- `[non-production]` One integrator call or showroom visit. This is the n=1 on the whole
  commercial direction.

## 2026-09-17 - the soil sensors get a check that notices when they stop telling the truth

A blog-post data pull went looking for a pre-drip contrast week and found six days of frozen
readings instead. June 2 to 7, every bed reported exactly one value per day, unchanging, with
Artichoke and Potatoes sitting at a literal 0.0% through an 81-87F dry stretch. Home Assistant
had carried the last value forward while the Ecowitt gateway was down, and the result looked
exactly like healthy, steady soil. The chart would have been a false claim.

The same pull showed the Hot Peppers sensor stopped on 2026-08-15 and had been dead for a
month. That one was invisible for a different reason: `soil_beds()` skips anything it cannot
parse, so the count quietly went from six to five and the briefing kept saying every bed was
fine. Two failure modes, both silent, both shaped like good news.

So `garden_watch.stale_sensors()` now runs first, ahead of every other garden alert, because
whether to water is only as good as the readings it was decided from. It flags four things: a
sensor not reporting, a sensor reading 0% (a fault, never dry soil), a sensor unchanged for
`SOIL_FLAT_HOURS`, and a battery at or under `SOIL_BATT_LOW`. Battery entities carry no bed in
their names, so the channel number is what ties a voltage to a bed.

All sensors flat at once is reported as one gateway fault rather than six probe faults, and
that line says explicitly that nothing should act on carried-forward readings. That wording is
deliberate: the plan is to let these numbers drive B-hyve zone 4, and a frozen value is worse
than a missing one because it is confidently wrong. A history read that fails is never treated
as evidence a value did not move.

The briefing also stops saying "all 5 beds fine" when there are six. It says reporting beds.

Live on the estate the moment it shipped: Hot Peppers not reporting, Tomatoes battery at 1.3V.
Both will ride tomorrow's 07:10 push.

### In flight

- Rain readings are still write-only. `rain_totals` exists; the almanac, the journal and
  `snapshot()` do not read it yet. Unchanged from yesterday and still the next build.
- Staleness is reported but does not yet gate anything, because nothing automated acts on
  moisture yet. When zone 4 is driven by these readings, the same check has to sit in front of
  the valve, not just in the morning push.
- Watering run history still lives only 10 days. B-hyve publishes the last run per zone as a
  timestamp entity with no long-term statistics, so every run older than the recorder purge is
  gone. The NFC stakes are the fix, and the tag run is not finished.

### Next concrete action

Unchanged: surface rain in the almanac and the nightly journal. Then the zone-4 gate, which is
the reason the staleness check was built rather than a nicety.

### Non-production, queued

- `[non-production]` Hot Peppers sensor (channel 7), dead since 2026-08-15. Likely battery.
  Tomatoes (channel 6) at 1.3V, worth doing on the same trip.
- `[non-production]` Decide whether to raise recorder retention for the six soil entities
  only, so next season's raw data outlives the 10-day purge. HA config change, not taken.

---

## 2026-09-16 - the stakes get into the ground, and the cup earns its place as an instrument

The catch cup's internal graduation rings were printing as spaghetti across the bore and out
onto the outside wall. They are gone. The inside is a plain cylinder now and the depth is read
by plunging a ruler to the floor, which is what the operator was going to do anyway. The mesh
went from 1.27MB to 123KB, which is a fair measure of how much of that model was ring geometry
hanging over open air.

Then the tags would not write, and the reason turned out to be worth more than the fix.

The stake URLs had been generated without a scheme, so every one of them read
`host:8730/nfc?...`. A URI record with no scheme is not a link: the tag reads back perfectly
and then nothing opens. Regenerated with `http://`, and pointed at the tailnet hostname rather
than the tailnet IP, because a tag gets write-protected and an address change would brick all
eighteen at once with no way to rewrite them.

That still failed to write. An NTAG213 reports 180 bytes of user memory, and the tool duly
said the tag was writable with space to spare, but the NDEF container and record header eat
into that and the spelled-out URL was 157 bytes at its longest. Measured on the real tags by
writing until it stopped: **137 bytes goes on, 141 does not.** The datasheet number was the
wrong number to design against, which is the same lesson the cup itself exists to teach.

So the tag now carries a position slug and nothing else, and the brain resolves it. `/nfc`
accepts `p=<slug>`, looks it up in the positions file, and fills in subject, source and
sprinkler server-side. 105 bytes at the longest, 32 to spare. An unknown slug is a 404 that
names the slug and logs nothing: never a default, never a near match, because a run written
against the wrong plant is worse than a run that refuses to be written. `make_tags.py` now
refuses to emit anything over the cap, so that failure happens at a terminal instead of
outdoors with the tag already in the stake. The spelled-out form still works, which matters
because eight asset tags are already written and write-protected.

The first real tap exposed a naming problem that would have quietly split the garden's
history. The eighteen stake names mostly did not match the place entities that already hold
records. Tapping the Blueberry stake would have created a second `Blueberry` beside
`Blueberry Guild`, and from then on that bed's water would live on one entity and its harvests
and photos on another, which the almanac cannot join. Five aliases now point the stake names
at the established entities: Strawberries, Blueberry, Peach, Plum and Pond. Peach and Plum
both resolve to `Peach/Plum Guild`, which is deliberate and means their water combines.

Then the rain came, and the cup turned out to have a second job nothing else here can do.

Two cups set out in the open both read 1.75 in at 13:52, against 1.57 in at the nearest
official gauge through 13:35, in rain that was still falling. A printed cup and an ASOS station
fifteen miles away agreeing inside about 11% is the cup validated as an instrument. It also
surfaced a gap nobody had noticed: **the house has no rain sensor at all.** The Ecowitt
gateway carries soil moisture only. These cups are the only rainfall numbers the property
owns, and eighteen of them is eighteen gauges, which makes the spread between positions a
microclimate reading nothing else here can produce. Today both read the same, which is what a
broad frontal system should do. The interesting readings are the summer convective ones.

The brain could not log any of that, so it can now. `rain` is its own event kind, not a
watering run with a rain source. A run is something that was done, timed, with a depth derived
from a rate sheet; rain is something that happened and the depth is the only fact in the row.
Folding them together would inflate every bed's run count and put a measured number in the
same column as an estimated one, which is the exact confusion the cup was built to end.
`basis` is always `measured`, because there is no other way to get the number. Two guards a
ruler cannot provide: a reading at the brim comes back flagged as a floor rather than a total,
since a full cup and a cup that overflowed twice look identical, and anything past the cup's
50mm is refused as a wrong unit or a mid-storm emptying that should be two readings.

The season's first two rain rows are measured depths. Everything else in the water table is a
spec-sheet estimate, which is the right way round for that table to start.

One test watering, logged during the first tag tap to prove the path, was deleted before the
nightly journal could narrate a run that never happened.

Separately and read-only: surveyed the Plex hubs on the free tier. Home serves three populated
rows and two of them are Recently Added, and the reason is not too many rows switched on but
that Home has nothing else to show. Pinning a collection to Home is the Plex Pass gate, so on
the free tier the only levers are trimming library tabs and reordering pins. Operator decided
to leave the hubs alone and browse elsewhere instead. Nothing was changed on the media server.

### In flight

- Thirteen of the eighteen stake positions still have no place entity and will each create one
  on first tap, with the "created it new" warning. That is correct behaviour, but the warning
  needs reading rather than swiping past: a name that was expected to exist means another
  alias is wanted.
- Rain readings are write-only in practice. `rain_totals` exists, but nothing surfaces it yet:
  not the almanac, not the nightly journal, not `snapshot()`.
- Sprinkler application rates are still spec, not measured. The cup can settle that but the
  attended run has not happened `[non-production]`.
- A local HTML library browser served from `clients/`, with the brain proxying Plex so the
  token never reaches the browser and a deep link handing off to the Plex app. Specified this
  session, not started. Home Assistant has no Plex integration configured, which is the
  separate path for playing to a device.

### Next concrete action

Surface rain where it will actually be seen. `rain_totals` is written and tested but invisible,
and a measurement nobody reads is not yet an instrument. The almanac already puts yield against
water per bed; rain belongs beside them as its own column, clearly separate from applied water
rather than summed into it. The nightly journal should mention a day that had a reading. Both
are deterministic reads of rows that already exist, no model involvement.

Then: the eighteen-position spread is the payoff, so the second and third storms matter more
than the first. Nothing to build for that, only readings to take.

### Non-production, queued

- `[non-production]` Reprint the catch cup now the inside is smooth, and check a ruler reads
  the wet line cleanly.
- `[non-production]` Write the remaining NFC tags and get the last two stakes into the ground.
- `[non-production]` Delete the stake URL file off the phone once the tags are written. It
  carries the live NFC token in plain text, once per line.
- `[non-production]` Soil moisture channel 7 reads `unavailable` and channel 6 is at 1.3V.
  Channel 7 was blind through the whole storm, so that bed has no wet-up reading.
- `[non-production]` Attended catch-cup check on a zone-3 sprinkler position, to replace the
  rate-sheet depth with a measured one.

---

## 2026-09-11 - session wrap: irrigation went from a BLE experiment to a capture path

Three days of work on one thread. Orbit forces their cloud servers to drive a manifold
sitting in this yard, so the point was to take it back locally and, having taken it back,
make water leave a trace the way rain, heat and yield already do.

Shipped: manual-mode commands built from zone and duration instead of hardcoded frames, so
a run can outlast one byte. Watering as a record, attached to a place rather than a valve,
because zone 3 feeds a sprinkler carried to eighteen different spots. NFC watering tags
carrying their own source and sprinkler, one prefilled field between a wet hand and a
logged run. A printed stake with the tag sealed inside, a catch cup so a position measures
what it received instead of trusting a rate sheet, and a generator that turns a positions
file into eighteen stakes and eighteen tag URLs. Applied water and rainfall in the almanac
next to the yield. A weekly photo offered at the tap, only when one is due.

The care throughout was in what does not get claimed. Depths are per place and never summed
across places. Volume is marked estimated until a cup reading replaces it. Beds with no
known rate log minutes and no depth. A sprinkler with no rate is refused rather than logged
with the rate quietly dropped.

Also fixed `hestiactl`, which could not reach the brain on the box it ships with, and
tightened two secret bundles that were group-readable.

[non-production] Open and queued: tomorrow's attended valve test for explicit stop and a run
over 127 seconds, the catch-cup calibration on the same trip, printing the stake set,
writing the eighteen tags, and checking the camera button opens a camera and not a library.

Next concrete action: the valve test. Explicit stop is the one failure that leaves water
running, so no valve control goes into the brain until it passes on hardware.


## 2026-09-11 - the tap asks for a photo, but only when one is due

The watering confirmation now offers a camera, and only when that place has not been
photographed in seven days. Whether one is due is a row lookup rather than anyone's
judgement, which is the same principle that keeps schedules out of the model: in a hot
spell the sprinkler runs four times a week, and four pictures a week of the same shrub is
a flipbook, not a record.

The offer comes after the run is already written, so declining it never costs the logged
watering. A place that has never been photographed is always asked.

Uploads go to a new `/nfc/photo` authorised by the NFC token rather than the ingest one.
A programmed stake is a credential in physical form, and it should be worth exactly one,
not two. The file-and-record path is shared with the Shortcut intake rather than copied,
so both routes file identically and a failed upload says so instead of looking filed.

Thirty-seven NFC tests, full suite passes. Not yet deployed: the brain needs a restart
before a tag will see any of this.


## 2026-09-11 - the stake measures what it claims

Added a catch cup that slides onto a tab above the name, so a position reports what it
actually received instead of what a rate sheet predicts. Collected depth equals applied
depth only while the cross-section never changes with height, so the sides are straight
and there is no funnel. Diameter sets how much water is caught, not what the depth reads.

45mm across, 50mm deep, about 80ml. One 15-minute Hi-Rise cycle collects 10.2mm, so four
cycles is 41mm and the cup carries a week of heavy watering plus rain before emptying.
Rings every 5mm, doubled every 10mm. Prints opening up with the mount as a vertical
through-slot, so nothing needs support. The tab sits above the text and doubles as a thumb
pad for pushing the stake in; `cup_mount = false` removes it.

This is the path off spec-derived numbers. Every watering becomes its own calibration, and
a measured reading flips the stored basis from spec to measured, which is already supported
end to end.

The cup and cap are identical for every position, so the generator renders each once rather
than eighteen times.

Decided against a photo prompt on every tap: in a hot spell the sprinkler runs four times a
week and that cadence is a flipbook, not a record. Weekly per position is the signal.


## 2026-09-11 - hestiactl can reach the estate again

`hestiactl health` had been pointing at localhost while the brain binds to a private
address, exactly as the unauthenticated-brain invariant requires, so a documented command
could not work here. It now reads the same private bundle the brain does, with the keys
added to the tracked example.

The remote host default was worse than missing: a placeholder `youruser@hl-relay` turns
"you have not configured this" into a confusing ssh failure, which is the same trap that
broke the backups. It is unset now, and the commands needing it say what to set and where.
The brain URL keeps its localhost default, which is correct for a single-box install and
wrong only where the brain binds elsewhere.

Two secret bundles were group and world readable where the other six were owner-only, one
of them the WireGuard config. Tightened to 600, and the directory to 700. Nothing outside
the operator's own account reads them, and the home directory was already 750, so this
closes a consistency gap rather than a live hole.

With the tooling working, checked the thing it exists to check: the qBittorrent
kill-switch is intact, VPN egress and host egress are different addresses. Gluetun has
been reporting unhealthy for three months while actually working, so its healthcheck is
the thing that is wrong, not the tunnel. Unresolved, noted here rather than fixed.

Also restarted the brain, which had been running since Sep 8 and so did not know about
watering tags. The eighteen tag URLs are generated and one was fetched against the live
service to confirm the form renders with the subject, source and sprinkler locked in.


## 2026-09-11 - stake pocket resized for the real tags

The first three stakes printed fine and the tag pocket was too small: the waterproof discs
are 30mm, not the 25mm a bare sticker runs. Pocket is now driven by measured tag diameter
and thickness rather than a single baked-in number, with the cap thickness separate so an
already-waterproof tag can sit flush with no cap at all.

Resizing the pocket pushed it up into the second line of text, so the head grew from 66mm
to 72mm and the pocket moved down. Clearance is now 3.4mm to the text and 11.7mm of wall
each side, with 2.6mm of floor under the tag. All eighteen re-rendered.

The operator saw slight lift from the plate and put it down to plate prep, which is
likely right. Noted in the runbook anyway that this part is long, thin and tapered, so the
tip is a small contact patch at the end of a lot of plastic and is the first thing to
peel. A brim is cheap insurance.

Print settings and tag choice are now written down in `hardware/README.md` rather than
living in one print's worth of memory.


## 2026-09-10 - water joins the almanac

The almanac grew a Water section, so applied water and rainfall sit on the same page as
yield. Rain is totalled over exactly the span the watering record covers, which is what
makes the two numbers comparable at all.

The care is in what does not get added up. Depth is per place: 0.4 inch on the peach and
0.4 inch on the strawberries is not 0.8 inch of anything, so depths are never summed
across places. Rain is added to each place instead, since it fell on all of them. Volume
is the only figure that totals, and it is marked estimated because it comes from the
sprinkler's rate sheet rather than a meter. Beds with no known rate are listed by minutes
rather than dropped, so a drip bed does not read as unwatered next to a sprinkler.

Rendered as one dense line per group rather than a bullet per place, for the same reason
the wildlife section was collapsed: the page is injected into the prompt and there are
eighteen places. Year over year now compares seasonal volume and rainfall.

Confirmed by the operator: the timer-fed nine are all zone 3, all eighteen positions are
Hi-Rise watered, and Pond is an area as well as a pond. The positions file needed no
change. Three stakes are on the printer.

Six new almanac tests, full suite passes.


## 2026-09-09 - eighteen positions, eighteen stakes

The paper journal gave up the position names, and there are eighteen, not eight. Nine fed
from the smart timer and moved by hand, nine straight off the far tap. Added
`hardware/make_tags.py`: it reads a positions file and emits a stake per position plus the
tag URL for each, so a name is typed once and becomes the embossed label, the tag subject
and the records entity together. All eighteen render in about seven seconds.

Names longer than one line split at the space that leaves the halves most even, with ties
going to the later space so the first line carries more. A name containing a `#` is URL
encoded, which matters more than it looks: unencoded it would truncate the tag URL at the
fragment and the scan would arrive with no source and no sprinkler, logging a run with
neither. Verified end to end through the live routes.

The URL file holds the NFC token on every line, so it is written owner-only, never printed,
and lives under the gitignored data directory along with the positions themselves.

Open and assumed, flagged rather than silently baked in: the timer-fed group is recorded as
zone 3, which leaves zones 1 and 2 unaccounted for, and every position is currently marked
as Hi-Rise watered. Anything actually watered by a hose at the base should lose its
sprinkler field so it logs minutes and claims no depth.


## 2026-09-09 - a watering tap, and a stake to put it on

Added `kind=watering` to the NFC path. A tag carries its own source and sprinkler, because
a stake in the ground never moves and those answers never change, so a scan lands on a form
with one prefilled field and a button. That matters more here than on any other tag:
watering gets done with wet hands, in a hurry, before coffee. The derived depth and volume
are shown back on the confirmation, so an estimate is visibly an estimate at the moment it
is made rather than a number discovered later in a report. A tag naming a sprinkler with no
known rate is refused rather than logged with the rate quietly dropped.

Added `hardware/nfc-stake.scad`, a parametric printed stake with the tag sealed in a pocket
under a cap instead of stuck to the surface. Surface stickers are what fail outdoors: the
antenna is aluminium on film, and once water gets under an edge it corrodes and the tag dies
silently. Prints flat, no supports, PETG or ASA because PLA will not last a season in the
sun. The name is both the embossed label and the event subject, so the two cannot drift.

Twenty-six NFC tests, full suite passes. Still waiting on the eight zone-3 position names
before any tag gets written. No brain tool, no Home Assistant entity, no schedule.


## 2026-09-09 - water becomes a record

Added watering to the records substrate. A run is logged against a place, not a valve,
because zone 3 feeds a sprinkler that stands in eight different spots and a zone number
is therefore not a location. The plumbing goes in a source field instead. Water and
harvest now share one entity, so the almanac can put applied water against yield without
a join.

Depth and volume are only recorded when an application rate is actually known, tagged
with the basis they came from so a manufacturer's figure never reads back as a
measurement. Drip and soaker beds log their minutes and claim no depth, the same refusal
harvest makes when it will not turn a count into a weight. Season totals report an
unmeasured count rather than dropping those runs or treating them as zero.

The Gardeners.com Hi-Rise sheet gives 1.5 to 1.7 inches per hour over a 16 to 18 foot
circle at 25 to 30 PSI. At the midpoints a 15-minute cycle is 0.4 inch and about 57
gallons, so a full eight-position rotation is roughly 450 gallons, and both sprinklers
together move about 900 gallons a pass. Those figures are spec-derived and stay marked as
such until the queued catch-cup test either confirms or replaces them. Worth noting: 1.6
inches per hour is faster than most soils absorb, so part of a 15-minute run may be
running off. The existing moisture channels can answer that without buying anything.

Fourteen focused tests, full suite passes. Still no brain tool, no Home Assistant entity,
no schedule. Next: the eight zone-3 position names, then the capture path for them.


## 2026-09-08 - a clean full minute, and control that is built instead of hardcoded

A 60-second run on another zone held on a single connection, reporting watering at every
ten-second checkpoint and idle after expiry, with no fallback stop needed. That answers
the connection-lifetime question raised by the previous run. Reported seconds remaining
does not count down, it echoes the requested duration, so it is not a progress signal.
The earlier early-idle reading is still unexplained and has appeared on one zone only.

Added a local control tool. Manual-mode commands are now built from a zone and a duration
instead of fixed frames, so runs longer than 127 seconds encode correctly, and the built
frames reproduce the two verified on hardware byte for byte. Stop turns out to be the same
command with a zero duration. Actuation refuses to proceed without an explicit
acknowledgement, starts only from a validated idle reading, watches the run throughout,
and sends a stop if it cannot confirm idle. Focused tests drive a fake manifold that
rejects any frame other than get-status or a manual-mode command for the requested zone.
The full suite passes.

Still unverified on hardware: explicit stop mid-run, and any duration above 127 seconds.
[non-production] Both need one attended run with water going, queued against the morning
watering round. No brain tool, Home Assistant entity, recurring schedule or cloud client
was added. Next: those two tests, then zone-to-bed mapping and irrigation events in records.


## 2026-09-08 - longer watering test exposes unresolved behavior

An authorized 60-second test initially returned a validated watering status with
60 seconds remaining. The operator confirmed physical actuation. A midpoint read
reported idle by approximately 30 seconds, so full-minute execution is not proven.
The BLE connection then dropped before the final read; fallback stop transmission
failed on that connection. A new read-only connection confirmed idle afterward.

No additional watering run was started. Next: reconcile physical duration with the
early idle response and investigate connection lifetime before more control tests.
The read-only tool and brain runtime were unchanged.


## 2026-09-08 - local timed watering cycle verified

Completed one operator-authorized 10-second BLE valve test. A validated status reply
first confirmed idle, then confirmed the requested zone watering with the supplied
duration, then confirmed idle after expiry. No fallback stop was needed or sent.
The command worked without the upstream clock/program setup sequence.

Updated the runbook with the narrow result and remaining validation. Explicit stop,
connection-loss behavior, and repeatability remain untested. No recurring watering
or general control integration was deployed. Next: validate explicit stop separately.


## 2026-09-08 - local B-hyve status verified

Added a standalone read-only BLE status tool. It sends only a session handshake and
a fixed status request, validates both response checksums and status fields, and
reports missing or unknown data explicitly. Live verification returned a validated
idle status without the upstream clock/program setup sequence.

The operator authorized the one-time credential lookup. That setup step is complete;
credentials remain private and the status tool makes no cloud requests. The matching
operator queue items are complete.

Nine focused discovery/protocol tests pass. Cryptography is a locked development
dependency for the synthetic protocol tests. No brain integration, recurring
polling, valve control, or schedule changes were deployed. Next: separately validate
short timed actuation, explicit stop, and automatic expiry before considering control.


## 2026-09-08 - BLE discovery working

Extended the discovery probe to include B-hyve names when advertisements omit
service UUIDs, and to report discovered service UUIDs. Name matches remain candidates,
not proof of a particular device type. All four focused tests pass.

Discovery and GATT inspection are working. Authenticated status decoding, firmware
compatibility, and valve control remain unverified. No application commands or
irrigation configuration changes were made.

Next: obtain a BLE key through an approved private path, then test a minimal status
query without the upstream setup sequence. [non-production] A one-time external
credential lookup needs an explicit decision under the local-only rule; queued at 15:00.


## 2026-09-08 - Bluetooth host access checked

Remote access is working after correcting the login identity. Hardware inventory
still exposes no Bluetooth controller on either checked host. The discovery probe
has not reached a device; protocol compatibility remains untested.

[non-production] Enable Bluetooth in firmware settings at 15:00 or the next
convenient reboot. The private queue replaces the resolved access question with
this physical step. Next: verify adapter visibility and run discovery.


## 2026-09-08 - B-hyve discovery probe prepared

Added a bounded BLE discovery probe and an operator runbook. The probe can inspect
advertisements and GATT characteristic availability without pairing or sending
application commands. Three focused tests pass. No valve control is deployed.

Upstream source review found that its high-level status method sets the clock and
disables programs during setup unless a configured program mask restores them.
The runbook records this behavior so discovery does not accidentally alter schedules.

Live discovery remains blocked on access to a Bluetooth-capable host. Firmware and
protocol compatibility are unverified. Next: run discovery on an accessible adapter,
then review authenticated status queries separately from setup and actuation.

[non-production] Operator input needed at 15:00 to identify an accessible Bluetooth
host for the probe; the private queue carries access details.


## 2026-09-08 - garden integration context review

Reviewed the existing garden integration without changing runtime behavior. The
tracked garden documentation describes six Ecowitt moisture channels exposed through
Home Assistant; the brain reads those states and garden-watch applies deterministic
weather and moisture rules. Garden records already support observations and harvests.

Historical measurement retention and its connection to recorded garden actions remain
unverified. The next concrete investigation is to check existing history coverage before
designing additional collection. No implementation or hardware rollout was performed.


## 2026-09-07 - NFC rollout verified and session wrapped

Operator wrote five maintenance tags and verified that every link opens the correct
asset page. This confirms tag routing; it does not claim service work was submitted.
All maintenance cadences are now confirmed, superseding the earlier open interval note.
The setup sheet includes the final schedules.

[non-production] Three outdoor-equipment tags remain. Operator plans to finish them
during the September 8 watering round; the existing queue item carries the details.
Gemma observation continues, with the tone review still September 14 at 15:00.
No additional build work was requested.


## 2026-09-07 - multiple fixed maintenance dates

Added multiple fixed dates per year to maintenance schedules. Each occurrence needs
its own service completion; overdue work carries forward, and schedule activation
does not invent past missed checks. Updated the private NFC sheet and closed the
remaining maintenance-cadence review in the operator queue. All 31 focused records,
maintenance API, and NFC tests passed.


## 2026-09-07 - seasonal maintenance and operator follow-through

Added fixed annual maintenance dates alongside elapsed-day intervals. Service completion
satisfies that year's check without shifting next year's date; overdue checks carry
across New Year. Briefing, records output, and dashboard show the schedule explicitly.
Regression coverage includes due-day boundaries, early completion, next-year recurrence,
and usage logs that must not clear maintenance. Full regression suite passed.
Brain restarted healthy on Gemma; the matching Glance template was deployed and restarted.

Operator confirmed improved chat reliability and the Voice PE DHCP reservation.
The Gemma trial continues with positive feedback on speed and accuracy. Authorized
note-taker backlog cleanup completed; approved memory was not changed.

[non-production] Finish writing and scanning the maintenance NFC tags using the prepared
one-sheet. The washing-machine interval remains unconfirmed. Gemma tone review remains
September 14 at 15:00. Personal schedules and setup materials remain private.


## 2026-09-07 — calendar tool, on the shopping-list pattern

**Hestia asked for a calendar; the roadmap had it queued since July.** Storage is Home Assistant's
Local Calendar integration (set up by the operator, one calendar, populated with birthdays, a
recurring trash day, a repair, and a weekly swim). The brain side is a new `calendar` tool that
follows `shopping` exactly: HA is the single source of truth, the tool relays, nothing phones home.

**What the tool does.** `show` with the user's range phrase ('today', 'this week', 'next week',
'this weekend', 'Saturday', 'September 14'), or nothing for the next 7 days; `add` with a title
and the user's date phrase verbatim. Date math lives in the tool: the reminder tool's parser is
now shared (`parse_when`) and grew weekday names ('Saturday at 10', 'next tuesday 2pm'), so a
phrase means the same day whether it becomes a reminder or an event. A phrase with no clock
time files an all-day event; a timed one defaults to an hour. Recurrence is HA's job (it owns
the `.ics`), and edits and deletions stay in the HA app: there is no delete service, and a
calendar the model could silently rewrite is worse than one it can only append to.

**Briefing.** A new calendar section lists today's events and a heads-up for tomorrow's, as
facts the model narrates. The recurring trash-day event is exactly the kind of row the
determinism invariant wants: a timer, not a memory.

**Wiring.** Tool registered (eleven now), `tool_contract` knows `add` is a mutation with a
recognized receipt, intent scoping in `hestia.py` advertises the tool on calendar words, and the
system prompt tells the model when it is a calendar entry versus a reminder. Calendars are
discovered from HA (`calendar.*`, cached 10 min) unless `HESTIA_CALENDAR_ENTITIES` pins them;
new events go on the first. Tests in `brain/tests/test_calendar.py`. Verified against HA
read-only (`show` returned the live events); `add` was verified against the stub only, since
there is no way to delete a test event from the brain side.

**Not built, on purpose.** Google/iCloud sync (phones home). Phone-native calendar sync is a
Radicale-on-hl-relay job for later if the HA app's calendar view is not enough.

**Also committed at wrap:** the harvest fix that had been sitting uncommitted since the 09-01
audit (compound weights like "2 lb 7 oz", tolerant spoken bed names, and the garden_bed rule
that a harvest turn ends in a tool call or a question, never a bare "logged"). Suite green with
it.

**Model note.** The brain is on the gemma4:12b trial drop-in. Operator's read after a night of
use: liking it, a bit of an overtalker and a touch too bubbly. Tone is a prompt.py job, not a
model swap; giving it a week of ordinary use before touching it.

**First real add, and one miss (same morning).** The operator's test event landed. Then "add
Take out the Recycling to the calendar for next Tuesday" got a clarifying question instead of
an event: the trace shows the model never called the tool, it decided "next Tuesday" was
ambiguous on its own (a good failure mode, but an unneeded one, the parser already read it).
Two fixes: the schema and prompt now say relative phrases are not ambiguous, call the tool and
let it report an unreadable phrase; and "next <weekday>" now means that day of next calendar
week (Monday-based, the same week the "next week" range uses), so said on a Monday it is eight
days out, not tomorrow. Replayed live: the recycling event filed for Tue Sep 15 in one tool call.

**Briefing confirmed.** The 7:10 briefing on 2026-09-07 carried the calendar section; operator's
words: "folded into the daily briefing very cleanly." Watch item: the weekly trash event spans
8am to 8pm, and if that reads as noise when spoken, the fix is the event's shape in HA, not
the brain.

**In flight / next:**
- `[non-production]` Read the Gemma tone question again after a week of use and decide whether
  to sand the persona lines in `brain/prompt.py`.
- Next build: nothing queued from this session. The roadmap's endorsed list is now fully
  shipped; candidates are semantic recall (the brain named its own keyword-recall gap) and the
  puppy-weight watcher ahead of the late-September litter.

---

## 2026-09-01 — harvest-log audit uncovers a silent tool-call miss; ships NFC capture as the fix

**Chat-logged harvests didn't match what the user actually said.** Asked to validate a morning
harvest-logging chat session against `hestia.db`: only 2 of 8 harvest messages had actually
called the `records` tool, despite the brain replying as if all of them logged. Root cause: an
unresolved bed name ("the squash bed" — never a real entity, actually one of the four numbered
raised beds, Bed 2) hits a chat-agent path with no loud-failure or clarifying-question
behavior — it fabricates a success reply instead of asking or erroring. The 5 lost harvests
were reconstructed from the log text and backfilled by hand (event ids 134–138); the carrots
entry was backdated to the date the user actually meant (2026-06-15).

**Shipped a parallel, no-LLM capture path (`GET /nfc`, `POST /nfc/log`) instead of patching the
chat agent's prompt.** A physical NFC tag encodes a bed/asset name; scanning opens a
locked-subject form that writes straight to `records_store` and confirms synchronously — no
model in the loop, so the failure class above is structurally impossible on this path. Three
kinds: `harvest`, `service` (resets `due_assets()`), `use` (a runtime metric with no due-date
implied, e.g. weedwhacker minutes). Token-gated (`NFC_TOKEN`, `secrets/nfc.env`). First real tag
(Bed 2) written and verified end-to-end: 5.1 lb winter buttercup squash logged via a physical
tap, no typing.

**Registered 7 assets** for the maintenance side: Weedwhacker and Ego Lawn Mower (no interval
set — usage-only / unknown schedule), Washing Machine and Furnace (30d / 365d, from the user's
own estimates), AC Living / AC Guest / AC Master (30d, assumed default for Midea U-Shape units,
not confirmed against the manual).

**Added `GET /maintenance/due` + a third Glance tile ("Maintenance due")**, deployed to
hl-relay. Same one-collector-many-consumers shape as `/status` and `/memory/inbox`. Backend
verified live (5 assets correctly showing as never-serviced); the tile's actual on-screen render
is unconfirmed — Glance loads widget content client-side, so a plain curl of the page never
shows tile text even for tiles known to work.

### In flight

- **NFC tags physically un-written.** `[non-production]` URLs generated for all 7 remaining
  assets; writing them into NFC Tools and testing each tap is on the operator.
- **Glance tile render, unverified.** `[non-production]` Needs a browser check, not a build
  step — the backend and deploy are both confirmed clean.
- **AC/washer/mower service intervals are assumptions, not confirmed numbers.** `[non-production]`
  30d defaulted for the three ACs and the washer; the mower has no interval at all ("not sure on
  maintenance schedule"). Needs the operator's own knowledge or the manuals, not a build
  decision.
- **Backlog from the session's own scoping conversation, not yet built:** a multi-subject
  `service` tag (one tap on the power washer logging house + pergola + vinyl fence at once), a
  greenhouse-roof asset/tag, a mulch-tool tag, and a genuinely different shape — a yearly,
  no-tap-to-scan calendar reminder for January seed-starting, which needs the `reminders` table
  to support recurrence (it's one-shot only today). Next concrete action: extend `/nfc/log`'s
  `service` kind to accept comma-separated subjects.
- **Fridge/pantry inventory + receipt logging + leftover capture** raised and explicitly parked
  as its own future project — not started, not scoped.

## 2026-08-29 — the Qwen3.8-27B trial survives a real OOM crash, and hestiactl gets a GPU toggle

**Minecraft needed the 5080's VRAM.** First attempt (pinning Prism Launcher's rendering to the
4060 Ti via GNOME's `switcherooctl`, a `.desktop` override) crashed Minecraft and was rolled
back. The fix that stuck: `hestiactl` gained a `gpu` target (`up`/`down`), stopping or starting
`hestia-brain` and `hestia-ollama` together. `down brain` alone was never enough to free VRAM,
since `OLLAMA_KEEP_ALIVE=-1` keeps the model resident until Ollama itself stops. Committed and
pushed (`61f1f61`).

**The Qwen3.8-27B resident-brain trial hit a real production crash.** Same day it started, the
UD-IQ4_XS quant (about 15.5GB resident, leaving only ~700MB headroom on the 16GB 5080) began
throwing genuine CUDA out-of-memory aborts mid-conversation, confirmed in `ollama`'s own log
(`ggml_cuda_pool_vmm::alloc`, `runtime OOM detected`), not a hang. Reverted to `qwen3:14b` to
restore service.

**Side effect worth knowing:** the `num_ctx=32768` fix that made the trial possible at all
(`93b20e9`, already committed) applies to every resident model, not only the trial one.
`qwen3:14b`'s own footprint grew from about 10GB to about 14.5GB, so the 5080's normal headroom
is now roughly 1.8GB, not the ~6GB earlier notes describe.

**Round two, same day: the smaller `Q3_K_XL` quant plus a halved context window.** Pulling
`Q3_K_XL` (13.1GB weights vs UD-IQ4_XS's 14.3GB) hit a real upstream Ollama bug: registration
fails with a bare "file does not exist" right after the download completes clean
([ollama/ollama#15447](https://github.com/ollama/ollama/issues/15447)). Worked around it by
hand-building the Ollama manifest from the already-downloaded, hash-verified blobs, no re-pull
needed. Result: the smaller quant alone barely moved headroom (about 756MB free, roughly the same
as before), but halving `HESTIA_NUM_CTX` (32768 to 16384) on top brought it to about 1052MB free.
Confirms the architecture's near-fixed-size KV state again: neither the weight quant nor the
context length is the dominant VRAM lever the original trial notes assumed.

Live now on `Q3_K_XL` + 16384 context (`~/.config/systemd/user/hestia-brain.service`, not the
tracked template, this stays a personal live-unit trial). The unit has run continuously since
2026-08-28 07:27 with no restarts and no OOM errors logged, including through a real stretch of
ordinary use that afternoon and evening (media recommendations, movie downloads via the `media`
tool). That is a genuinely good sign. As of this entry, `qwen3:14b` happens to be the model
actually resident in VRAM (likely separate manual testing, unrelated to the brain unit, which
never restarted), so the next real request through the brain will pay a fresh cold-start reload
of `Q3_K_XL`.

### In flight

- **`Q3_K_XL` + halved-context Qwen3.8-27B, soak-testing.** `[non-production]` Watching whether
  roughly 1GB of headroom holds up over the following days is on the operator, not a build task.
  Revert path if it OOMs again: set `HESTIA_MODEL=qwen3:14b` in the live unit, drop the
  `HESTIA_NUM_CTX` override, `daemon-reload` + restart `hestia-ollama` and `hestia-brain`.
- **Multi-GPU tensor split, untested.** The 4060 Ti sits mostly idle (about 4GB used for voice,
  about 12GB free) while `hestia-ollama` is pinned to the 5080 only via `CUDA_VISIBLE_DEVICES`.
  Letting Ollama see both GPUs would tensor-split the model across roughly 28GB combined, likely
  solving the headroom problem outright at the cost of some cross-GPU latency. Next concrete
  action, not yet started.
- **Semantic memory recall moved up in priority**, not from the original design doc but from live
  use: the resident brain named its own keyword-only recall as a real gap unprompted, independently
  confirming what `MEMORY-DESIGN.md`'s vector-recall "later" item already planned.

**Small find, not a big deal:** a Plex library listing (71 movies) surfaced one mis-tagged entry,
"The Lord of the Rings: The Two Towers - Extended Edition - Audio Commentary by the Cast" is filed
as its own movie, and the actual film isn't in the library under its normal name. `[non-production]`

## 2026-08-24 — Eyes gets an OCR lane, and a maintenance clock that anything could reset

**Where this started.** Looking for notes on "giving Hestia eyes" in the context of photo-logging
friction. They existed and were three days old: `brain/EYES_PLAN.md`, the NFC-assisted field
capture section. The gap on re-reading was that **OCR was never actually in the plan**. The only
line touching it said a scale or label "can be read when visible", with the read assumed to fall
out of the VL judge, no accuracy expectation, no test, and no way to find out when it was wrong.

**The OCR lane, now specified.** It is a tier of its own, and it returns digits plus unit plus
confidence, or `unreadable`. Never an estimate. A quantity may only come from pixels of a display
or a printed label, because a pile of tomatoes does not imply three pounds. Printed labels are
ordinary OCR on CPU, so the Ti VRAM budget is untouched. Seven-segment scale displays are written
down as a genuinely separate and harder problem rather than assumed to work, to be vetted against
photos of the actual scales before an engine is picked.

The part that makes the whole capture cheap is not vision at all: the NFC tag gives the bed, and
**the bed's `plantings` attr gives the crop shortlist**. The classifier is never asked what plant
this is over all of botany, only which of the two or three things actually planted there. A
confident answer from outside that list becomes a flag rather than a result.

**Trust is earned per surface** (superseded later the same day, see "Reversed the commit gate"
below; kept because the reasoning is why the reversal happened). Log the harvest by hand as usual, let Eyes read the same photo,
and reconcile rather than insert: match on the capture batch ID or on (bed, crop) in a short
window, count agreements, and keep disagreements as labelled failures with the display crop
attached. Duplicate harvest rows would poison the season totals and the year-over-year deltas,
which is worse than a bad read. Same posture as the note-taker's inbox, and it means the decision
to trust a read is a number rather than a feeling.

**The bug that was already live.** `due_assets()` found an asset's last logged event **of any
kind** and compared its age to `interval_days`. No filter on kind. The path was reachable in
shipped code rather than only by future use-taps: the photo intake's `asset` domain files a `photo`
event against the asset itself, so photographing the mower would have marked it maintained and
dropped it out of the morning briefing silently. Checked the live DB afterwards: no asset carries
`interval_days` yet, so nothing was actually lost, and the fix lands before the first one does.
Fixed today with an allowlist (`chore`, `service`), deliberately not a denylist, because
the failure directions are not symmetric. An unlisted kind leaves an asset visibly due, which is
annoying. A kind wrongly counted as service makes it disappear and never come back. The module
docstring had described the correct behaviour all along; the query never implemented it.
Regression test proves it: it fails against the old query, passes against the new one. Full suite
green, 209 tests.

### In flight

- **Accumulator and reset tags**, written into the spec and explicitly not decided. One tag per
  action rather than one per object: the washer's lid counts loads, the filter door records the
  drain and zeroes the count. Nothing needs disambiguating because the meaning was chosen by which
  tag got touched. The washing-machine filter at roughly 20 washes is the motivating case, and the
  reason it was never tracked is that there was no counter to hang it on.
- **Usage may add urgency, never remove it.** Taps undercount, because a forgotten tap leaves no
  trace and nothing corrects it. So a use threshold can only be a floor ORed with the existing
  calendar ceiling: 20 uses or 56 days, whichever trips first. Sequenced after the decision above,
  and it is records-and-briefing work with no model in it.
- **A connected scale would bypass OCR entirely.** Prefer a number to a picture of a number. Worth
  knowing which scales in the house already talk before any investment in the seven-segment read.
- **Wildlife into the almanac** is the shortest unbuilt path in the lane. `sighting` events, the
  wildlife skill's routing, and the almanac's wildlife section all already exist; only the capture
  step is missing. The gain is the species you cannot name out loud, plus photo evidence attached
  to a first-of-season date that year-over-year comparisons will lean on.

**Reversed the commit gate, same day.** The spec had field capture ending in a batch review:
nothing enters records until a human approves the rows. Checked the note-taker's inbox, which is
the identical propose-then-promote mechanism running since mid-June: **29 pending against 4
promoted, oldest 71 days**. A gate that depends on coming back later is a gate that stays shut, and
the calibration lane was worse still, asking for the harvest to be logged by hand *and* the machine
read reviewed against it. The asymmetry that settles it: a wrong weight is visible and editable
forever, an unlogged harvest never existed. So capture writes immediately flagged `unverified`, and
the 7:10 briefing (an existing habit, already read) is where corrections happen by reply.
Calibration then costs nothing, because every correction is a labelled failure captured at a moment
the human was already looking. Invariant #4 holds: entities still gate on a confirm because they
are expensive to retrofit, events do not because they are cheap and correctable.

**Flag expiry specced in the same pass**, because the briefing is now load-bearing and could
become the next unread inbox. Two briefings then the flag clears for good, the row keeps its number
either way, and the list is capped with the remainder counted so a heavy harvest morning cannot
produce a wall. It is a predicate rather than a process: an `unverified_until` stamp in the event
attrs, so there is no sweep job that can fail silently. The nastier catch it also closes is that
free calibration depends on reading silence as agreement, which is only true if somebody looked;
without engagement in the window a row is `unreviewed` and excluded from the rate, since a
believable wrong accuracy number is worse than no number.

### Next concrete action

Read `EYES_PLAN.md` end to end with the accumulator/reset context fresh and settle the one open
decision `[non-production]`. The prerequisite that would have made use-taps dangerous is already
cleared, so the build behind it is small: `interval_uses` ORed against `interval_days`, a
`COUNT(*)` since the last reset event, and a tap endpoint. Everything else in the lane is
downstream of choosing which objects get tagged first.

### Non-production, queued

- `[non-production]` Read the spec fresh and decide on accumulator/reset tags.
- `[non-production]` Check whether either house scale is Bluetooth or WiFi, which decides whether
  the seven-segment OCR work is worth doing at all.
- `[non-production]` Decide what happens to the 29 stale note-taker proposals. Recommendation is
  bulk discard rather than a review session: the oldest is 71 days, most are moot, and the fix
  was the mechanism, not the backlog.

---

## 2026-08-18 — Voice PE down two days: a stale pinned address, found by a person

**The outage.** The kitchen Voice PE satellite went silent for two days while every service
probe stayed green. Postmortem: Home Assistant on the relay had crashed on file-descriptor
exhaustion (`Errno 24`, fatal event-loop shutdown) and restarted; in the same window the
satellite took a new DHCP lease. HA's ESPHome entry stores a *pinned* host address, and HA
runs in a docker bridge network, so its mDNS view never learned the new one. HA retried the
dead address for two days while the device sat healthy on the LAN, port 6053 open. Brain,
Whisper, Piper and Ollama were fine the whole time — the break was purely HA → device. Fixed
by rewriting the pinned host in HA's storage (stop container, edit from a throwaway container
— the file is root-owned and the deploy user has no sudo — start). Satellite back to `idle`,
all entities available, verified through the HA API.

**The lesson was already named.** Fourth instance of the placeholder/pinned-address family:
the placeholder backup host, hestiactl's placeholder remote, the brain unit's bind
contradicting its own comment, and now this. The family's signature is that nothing crashes —
reality just drifts from what a config file claims. Two new observability layers, both built
on the existing watchdog patterns, now cover it:

*Critical-entity probe (off-site watchdog).* The dedi now also checks, over the tailnet, that
the HA API answers and that an allowlist of critical entities does not read
`unavailable`/`unknown`. An entity must read bad on two consecutive runs (~10 min) before it
counts, so routine HA restarts stay silent; one page per transition, same as the other probes.
An unreachable HA pages urgent once and mutes the entity checks, so one outage cannot page as
many. All four paths (up, down, recovery, HA-down) were tested live against the real house
before shipping. This probe alone would have paged on Sunday night.

*Weekly drift check (GPU box).* `hestia-drift.sh` + `hestia-drift.timer`: sweeps installed
units and hestiactl for unsubstituted placeholders, compares the brain's bind address against
what hestiactl probes, and compares the satellite's pinned host in HA against its live mDNS
address. Alerting is edge-triggered on the *set* of findings — one page when the set changes,
silence while it persists. Its first live run caught two real findings immediately: hestiactl
still on the placeholder remote (remote status/logs broken), and the brain binding the
tailnet address while hestiactl probes localhost — so `hestiactl status` shows red on a
healthy brain, training the operator to ignore red. Both still open at this writing.

**Still open.** A DHCP reservation for the satellite on the router (AdGuard's DHCP is off, so
the router owns leases — without a reservation the pinned address will drift again); the
fd-exhaustion root cause on the HA container (nofile limit, plus LIFX entries throwing setup
errors in the log); the end-to-end voice canary and the backup dead-man's switch remain
unbuilt. README's ops bullet now reflects the two new layers.

---

## 2026-08-17 — Tool-layer audit: eleven fixes, and an alert layer that had never once worked

A full audit of `brain/tools/` against the design invariants, then every finding fixed
test-first. Seventeen commits, and the suite went from 148 tests to 200. Work was split
across two agents on file-disjoint sets and merged without a conflict.

**Invariant 1 held cleanly.** Nothing in the tool layer hands scheduling, counting,
thresholding or date math to the model. Reminder parsing, shopping splits, harvest totals,
release selection and weather thresholds are all computed in code. The thesis is intact.

**The headline: NWS alerts have been dead since the day they were written.**
`api.weather.gov` accepts at most four decimal places and 301s anything longer. The
configured lat/lon carries seven, and httpx raises on an unfollowed redirect, so the call
failed every single time. The old code swallowed that and returned an empty list, which
rendered as a confident "No active National Weather Service alerts", in the tool and in the
7:10 briefing alike. The frost and freeze warning layer, the one safety-relevant readout in
the whole tool, had been reporting all-clear while never reaching the service. It only
became visible because the same session made outages announce themselves. Coordinates are
now rounded and both weather.gov calls follow redirects; verified end to end against the
live service, resolving zone CTZ012.

**The other fixes, by shape.**

*Failures that reported success.* Alerts as above. The `home` tool blamed a whole action
when only its confirmation read-back flaked, so the model would apologise for a light that
had in fact changed and might toggle it back. `media` hid a dead Lidarr behind a bare
`except: pass` and just omitted music from the download list.

*Failures that took down more than themselves.* `dispatch` caught only `TypeError`, so any
store or filesystem error from `memory`, `recipe` or `reminder` escaped as a bare HTTP 500
with no answer at all. One `[N/A]` column from `nvidia-smi` raised out of `snapshot()` and
cost the entire health readout plus a 500 on `/status`. An Ollama restart 500'd the client
because only `asyncio.TimeoutError` was guarded. All three now degrade to an answer.

*A real security hole.* The `search` tool's fetch took any model-supplied URL with
redirects followed and no host restriction, on a box that runs unauthenticated internal
services by design. An injected page could have steered the model into reading loopback,
LAN or tailnet endpoints and speaking the contents back. Fetch now resolves every address a
host maps to and refuses anything not globally routable, including Tailscale's `100.64/10`,
which Python's `is_global` would otherwise pass. Redirects are refused outright.

*Wrong answers.* "Tonight at 9" fired at 9 the next morning, a twelve-hour miss delivered
with a cheerful confirmation. Bare hours after "tonight" now read as PM across 4 to 11, with
an explicit am/pm always winning. ISO input with `Z` or an offset was stored in the wrong
timezone and then string-compared against naive rows; everything is naive local now.

*Unvalidated model input.* `records` accepted any `qty`, so a negative harvest could poison
permanent season totals, and silently dropped malformed `attrs` rather than refusing.
`shopping` filed "milk, milk" twice.

**Deploy correctness.** The tracked brain unit shipped `--host 127.0.0.1` beneath a comment
describing a Tailscale bind. Deployed verbatim it starts cleanly and cuts off the phone, HA,
hl-relay and the Voice PE, the same failure family as the placeholder backup host and as the
two `hestiactl` defects recorded on 2026-08-16. It now carries a placeholder that fails
loudly until substituted. README separately claimed the brain binds `0.0.0.0`, contradicting
invariant 3 and SECURITY.md in the same public repo.

**Invariant 5 got an honest exception.** The weather tool has always called Open-Meteo and
api.weather.gov while the README claimed the brain never phones home. Both are keyless and
take only a lat/lon, and a forecast cannot be computed locally. That is now stated in
CLAUDE.md and README rather than quietly contradicted. `CLAUDE.md` is also tracked for the
first time, so the invariants survive a clone.

**One audit finding was wrong and is recorded as such.** The claim that `limit=-1` would
dump the whole event log was false: `records_store.py` already clamps to `[1, 200]`, so the
worst case was 200 rows. The `qty` and `attrs` halves of that finding were real.

**In flight.**

- The work sits on `fix/tool-layer-hardening`, merged to main and pushed as part of this
  entry. The brain has been restarted onto it and verified.
- `[non-production]` Now that `CLAUDE.md` is tracked on a public repo, it names the private
  docs by filename. Contents are not exposed, only the names. Worth a decision.

**Next concrete action.** Nothing here is load-bearing. The nearest useful follow-on is the
class of bug this session kept finding: a component that fails silently and reports success.
The watchdog already covers the brain being down, but nothing covers a subsystem that is up
and lying, which is exactly what the alert layer did for months.

---

## 2026-08-16 — Plex "library won't load" traced to dead remote access, not DNS

Reported symptom: the TV would show the server but never populate the library. Suspicion was
split between Plex and household DNS. It was neither.

**The server was healthy throughout.** `/identity` answered in about a millisecond, the library
mounts were all bound read-write and populated, and the scanner was actively generating chapter
thumbnails while the TV was failing. The direct LAN path was verified end to end, including a TLS
connection over the exact secure hostname a client is supposed to use, which returned 200.

**Root cause: remote access has been dead since 2026-07-29.** Plex self-tests its own public
address hourly and had failed 828 consecutive times, refusing immediately rather than timing out.
The server was relying on an automatic UPnP port mapping that no longer exists, which is
consistent with the fully-closed WAN verified in the 2026-08-11 exposure audit. The server keeps
publishing that dead endpoint as a valid way in, so any client that reaches for it instead of the
direct LAN route hangs and never loads the library.

Deliberately **not** reopening the port. Invariant 5 and the closed-WAN posture win over a client
sitting on the same LAN as the server. The fix belongs on the client side, plus turning off remote
access so the dead endpoint stops being advertised at all.

**Ruled out, recorded so none of it gets re-hunted.**

1. *AdGuard is not blocking Plex.* The apex `plex.direct` record returns a null address from
   Cloudflare and Google identically. That is Plex publishing it, not a filter rule. No blocklist
   on the resolver contains the domain. Only a Plex telemetry host is genuinely blocked, which is
   intentional and harmless.
2. *DNS rebinding protection is not in play.* The per-server secure hostname, which encodes a
   private address, resolves correctly through the household resolver, the router, and public
   resolvers alike.
3. *The GDM discovery errors in the Plex log are stale*, last seen 2026-07-29, zero in the
   trailing two hours. The server is on host networking with the discovery ports listening.

**Two side findings, both unresolved.**

- *The relay host does not use its own DNS filter.* Its resolver is Tailscale MagicDNS, so the box
  hosting AdGuard resolves around it. Plex logged 14 transient failures to resolve a public
  hostname between 2026-08-01 and 2026-08-16, roughly one every day or two. Nothing watches this.
- *The VPN sidecar is marked unhealthy* on its own internal resolver timing out, while the tunnel
  itself is intact and the kill-switch verified (egress address still differs from the WAN
  address). Torrent traffic is unaffected in practice, which is why it went unnoticed.

**Two defects in `deploy/hestiactl`, found and not yet fixed.**

1. The remote target falls back to a **placeholder** SSH user, so every remote subcommand fails
   until the operator already knows the real one. Same failure family as the scrub-broke-backups
   incident: a placeholder shipped as a default.
2. The brain URL defaults to loopback while the brain correctly binds its private address per
   invariant 3, so `hestiactl status` reports the brain unreachable **permanently** while it is up
   and serving every tool. A status board that cries wolf every single time is worse than none,
   because the one real outage gets skimmed past.

**Next concrete action:** confirm which subnet the TV is on `[non-production]`, already queued.
Then turn off Plex remote access so the dead endpoint stops being advertised, and fix the two
`hestiactl` defaults.

---

## 2026-08-11 — DNS layer audit and remediation

Triggered by a question about AdGuard blocking traffic from a phone app. The answer was
boring, the things found underneath it were not.

**The original question, answered.** The blocked domains were analytics, log upload, event
collection and device-fingerprinting endpoints. Every block in the trailing 19 days was a
blocklist rule match, none were threat detections. The app's functional endpoints resolved
normally throughout, and the blocked hosts were re-queried at a low steady rate rather than
in retry storms, which is what a genuinely broken dependency looks like. No action needed.

**Three real gaps found in the DNS layer.**

1. *Blocks cannot mean "malware" on this deployment.* SafeBrowsing and parental filtering
   are both off, so every block is a list match by construction. Deliberately not enabling
   SafeBrowsing: it sends a hash prefix of every domain to a third party, which breaks
   invariant 5. The gap should close with local lists instead.
2. *No per-device attribution.* The router forwards DNS on behalf of clients, so every
   query in the log carries the router's address. Questions of the form "which device did
   this" are unanswerable as configured. The router's firmware exposes no LAN DHCP DNS
   option, so the only routes are per-device manual DNS or moving DHCP to the resolver.
3. *DNS-over-HTTPS bypass is open.* A client is actively bootstrapping encrypted DNS to a
   third-party resolver, 850 lookups in the window. Any client on DoH is invisible to
   filtering entirely. Unresolved.

**Incident, caused and fixed in-session.** Pointing the router's secondary resolver at
AdGuard unmasked a latent reverse-DNS loop: private PTR resolution was configured to use the
host's system resolver, which is the router, which now forwarded back to AdGuard. Each
lookup hung for two seconds and drained the worker pool until real queries timed out. The
external secondary had been the accidental escape hatch. Compounding it, the per-client rate
limit was being applied to the whole household, because the household presents as one
client. Both settings corrected via the AdGuard UI, resolution and filtering verified.

Lesson recorded: read a service's own upstream and PTR configuration before changing what
points at it.

**Correction.** The change was recommended on the grounds that the external secondary was
leaking a share of household browsing unfiltered. That was asserted from general resolver
behavior and never verified. Measured afterwards, steady-state query rate returned to its
prior baseline rather than stepping up, which is not what a real leak produces. The claim is
withdrawn. Pointing both entries at the local resolver is still correct, but for the smaller
reason of removing ambiguity. Note the vantage problem: the resolver cannot observe queries
that never reach it, so this remains weakly evidenced in both directions.

### Done same night: the watchdog gap

The off-site watchdog now runs three independently-tracked probes instead of one, on the
existing 5 minute timer and the existing ntfy channel:

| Probe | Catches | Priority |
|---|---|---|
| `brain` | house dark, as before | urgent |
| `dns` | resolver up but not resolving, the exact failure from tonight | urgent |
| `dns-filtering` | resolution fine, blocklists silently not applied | high |

Each keeps its own state, so one cannot mask another. The filtering check is skipped when
resolution is down, because a dead resolver answers nothing for everything and would
otherwise read as a false pass. Both failure and recovery transitions were fired against a
throwaway ntfy topic and a scratch state directory before being trusted, so this is a tested
alert rather than a written one.

Also documented: `SECURITY.md` gained a threat model, and external exposure was measured
rather than assumed. The home perimeter is fully closed; the off-site host exposes only the
ports its firewall intends.

### The root blocker, found last

Attempted to route tailnet DNS at the resolver to finally get per-device attribution. It
does not work, and the reason explains an earlier dead end too.

The resolver runs on a Docker **bridge** network. Queries arriving over the tailnet are
source-NAT'd to the bridge gateway, so every tailnet device logs as one indistinguishable
client. Proven by timing: the off-site watchdog fired at 00:32:56 UTC from its own tailnet
address, and the resolver recorded that exact query pair as the gateway address. LAN queries
are unaffected, because they arrive through published-port DNAT and keep their source.

This is the same reason the resolver cannot act as a DHCP server. One change fixes both:
host or macvlan networking, which first requires dealing with the host's stub resolver on
port 53. That is the unlock, and it is a daylight job.

What still works today: setting a LAN device's resolver manually. One device on the network
has been doing this all evening and shows up correctly attributed, which is the proof.

Two methodology notes, both of which cost real time tonight:

- The on-disk query log buffers in memory and can sit byte-identical for an hour at low query
  rates, while the web UI shows current data. Do not diagnose a stuck logger from the file.
  Nearly restarted a healthy container over this.
- `tailscale set --accept-dns=false` also disables MagicDNS. Applying it to the off-site box
  silently broke hostname resolution for the nightly backup pull, which was compensated with
  a static hosts entry. That entry is the better arrangement anyway, since it survives DNS
  and coordination-server problems entirely.

### In flight

- DoH bypass unaddressed. A client is using encrypted DNS to a third-party resolver, which
  no amount of local filtering or logging can see.
- Threat coverage still rests on a single aggregated feed.
- Per-device DNS attribution still missing, so the new probes can say the house is broken
  but not which device is misbehaving.
- On the off-site host, the panel database listens on all interfaces and is not exposed only
  because the firewall says so. It should bind to loopback.

### Next concrete action

Move the resolver to host networking. It is the single change that unlocks per-device
attribution and the DHCP option together, and everything else on this list is worth less
until it lands. Deal with the host stub resolver on port 53 first, recreate the container,
verify resolution and filtering before walking away.

Then: a full-day query-volume comparison against the trailing baseline to settle
the leak question properly `[non-production]`; local phishing and malware-distribution
lists, added one at a time so false positives are attributable; and `dns-watch`, a
timer-driven deterministic feed into the existing ntfy channel and `snapshot()`. `dns-watch`
is worth more after per-device DNS lands, so it is sequenced last. Detection stays in
timers and row comparisons, never the model.

### Non-production, queued

- `[non-production]` Per-device DNS on the machines worth attributing. Router cannot hand
  it out.
- `[non-production]` Passwordless sudo across the boxes. Scoped NOPASSWD for container and
  service control is the lighter option.


## 2026-09-21: Voice satellite connection restored

Corrected a stale ESPHome host address after a DHCP lease change. Backed up the
Home Assistant configuration before the edit and restarted Home Assistant. The
satellite returned to `idle`; the local web endpoint returned HTTP 200. No
application code changed.

Next action: `[non-production]` At 12:00, verify the router DHCP reservation and
try a spoken request. Operator actions are recorded in the central queue.

Operator confirmed the router DHCP reservation is now saved. The remaining
`[non-production]` action is a spoken request at 12:00 to confirm end-to-end voice.

## 2026-10-14: The app becomes four views on brain-side threads

Worked through what remained of the app review after the cloud session's bug fixes
(`b80075d`, `2885b3d`). Deployed by the operator at `6b6a1ed`; brain health ok, the new
assets serve, and the phone's old localStorage history uploaded to the brain on first open.

- Chat history now lives on the brain (`threads_store.py`, tables in `hestia.db`, so the
  nightly backup already covers it). The app sends only the new message; the brain trims
  history to its own budget. The 20-message client cap and its 413 dead end are gone.
- Opt-in live events: the pending bubble shows what the brain is doing, and action receipts
  render as done, failed or unconfirmed chips under the reply. Phrases come from a fixed
  table (`tool_phrases.py`), never the model.
- `/today`: a model-free read of reminders, calendar, queue, maintenance and shopping,
  each section failing on its own. The app's Today view is that page.
- `chat.html` split into a shell, `theme.css`, `app.css` and one script per view, served at
  `/app/{name}`. Chat, Today, Status and Library are `#hash` views. `clips.html` is gone and
  `/clips` redirects to Library. `/recipes` wears the shared theme and top bar.
- Light theme following the phone, a polite live region for replies and progress, visible
  keyboard focus, labelled controls, quick-start chips, Status poll paused in the background.
- Menu links `/queue` and `/whelp`; the camera files photos through `/ingest/photo`. Each
  token is asked for once per phone and forgotten on a 401. The memory inbox stays read-only.

Verified with the full test suite and a headless Chrome pass at phone width in both themes
against a scratch brain. Not exercised end to end: receipts from a real write (rendered with
synthetic data only; the brain side is covered by tests).

Next action: `[non-production]` On the phone, file one real photo with the camera button
(enter the ingest token when asked) and open the litter board from the menu (NFC token).
That is the first real check of both token prompts.

## 2026-10-14: The feed, a few picks a night found by code and ranked by the model

v1 of the agent feed is on `feat/feed`. RSS was dropped (the household's blogs stay out of
Hestia by request), so every link comes from fixed interest queries.

- `feed.py` at 03:00: per person, queries through SearXNG (news from the past week, topped up
  from general results of the past month, 8 seconds between calls), up to 28 unseen pages
  fetched public-only, then one ranking call. The model answers with candidate numbers and a
  one-line why; off-list numbers are dropped, two picks per site at most, eight in all, and a
  link is shown once ever. Lead images are cached on the brain. Model down keeps yesterday's set.
- Library has a Picks card: "who's using this phone" picker (per device), heart and
  "not for me". Reactions go into the next night's ranking prompt.
- The egress is a recorded decision: SECURITY.md "The feed fetcher" and invariant 5.
- Config is gitignored under `data/feed/` (people, queries, one rubric per person); templates
  in `deploy/feed/`.
- Found on the way: SearXNG's default general engines were answering with CAPTCHAs and rate
  limits, so general search (and the brain's `search` tool) returned nothing. Bing, Mojeek and
  Yahoo are turned on in `deploy/search/searxng/settings.yml`; not yet applied on hl-relay.

Verified: full test suite, headless Chrome at phone width in both themes against a scratch
brain (picker, hearts, not-for-me, reload persistence, keyboard), and two real dry runs
(4 and 3 picks from 14-16 candidates, on the news engines alone).

Next action: deploy the branch and the SearXNG change, run the first night by hand, then
`[non-production]` on each phone open Library, pick the right name, and tap hearts and
"not for me" for a week so the ranking has something to learn from. v2 is weekly rubric
proposals into the inbox.

Deployed 2026-10-14 at `a1a712c`: timer set for 03:00, first night run by hand (Hippie 4
picks from 17 candidates, Nacho 3 from 16), served at `/v1/feed`. SearXNG settings applied on
hl-relay (needs `docker exec -u 977`: the container drops all capabilities, so its root can't
write the file). Bing now answers general queries, so the brain's `search` tool works again;
Mojeek answers "access denied" and Yahoo a protocol error, both harmless while enabled.

## 2026-10-15: Hestia Lite's small router measured, the utterance log, and fake confirmations blocked

**Small router (branch `exp/small-router`, pushed, not merged).** EmbeddingGemma picks the
domain, a fine-tuned FunctionGemma 270M makes the call with that domain's tools, and code gates
between them. Numbers in `benchmarks/small-router/RESULTS.md`:
- Router on the Pi 4: 94% right domain with example sentences (85% zero-shot from tool
  descriptions; EmbeddingGemma's task prefixes are required). The top-two gap gate asks
  "which of these two" instead of acting when unsure; chit-chat almost never acts.
- Caller: stock 34%, fine-tuned about 79% fully right and 95% right tool, flat across five
  seeds and across 1,876 vs 3,737 training sentences (spread about 4 points). Data volume is
  not the bottleneck at 270M.
- A said-words gate after the caller refuses values that aren't allowed or weren't said.
- Constrained decoding probe: no fewer wrong calls, and it hid 5 errors the gate catches.
  Gate ships, constraint doesn't.
- Decided: Lite is standalone (no home-brain rescue); roomless light commands mean the
  device's room (code fills it); the first week of real utterances is the test set, never
  trained on. Home Assistant's intent sentences (CC BY 4.0, NOTICE.md) are in the training set.

**Utterance log** deployed at 10:06 (`5ccaa7b`, flag `HESTIA_UTTERANCE_LOG=1` in the drop-in
`80-utterance-log.conf`). Words only, tagged voice/app/other.

**Fake confirmations** deployed at `71355cd`. A Facebook link got "imported into your recipe
collection as a draft" and "Remind to start the seeds" got "Reminder #23 set" with no tool
call behind either. Now a reply that claims an action with no tool run is replaced with "I
didn't actually do that" (logged `UNDONE CLAIM`); a bare link gets the Recipes import steps
from code.

Next action (mine): the override-gate experiment as Alex designed it (logit gap among allowed
tokens + override mass, ask if either fires, question built from the veto), after fixing the
"all" leak in `constrain.py`; then the fine-tuned caller as a GGUF on the Pi end to end.
`[non-production]` Route commands through Hestia all week (both of you, aloud where you can).
`[non-production]` 2026-10-22: review the utterance dump, read each one aloud, flag any that
don't sound like real speech; then turn the log off (delete the drop-in, daemon-reload,
restart).
`[non-production]` Living Room AC has been unreachable from Home Assistant since 2026-10-12:
look whether it is unplugged for the season.

## 2026-10-15 (evening): The override gate, and three checker holes closed

On `exp/small-router` (`3f6ec8f`..`d6e176c`), bench only, nothing deployed.

- Checker fixes in `constrain.py`: "all" only for light_set's target; free text must be words
  the person said in any order (the old rule demanded one unbroken phrase, so it vetoed right
  answers like "thursday 2"); plain ascii only. The said-words gate had the same "all" and
  ascii holes; fixed at Alex's ask, one shared rule in `caller.py`.
- Constrained probe rerun: it fixes only copies the gate already caught and turns 4 caught
  errors into silent wrong actions. Still not shipped.
- Override gate (`override.py`, Alex's design): override mass plus the allowed-token gap, ask
  if either fires, thresholds from val, questions built from the veto. Fresh checkpoint v4
  (v3b's val overlapped its training). Test: model alone + gate 26 wrong actions at 8% asks;
  both signals 16 wrong actions but 20% asks, most of them needless. Template val can't
  calibrate for real speech. The simpler architecture (model + said-words gate) wins for now.

Next action (mine): the fine-tuned caller as a GGUF on the Pi end to end. After the week of
utterances (2026-10-22 review, already queued): split it into calibration and test halves,
pick the override thresholds there, at K>=5.
