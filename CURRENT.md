# CURRENT

Snapshot: 2026-12-27

## Purpose

Hestia is a local-first home assistant: one stateful brain with thin clients. The brain and its
state run on your own machines by default. Tailscale is the network authentication boundary, and
the brain is not publicly exposed. Approved features may make outbound connections as documented
in `SECURITY.md`.

## Current state

- The household calendar is implemented in Hestia's own store (`brain/calendar_store.py`); Home
  Assistant is only an import source or feed subscriber.
- The brain registry has 15 model-facing tools. `skill.py` is a deterministic router, and
  `recipe_review` is MCP-only.
- The phone connection is a superuser path behind Tailscale, with a device token as an additional
  socket control.
- Crossing a design invariant requires a human operator decision. Ignored or sensitive untracked
  paths remain private by default.

## Context recovery

Read this file first, then `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, and `CLAUDE.md`. Check
`git status` and `git log` for the current branch and uncommitted work. Use `STATUS.md` for
historical detail.

## Maintenance

Update this file at major milestones. Keep `STATUS.md` as the running historical log.
