# Calendar: the household's own

Status: designed 2026-12-07, built 2026-12-07 (rollout step 1). Not yet deployed; see "As built" at the end.

## The idea

The original `calendar` tool was a window onto Home Assistant's Local Calendar. That was right
for the operator's house, where HA already runs. It was wrong for a pilot box: most have no Home
Assistant, so the calendar tool there did nothing. A busy household also needs more than HA's
calendar gives the brain: events tied to people, changes to one occurrence of a repeating event,
and reminders that reach the right phones.

So the calendar becomes a store of Hestia's own, in `hestia.db` like every other store. Code
holds the dates, the repeats and the exceptions. The model passes what the person said, and code
resolves it. Phones get the events two ways: reminders through the app (already built for
reminders) and a calendar feed their Calendar app can subscribe to over the tailnet.

The test it is built for: a household of six people with work, school, sports and college
schedules, run by one person who is good at keeping things organized. What breaks there is not
the organizing. It is everyone else keeping up, and the small recurring things nobody remembers.
"Is today a new schedule day?" should be a lookup, not a text message.

## What stays the same

- **Code owns every date** (invariant 1). The model never does date math, never expands a repeat,
  never decides who gets reminded. It names the action and passes the person's words verbatim;
  `tools.reminder.parse_when` and this store do the rest, and the reply echoes the resolved date.
- **No live calendar sync.** No sync with iCloud or Google. Getting a family's existing calendar
  in is a one-time file import, not a live connection.
- **Household-visible.** The calendar passes the scope test (shared, deterministic, everyone may
  see it). Private events would need per-person privacy, which Hestia does not have. Out of scope.

## The store

Tables in `hestia.db`, owned by `calendar_store.py`:

- **`cal_events`**: id, uid (stable, for import and the feed), title, notes, location, start and
  end as **local wall time plus a time zone name** (so a 3:30 practice stays at 3:30 across
  daylight saving), all_day, rrule (RFC 5545, empty for one-off), status (active, ended),
  created_by, created_at, updated_at.
- **`cal_people`**: event id, person. A person is a name from the household roster (the people
  phones are tied to, `phone.py tie`, plus anyone added who has no phone). An event can belong to
  several people, or to the whole house.
- **`cal_exceptions`**: event id, the occurrence's original start, kind (cancel or move), the new
  start and end for a move, a note. "Practice is canceled this week" is a row here, not a delete.
- **`cal_alerts`**: event id, minutes before. A default per event kind, adjustable per event.
- **`cal_history`**: every change, with who made it (`config.person()`, the MCP person, or the
  app) and the before and after. This is the undo, and the answer to "who moved the dentist?"

Repeats expand with `dateutil.rrule`, on read, within the asked range. Nothing pre-computes
occurrences, so editing a series never leaves stale copies behind.

## Rotating schedules

A rotation ("two days on, two off", "A and B weeks", "the new schedule starts Monday") is a
repeating event with a name, kept as its own kind: `schedule`. "Is today a new schedule day?"
becomes: which named schedules have an occurrence starting today. A schedule can belong to one
person ("Dad's work") so the answer names whose it is.

## The tool

The model-facing `calendar` tool keeps its shape and gains actions. Every argument that is a
date is the person's phrase, verbatim:

