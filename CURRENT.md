# CURRENT

Snapshot: 2026-12-30

## Purpose

Hestia is a local-first home assistant: one stateful brain with thin clients. The brain and its
state run on your own machines by default. Tailscale is the network authentication boundary, and
the brain is not publicly exposed. Approved features may make outbound connections as documented
in `SECURITY.md`.

[Principles](README.md#principles) and [backend direction](BACKEND.md) describe how
household context should survive a change of agent. The reminder list now uses a shared read with
process-scoped visibility. Device delivery is unchanged. Over MCP, agents can now save
[inferred facts](BACKEND.md#inferred-writes) about the house's things without asking, and in the handoff's `save` mode tasks and counts too.

## Current state

- The household calendar is implemented in Hestia's own store (`brain/calendar_store.py`); Home
  Assistant is only an import source or feed subscriber.
- The brain registry has 15 model-facing tools. `skill.py` is a deterministic router, and
  `recipe_review` is MCP-only.
- The phone connection is a superuser path behind Tailscale, with a device token as an additional
  socket control.
- Crossing a design invariant requires a human operator decision. Ignored or sensitive untracked
  paths remain private by default.

## In flight

- The handover workflow is documented, but automatic 75% triggering still depends on harness
  support.

## Next action

The [first trial](HANDOFF.md#first-local-trial-2026-12-29) failed. Both fresh models
missed pending review and struggled to propose completion. A focused completion operation now
exists in [`save` mode](HANDOFF.md#direct-saves). Repeat the trial on the local models with it.
A [Claude run](HANDOFF.md#claude-run-2026-12-30) of the same trial passed on the unchanged server.
Enable `hestia-inferred-review.timer` and check its verdicts with the local model, which has not
been tried on them yet. Pause new built-in agent-loop development. Keep existing clients working and
prioritize the shared backend. Measure repeat questions and missed updates
before deciding whether a harness should flag messages.

## Context recovery

Read this file first, then `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, and `CLAUDE.md`. Check
`git status` and `git log` for the current branch and uncommitted work. Use `STATUS.md` for
historical detail.

## Maintenance

Update this file at major milestones. Keep `STATUS.md` as the running historical log.
