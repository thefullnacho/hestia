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

## Repository state

- Current branch: `main`; it contains the feature branch and `origin/main`.
- The handover review found uncommitted edits in `CURRENT.md` and `STATUS.md`; they are included
  in the documentation commit on `main`.
- No push has been performed.

## In flight

- The handover workflow is documented, but automatic 75% triggering still depends on harness
  support.
- Targeted calendar and module tests passed: 163 tests.

## Next action

Review the local documentation commit and push it if desired. Configure automatic 75% handover
triggering in the harness, or continue using `wrap handover` manually.

## Context recovery

Read this file first, then `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, and `CLAUDE.md`. Check
`git status` and `git log` for the current branch and uncommitted work. Use `STATUS.md` for
historical detail.

## Maintenance

Update this file at major milestones. Keep `STATUS.md` as the running historical log.