- **`show`**: a range ("today", "this week", "Saturday"), optionally for a person ("what does Matt
  have this week").
- **`find`**: event recall. Words from the title, a person, a place ("when's the thing at the
  school"). Matching is code (words and aliases), never the model's memory of the conversation.
- **`add`**: title, when, optional repeat phrase ("every Tuesday", "every other Thursday until
  June", "weekdays"), people, notes, location. Code turns the repeat phrase into an rrule and says
  back what it understood ("every Tuesday at 3:30 from Dec 8, for Matt").
- **`change`**: which event (words, plus a date when it repeats), what changes, and scope: this
  occurrence, this and every later one, or the whole series. Code resolves the target. More than
  one match, or none, returns the candidates and asks; it never guesses.
- **`cancel`**: one occurrence (an exception row) or the series from a date on (the rrule gets an
  end). Never a hard delete.

Hard deletes happen only in the app's calendar view, by a person. Every change the model makes
comes back as a receipt the person sees, and `cal_history` can undo it. This replaces the old
rule ("edits happen in the HA app") with a stronger one: the model may change the calendar, but
never silently and never irreversibly.

## People and names

"Matt's practice" has to land on the right Matt. The roster holds each person's name and
aliases. A name in the request resolves through it. An unknown name stops and asks ("I don't
have a Matt yet. Add him?") instead of filing the event under a stranger. Two people with the
same first name need an alias, and the tool asks which until one exists.

## Reminders

Calendar alerts ride the reminder sync the app already does (`phone.reminders_for`): each phone
gets the alerts for its person's events, scheduled as local notifications, so they fire with the
app closed and with no push. Who hears about an event:

- the event's people, on their own phones;
- anyone who asked to follow another person's events ("also tell me about the kids' things"),
  stored per person;
- everyone, for a whole-house event.

A change to an event changes its alerts at the next sync. A change made from another window
while a phone's app is closed sends the same content-free ping reminders already use
(`push.py`, reason `reminder`), so the phone wakes and re-syncs.

## On the phones

- **The app's Calendar view** (`clients/calendar.js`): the week, by person, with add, edit, cancel
  and delete by hand. No model involved, like Today.
- **A subscription feed**: `/calendar/<person>.ics` and `/calendar/house.ics`, served by the brain
  on the tailnet. The iPhone's Calendar app subscribes, so events show up where the family already
  looks. Subscribed calendars are read-only on the phone and refresh on Apple's schedule (often
  every 15 minutes to an hour), and only while the phone is on the tailnet. Changes go through
  Hestia or the app's view.

## Getting a family's calendar in

A one-time import of an `.ics` file: iCloud and Google can both export one. Events keep their
UID, so importing the same file twice adds nothing new, and the import reports what it brought
in and what it could not read (exotic repeat rules are listed, not guessed). After that the old
calendar is history, not a sync partner.

## Home Assistant

On a box with HA, Hestia's store is the calendar. HA can show it by subscribing to the house
feed (HA's remote calendar integration reads an `.ics` URL). A one-time import of HA's Local
Calendar brings the operator's existing events over. The HA-backed implementation has been
replaced by `calendar_store.py`; HA is only an import source or a feed subscriber.

## MCP

`show` and `find` are read-only. `add`, `change` and `cancel` are writes: off unless
`HESTIA_MCP_WRITES=1`, and audited with who, the same as every other write.

## Edge cases the tests must cover

- Daylight saving: a weekly 3:30 event stays at 3:30 local on both sides of the change.
- All-day and multi-day events; an all-day event never gets a clock time in its reminder.
- "This Tuesday" and "next Tuesday" said on a Monday, a Tuesday and a Sunday.
- Cancel one occurrence of a series, then move another, then change the series from a date on:
  the cancelled and moved occurrences keep their exceptions.
- Two people with the same first name; a name nobody has; a nickname.
- Two kids with the same activity at different times.
- "Practice is canceled" with three practices this week: it asks which.
- An import with duplicate UIDs, a recurring event with exceptions, and a rule it cannot read.
- A reminder for an event that moved after the phone last synced.
- Undo of each change kind restores the exact prior state.

## Rollout

1. Build the store, the tool actions, the app view and the feed, with the tests above.
2. Run it in the operator's own house for two weeks, two people, real schedules. Any dropped or
   wrong reminder is a stop.
3. Then a busy household (the six-person pilot), starting from an import of their calendar.

For that household, trust is the whole product: one missed appointment in the first two weeks
and they go back to what they had. So step 3 waits on step 2, however long step 2 takes.

## Open questions

- Default alert times per kind (an appointment, a practice, a birthday).
- Whether the household's organizer gets every event's alert by default, or opts in per person.
- TestFlight for children's Apple accounts: check before promising a phone to every child.
- Whether the iPhone app should show the calendar natively or keep the web view.

## As built (2026-12-07)

Modules: `calendar_store.py` (the tables, expansion, exceptions, history and undo),
`calendar_text.py` (repeat phrases to rules and back), `tools/calendar.py` (the model's tool),
`calendar_ics.py` (feeds and imports), `calendar_api.py` (the feeds' routes and the app view's
API), `clients/calendar.js` (the view). Tests: `brain/tests/test_calendar*.py`, one test or more
for every edge case listed above.

What differs from the plan above, and why:

- **Three more tables.** `cal_roster` and `cal_aliases` hold names and nicknames (an alias is not
  unique, so two Matts share "matt" and the tool asks which); anyone a phone is tied to is on the
  roster without being added. `cal_follows` holds "also tell me about the kids' things", set by
  the tool's `follow` action or the app.
- **Default alerts** (an open question): a timed event 60 minutes before, an all-day event 8am that
  day. Per event they can be changed through the store and the app's API; the view does not edit
  them yet, and the tool does not take them.
- **The organizer** gets no alerts by default; following each person is the opt-in.
- **One date changes only its time.** An exception row holds a new start and end, not a new
  title, place, notes or people, so the tool asks to change those from that date on, or every
  time.
- **A rotation is all-day blocks.** "2 on 2 off" is a schedule whose occurrence is the two-day
  block, so "is today a new schedule day?" is the block's first day. A shift's clock time goes in
  the notes.
- **Words for days in a change.** A bare weekday ("move it to Wednesday") means that weekday
  nearest the date being changed, within three days either way. A bare day with no clock
  ("Monday", "today") means today while today lasts.
- **Undo** refuses when an event changed after the change being undone (undo the later one first),
  so an undo never clobbers newer work. An import is undoable per event. Every receipt names its
  change number ("say undo #12"). A bare "undo" takes back only that window's own change from the
  last half hour, and only where the window names its person (`HESTIA_PERSON`, as in a person's
  Claude Desktop). The household chat is every phone and the kitchen mic as one "household", so
  there a bare undo could take back someone else's change: it asks for the number instead.
  Anything else (a change made in the app, by an import, by someone else, or older) needs its
  number too, and the tool lists the recent ones to pick from.
- **A set day of the month** ("the first Monday", "the 7th") refuses a move to another day for the
  whole series or from a date on, because "the first Monday" moved a day is not "the first
  Tuesday", and a date in between would drop out. A time change is fine; a new day needs a new
  repeat. A weekly rule shifts its weekdays with the move as before.
- **All-day and timed.** Changing a whole series, or from a date on, can switch an event between
  all-day and a clock time; a moved date keeps its day and takes the new kind, and a default alert
  swaps for the other kind's default. One date alone cannot switch.
- **The feed** names zones by IANA TZID with no VTIMEZONE blocks; Apple and Google Calendar read
  them. A cancelled date is an EXDATE, a moved one an override with RECURRENCE-ID.
- **Home Assistant.** The HA-backed code is gone from `tools/calendar.py` in this change, not after
  the import: once this is deployed, the briefing, Today and the tool read only the store. The best
  import is HA's own Local Calendar file (on the HA host, `.storage/local_calendar.<name>.ics`):
  `python calendar_ics.py import <file> --source ha` keeps its repeats. `import-ha` reads HA's API
  instead and brings each date of a repeat as a single event.
- **Not done:** a native calendar in the iPhone app (the view is the web view's), and editing
  alerts or follows from the view (follows can be added through its API).

Deploying (the operator's step): `uv sync --project brain` (adds `python-dateutil`), restart the
brain, import the old calendar, then subscribe the phones to `/calendar/<person>.ics`.

