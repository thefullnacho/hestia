# Security

Read this before you run Hestia. The brain is an LLM that can take real actions in your home,
so its security model is about **where you run it**, not just the code.

## Trust model — the one thing that matters

**The brain has no application authentication of its own.** Tailscale is the network
authentication boundary. It is designed to sit on a private tailnet and trusts anything that can
reach its port. Whoever can talk to the brain can ask it to do anything its tools allow, including
**controlling your Home Assistant devices** (lights, switches, anything you've exposed) via your
HA token.

So:

- **Never expose the brain (default `:8730`) to the public internet.** No port-forward, no
  public reverse proxy. Reach it remotely over Tailscale/WireGuard/VPN only.
- Bind it to a private address (a tailnet/LAN IP or `127.0.0.1`), **never `0.0.0.0`** on a host
  with a public interface.
- Treat the network boundary as the auth boundary. If your tailnet is compromised, so is your house.
- Binding to the tailnet address is not the whole boundary: Linux answers for an address on any
  interface, so a LAN device that routes 100.64.0.0/10 through the box could reach it. The network
  guard (`deploy/firewall/`, an nftables table of its own) drops traffic for the tailnet addresses
  unless it came through Tailscale or from the box itself. Pilot boxes install it in setup.

## What's deliberately NOT here

**There is no shell / `bash` tool, by design.** An unauthenticated brain with arbitrary shell
access would be a far bigger liability than a denylist could contain, so the production toolset is
fifteen scoped, non-arbitrary tools (`calendar, doc, goals, home, inventory, library, media, memory,
records, recipe, reminder, search, shopping, status, weather`) and nothing that runs free-form
commands. The standing rule in
`brain/tools/__init__.py` is: **do not reintroduce a general shell tool.** If you fork and add one,
you own that risk — and you should not run that fork anywhere reachable by an untrusted network.

**The `search` tool's page fetch cannot read your network.** `fetch` is restricted to public,
globally-routable hosts (loopback, LAN, link-local and tailnet addresses are refused), and since
2026-11-16 follows redirects only hop by hop, every hop held to the same rule. Without this, a prompt-injected web page could tell the model to fetch
unauthenticated internal endpoints (Ollama, the brain's own inbox, media admin panels) and repeat
the contents back.

**A link a person pastes is read once, through the same guarded fetch.** (Decided 2026-11-16.)
When a person's own message contains a link, code reads that page before the model is called,
with the `search` tool's fetch: public sites only (the box's own services, the home network and
the tailnet are refused, checked before any connection opens), redirects followed one hop at a
time with every hop held to that rule (at most five), a plain GET with no cookies, login or
identifiers (the user agent names the software and its repository, the same for every
household), text pulled out by code and capped. Only links the person sent, at most two per
message (a bare domain such as `example.org/page` counts, held to common top-level domains, and is
read over https); Facebook and Instagram answer with a login page, so those keep a fixed reply and are
never fetched. Which tools the turn gets is decided by what the person typed, never by the page,
and a message that is only a link gets no tools at all, so a page can't talk the model into
acting. The answer cites the page (code appends it when the reply names none). Nothing is kept:
the page text lives only in that turn's copy of the message, and the thread stores what the
person typed. Saving anything from it goes through the existing gates (a recipe becomes a draft
to approve, a fact goes to the memory inbox). A pasted recipe is drafted by code from the page
already read, never fetched again: from the page's own recipe data, or for a print view its text
organized by the local model as pasted text is. The draft waits on the review page; nothing
reaches the collection until a person approves it. What leaves the house: one request, from the box,
to the site the person named.

**The search tool's queries reach SearXNG's upstream engines.** SearXNG runs on the house's own
box, with no account or key, but it is a meta-search: the query text goes on to the engines it
uses. The model writes the query; keep that in mind before asking it to search for anything
private.

**The feed fetcher is a scheduled reader of public pages, not a new door.** Once a night,
`feed.py` runs a fixed list of interest queries through the house's own SearXNG, fetches the top
results with the same public-hosts-only rule as `search` (redirects are followed only hop by
hop, and every hop is held to that rule), and caches each article's text and lead image on the
brain. The queries come from a config file the operator controls. The model never adds a query
or a URL. It ranks only what was already fetched, and it can't trigger a fetch. Requests carry
no identifiers, cookies or accounts, and the phone loads images only from the brain, never from
third-party hosts. What leaves the house: the queries, through SearXNG to its upstream engines,
and plain page GETs to whatever sites the results point at.

**The library is a shelf the operator fills, not a fetcher.** (Built 2026-10-24; LIBRARY-DESIGN.md.)
Extension publications are downloaded once, by hand, from sources the operator chose, and kept
under the gitignored `data/library/`. The brain searches them locally and never fetches a
document; the model can't add one. Search vectors come from EmbeddingGemma in the same local
Ollama as the brain. Nothing leaves the house at question time.

**The operator's MCP server is a window onto the same tools, not a new door.** `brain/mcp_server.py`
offers the brain's tool registry to the operator's own Claude Code over stdio, so work done in that
chat goes through the same validation and side effects as a request to the brain. It opens no
listener, so the network boundary does not move. It is read-only unless `HESTIA_MCP_WRITES=1`, and
then every call that changes something is written to an audit log first and refused if the log
cannot be written. It offers only the tools named in its `READ_ONLY` table (default deny, with
`search` and any shell left out), and a test fails when a tool is added to the brain without
deciding whether the operator gets it. What the operator's chat reads goes wherever that chat
goes, which is an operator-side choice; the brain's outbound connections follow the approved
feature policy above.

**An agent with writes on can save guesses about the house's things without asking.** (Decided
2026-12-30.) The `inferred` tool exists only on this server and only writes when
`HESTIA_MCP_WRITES=1`. A guess is labelled, no code acts on it, and a kept one is a numbered
change that can be undone. People, animals, health and maintenance schedules are refused in code.
The evidence is the person's own words, stored in the database and the audit log, and read back
to any client that looks the thing up. The nightly review runs on the household's own model and
can only touch the guesses it was shown, so text planted in a quote can at worst keep or drop
one of them. See [BACKEND.md](BACKEND.md#inferred-writes).

**Reminder list visibility is process-scoped.** A named brain or MCP process lists
its own and unassigned pending reminders. An absent `HESTIA_PERSON` retains full
operator visibility. An empty or malformed setting fails the list call. Set the
name in a trusted launcher. This filter does not protect unrelated tools, dashboard
views, filesystem access or cancellation by ID. Leave MCP writes disabled for
read-only clients. See [the read contract](BACKEND.md#first-migration-pending-reminders).

**A household member can have their own MCP window, and it can do one thing the brain can't.**
(2026-10-31.) The same server, registered in that person's Claude Desktop and started over SSH on
the tailnet, with `HESTIA_PERSON` set to their name. Their audit lines carry the name, and a
reminder they make goes to their own phone (`REMINDER_NOTIFY_<NAME>` in the secrets bundle names
the Home Assistant notify target; without one it falls back to the default phone and the journal
says so). It also offers `recipe_review`, which approves a recipe draft once the person has read
it in their chat and said yes. That tool exists only on this server: the brain's model still
cannot approve a recipe, and only a person's window or the browser review page can. What their
Claude reads goes to their Claude's provider, the same choice the operator made for their own.

**Pilot problem reports are one turn at a time, sent by the person, and they end with the pilot.**
(Decided 2026-10-30, not built.) Pilot households run Hestia in their own homes to test it before
anyone else does. When a turn goes wrong, Hestia offers to package that one turn as a report for
the operator. Nothing is sent automatically, and there is no export of history.

- **What flags a turn is code, not the model:** a tool call that errors, the claim guard having to
  retry, a correction on the next turn ("no, the porch"), the same request made again, or the
  person pressing "report a problem" themselves.
- **What is in a report:** that turn's request, the tool calls and their results, the reply, and
  which signal flagged it. Not the thread, not memory, not records. Names of people and places
  are replaced by code before the person sees it.
- **How it leaves:** the person sees the whole report, then sends it themselves as a file, by
  whatever channel they choose. Ignoring the offer sends nothing. The brain never sends it.
- **The operator can reach the box during the pilot,** through a Tailscale share of that one
  machine from the household's own tailnet. Because the brain has no login, that access can read
  the household's data. Households are told this; the share ends at day 30.
- **When it ends:** the reporting code is deleted, not switched off, before Hestia is installed
  anywhere outside the pilot, and from a pilot household's box when its 30 days are up, whether
  the box goes back or stays. A box that goes back is wiped first. Pilot households are told all
  of this before they start.

**Phone notifications carry no content.** (Decided 2026-10-30, built 2026-11-04,
`brain/push.py`.) An iPhone app can only be woken from outside through Apple's push service, so a
phone notification leaves the house. It says only that something is waiting, never what. The
phone then fetches the content from the brain over the tailnet. Home Assistant's iOS app is no
way around this: its Local Push skips Apple only on Wi-Fi networks you name, and away from them it
goes through Nabu Casa's relay and then Apple. Whatever carries the ping, the ping is empty.

What leaves the house, per ping, in one HTTP/2 request to `api.push.apple.com` (or the sandbox
host for development builds):

- the phone's APNs device token, in the request path;
- a signed provider token (ES256 JWT) naming the Apple team id and key id, and when it was made;
- the app's bundle id, a push type of `alert`, a fixed collapse id (`hestia-waiting`) and an
  expiry a day out;
- a body that is one of three fixed sentences, titled "Hestia": "Something is waiting in
  Hestia.", "Your briefing is ready in Hestia." or "A new reminder is waiting in Hestia." Code
  picks one from a reason word; nothing a caller passes can become text in the ping;
- the timing itself: Apple sees when the box pings, from the box's public address.

Never: a reminder's words, a briefing, a name, a record, a model answer, or anything else the
household wrote or the model said. The two triggers are code, not the model: model work queued
while no phone is connected, and a reminder added or cancelled while the app of a phone that
syncs it is closed. Each device gets at most one ping per 30 minutes (`HESTIA_PUSH_DEBOUNCE_MIN`) unless its
app opened since. The device token arrives in the socket hello, so only a phone holding a device
token can register one; it is kept in `hestia.db` (`phone_push`), and Apple's "Unregistered" or
"BadDeviceToken" answer deletes it. The
`.p8` signing key stays in `secrets/` (named by `secrets/push.env`, template
`deploy/push.env.example`); without it a ping is a logged dry run. Threshold watchers and Home
Assistant's notify path do not use this.

**The phone socket is a superuser path.** (Built 2026-11-04, `brain/phone.py`.) Whatever answers
on `/v1/model/socket` sees every prompt, the household's memory and records, and can issue every
tool call. Tailscale is the network authentication boundary. A device token, printed once at
setup and stored on the box only as a SHA-256 hash, is an additional socket control required to
connect, fetch the model file, and read the reminders a phone schedules (`/v1/phone/reminders`,
their full text, filtered to the person the device is tied to). A connection with an unknown
token is closed before anything is sent. The socket remains on the brain's private address.

## Tokens & secrets

- All secrets live in `secrets/` (HA token, `*arr`/media creds, ingest token, service hosts).
  `secrets/` is **gitignored** — keep it that way; never commit real tokens.
- **Scope the Home Assistant token to least privilege.** The brain only needs the entities it
  actually controls. A full-access long-lived token means a prompt-injected or misused brain can
  touch everything in HA.
- The photo/records **ingest endpoint requires a token** (`X-Ingest-Token` header or `Authorization:
  Bearer`). Set a strong `INGEST_TOKEN`; without one the endpoint refuses requests. This is still
  not a substitute for keeping the service on a private network.
- The **NFC capture endpoints** (`GET /nfc`, `POST /nfc/log`) require a `token` query/form param
  matching `NFC_TOKEN`. This path deliberately bypasses the model entirely — see `brain/nfc.py` —
  so a scanned tag's write can't be silently swallowed the way a chat-agent tool call can be.
- The **place tag endpoints** (`GET /here`, `POST /here/answer`) use the same `NFC_TOKEN`. A tap
  shows one open item, sends nothing, and stores the time, the place, the item and the answer in
  `hestia.db` (`brain/here.py`). That log is a record of where someone was when they tapped; only
  a deliberate tap writes to it.
- The **species ID endpoints** (`/identify`, `/identify/review`, `POST /v1/identify`) take no
  token, like `/app`. Photos are classified on CPU by the forager_ml models and nothing leaves the
  box. The page keeps each identification as a sighting (photos re-encoded with EXIF, and so GPS,
  stripped, under `data/photos/identify`) for a person to label; `POST /v1/identify` keeps
  nothing. Photos are served back only from that folder. See `brain/identify.py`.
- The **calendar feeds** (`/calendar/house.ics`, `/calendar/<person>.ics`) take no token, like
  `/today`: a phone's Calendar app subscribes to a plain URL and cannot send one. They hold the
  household's schedule (who is where, when), so they are exactly as private as the brain's
  address, and must never be published beyond the tailnet. The app's calendar writes take the
  goals page's guard (own header, same origin, JSON). Calendar imports are one-time files run by
  the operator, never a sync with iCloud or Google. See `brain/calendar_ics.py`.

## Data

- The records database (`data/`) and learned memories (`memory/`) hold personal data (people,
  pets, your home). Both are **gitignored** and never leave your boxes except via your own backups
  (see `deploy/backup/OFFSITE-RUNBOOK.md` — the off-site copy is encrypted at rest).
- **Private addresses remain in git history, by decision.** Early commits carried LAN and
  tailnet addresses before those moved into untracked config. They are scrubbed from the current
  tree and stay in history: they are private ranges that route nowhere from the internet, and
  rewriting a public history would break every clone to hide something the trust model above
  already does not rely on. The network boundary is the protection, not the secrecy of an
  address. Accepted 2026-09-27.
- **The utterance log** (`brain/utterance_store.py`) records what people say to Hestia, word
  for word, with the window it came from. It is **off unless `HESTIA_UTTERANCE_LOG=1`** and
  exists to collect real requests for testing the small on-device router. It keeps no replies
  and no tool results, lives in `hestia.db` with the rest, and so shares its perms and backups.
  Anyone who talks to the house is in it while it is on; switch it off when the collection ends.
- **The board's Kindle** (`deploy/kindle/`) runs an SSH server on the LAN with key-only root
  login. It holds no secrets and only receives images, but it is a root shell on a 2009 kernel,
  so it gets a DHCP reservation, one dedicated key, and nothing else from this repo.

## Threat model

The trust model above says what Hestia assumes. This says who it assumes it is up against, and
where that assumption gets thin. If you are running this at home, read it once and then go verify
your own perimeter, because the checks at the bottom are worth more than the prose.

### Who actually attacks a house

Not a person. A sweep. Nobody is going to study you individually. What happens is that a
vulnerability gets published and something automated tries it against every reachable host on the
internet within hours, at effectively zero marginal cost per victim.

This matters because it inverts the intuition that being an uninteresting target is protective. It
is not, and it has not been for some time. **Uninteresting is not a defense. Unreachable is.**

Agentic tooling does not hand attackers capabilities that defense cannot answer. What it does is
compress two timelines, and only two:

- **Disclosure to mass exploitation**, from weeks to hours. This makes patch latency, and more
  importantly the *number of things you are obliged to patch*, the dominant variable. Every service
  you expose is a subscription to somebody else's vulnerability disclosures.
- **Foothold to full compromise.** Reconnaissance and lateral movement after a first device falls
  is the step that automates best. Assume that anything reachable from a compromised device is
  enumerated quickly rather than eventually.

Design accordingly: fewer reachable things, and smaller blast radius when one of them fails.

### The assumption this design rests on

Hestia trusts the network boundary in place of authentication. That is stated plainly above and it
is a reasonable trade for a home system. But it has a consequence worth making explicit, because
it is usually discovered rather than chosen:

**A typical homelab is one flat trusted segment.** Services get published to all interfaces
because nothing on the LAN was ever hostile. Media apps, indexers, dashboards and admin panels
commonly ship with weak or absent authentication precisely because they assume this.

So the realistic bad day is not somebody defeating your firewall. It is something ordinary landing
on one device inside it, a phone, a TV, an appliance running firmware that stopped receiving
updates years ago, and finding a completely flat network behind it. Under the automated-pivot
timeline above, that is the scenario that costs you.

Two cheap mitigations, in order of value per effort:

1. **Put anything that will never be patched on an isolated segment.** A guest network is a
   perfectly good first approximation and most consumer routers already have one. Appliances lose
   nothing. They also stop being a bridge to your infrastructure.
2. **Disable UPnP on the router** unless you know something requires it. UPnP lets applications
   open ports through your firewall without telling you, and it is the most common reason that
   "nothing of mine is exposed" turns out to be false. BitTorrent clients are enthusiastic users
   of it.

### Detection, because prevention eventually fails

If you are going to build one detection control for a home network, build it on DNS.

Almost everything hostile resolves a name before it does anything useful. Malware reaching a
command channel, an exfiltration tool, a compromised appliance joining a botnet: all of it touches
DNS first, and in a Hestia-style deployment you already own that choke point. It is the highest
signal observation point available without putting an agent on every endpoint.

Two things make it usable, and both are easy to get wrong:

- **Clients must resolve against your filtering resolver directly.** If the router forwards DNS on
  their behalf, every query arrives with the router's address and per-device attribution is gone.
  You will be able to see that something is wrong and not which device is wrong, which is the only
  question that matters during an incident. Many consumer routers cannot hand out a different
  resolver by DHCP; setting it per device is a valid fallback.
- **Encrypted DNS bypasses you entirely.** A client using DNS-over-HTTPS to a third-party resolver
  is invisible to filtering and to logging, no matter what your blocklists say. Check for lookups
  of known DoH bootstrap hostnames, and decide deliberately whether to allow them.

Alerting on this belongs in a timer comparing rows, not in the model. See invariant 1 in
`CLAUDE.md`. A threshold being crossed is not a judgement call.

### Backups under a compromise

`deploy/backup/OFFSITE-RUNBOOK.md` describes a deliberate choice worth restating here as a
security property: the off-site copy is **pulled, not pushed**. The home machines hold no
credentials to the off-site repository, so an attacker who owns your house cannot delete your
off-site history. That is the right direction to defend, and it is the direction most home setups
get wrong.

The residual risk runs the other way. If the repository and its password live on the same host,
then whoever compromises that host can read and delete the backups, and encryption at rest does
not help because the key is sitting next to the data. This matters most when the off-site host
does other, more exposed work, which off-site hosts usually do, since that is why you already had
one.

Judge it by asking what a compromise of that single host costs you. If the answer is the entire
off-site leg, that is survivable when the home copies are independent, and it is not a reason for
alarm. It is a reason to know it. If you want the stronger property, the repository has to live
somewhere the backing-up host can write but not delete, which means append-only credentials
against object storage or a REST backend, not a local path.

### Verify rather than assume

Exposure is a question with a factual answer, and reasoning about your router's configuration is
not how you get it. Scan yourself from outside.

- **Scan from an external vantage point**, not from inside your own LAN. NAT hairpinning makes
  results from inside meaningless. A cheap VPS, or any box you own on a different network, works.
- **Include a control port** that nothing could possibly be listening on. If it reports open, your
  scan is being answered by something in the middle, DDoS mitigation or a captive portal or your
  ISP, and every other result in that run is worthless. This failure mode is easy to miss because
  the output looks like a catastrophe rather than an error.
- **Compare against ground truth on the host**: listening sockets and firewall rules. A service
  bound to all interfaces but blocked by a host firewall is not exposed today, and is one rule
  change away from being exposed. Bind it to loopback or a private address instead and let the
  firewall be the second layer rather than the only one.
- **Re-run it after any change to router or firewall configuration.** This is a measurement, not a
  one-time audit.

## Reporting a vulnerability

This is a personal/self-hosted project, not a hosted service. If you find a security issue, please
open a **private** GitHub security advisory on the repository rather than a public issue.

## Shared household trial

The [handoff trial](HANDOFF.md) runs over local stdio with a separate temporary
store. Its explicit read or proposal profile replaces the operator tools, even
when operator writes are enabled. All participants can see the shared directory,
links, approved changes and pending proposals. Use fictional information in the
trial. Keep review in a trusted terminal outside the agent. A client that can
run commands as the reviewer or edit the database can bypass that separation.
Proposal attempts are audited locally, including their arguments. Rejection
does not erase the audit log or the stored proposal. No chat hook is installed.

In `save` mode a client also saves tasks and counts without review. Each is audited first,
marked `reviewed: false` and undoable.

**A web page an agent read should not be able to cause a save.** The server cannot tell whether a
client read a page before it saved something. The built-in loop can, and blocks those writes. For
outside agents there are two layers, and neither asks a person anything:

- **In Hestia, for every client** (`brain/screen.py`). A direct save or an inferred fact is refused if it
  carries a link or an address, a phone number, a command, a password or code, money, words
  aimed at an AI, or opening or disarming the house. At most 20 unreviewed tasks can be open.
  This limits what a planted line can do. It does not stop a plausible false one such as "move
  the ladder to the porch", and it is a word list, so it can be worded around.
- **In the agent's app, where it runs hooks** ([the agent guard](deploy/agent-guard/README.md)). Once a
  session has read anything outside Hestia, a save has to be in the person's own words. This does
  stop most plausible false tasks. It covers Claude Code, and by their documentation Cowork and
  Antigravity. **Claude's chat apps ignore hooks, so there it does nothing.**

So give `save`, or `HESTIA_MCP_WRITES=1`, to a pilot household only in an app where the guard is
installed and has been seen to refuse. For Claude chat use `propose` or read-only. The content check
does not cover the operator profile's other writes (records, memory, reminders, lights); the
guard does. What is left: text the person pasted, a page that reuses their words, and an agent
acting on an unreviewed task with its own tools, which the guide tells it to check first.
