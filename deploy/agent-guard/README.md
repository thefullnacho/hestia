# The agent guard

Keeps a web page or document an agent has read from causing a save in Hestia.

Hestia cannot see what an outside agent reads. The agent's own app can, so this small script runs
there, in the app's hooks. It never asks anyone anything.

**The rule.** A session that has only talked to the person and to Hestia saves freely. Once it has
used any other tool (a web search, a file, an email connector), a direct save to Hestia goes through only if at
least three in four of its words are the person's own, and every number is. Otherwise the call is
refused and the agent is told why. An undo or a cancel by number waits until the person has
spoken again. Lookups, and proposals a person reviews anyway, always pass.

## Where it works

| App | Guarded |
| --- | --- |
| Claude Code | Yes, as a plugin |
| Claude Cowork, running on the computer | Yes, as a plugin, by [Claude's documentation](https://claude.com/docs/plugins/platform-support). Not tried |
| Claude chat: web, desktop and phone | **No.** [Chat ignores hooks](https://claude.com/docs/plugins/platform-support) |
| Google Antigravity | Yes, by [its documentation](https://antigravity.google/docs/ide/hooks). Not tried |

Where it does not run, only Hestia's own [content check](../../brain/screen.py) stands between a page and a save.

## Install

Needs `python3`. Register Hestia under a name containing `hestia`, or set `HESTIA_GUARD_SERVER`.

- **Claude Code:** `claude --plugin-dir /path/to/hestia/deploy/agent-guard` tries it for one session.
  To keep it, copy the three entries in `hooks/hooks.json` into `~/.claude/settings.json` with the
  script's absolute path. Version 2.1.295 or later also refuses calls when the hook cannot start.
- **Antigravity:** put `antigravity-hooks.json` in `~/.gemini/config/hooks.json` with the script's
  absolute path. Its hooks do not say when a session is new, so every save there has to be in the
  person's words. If the script cannot start at all, Antigravity carries on without it.

To check it: have the agent read any web page, then ask it to save something you have not said. It
should report a refusal.

## What it does not stop

- **Text the person pasted.** It counts as their words.
- **A page that reuses the person's words.** One word in four may be new, and word order is not
  checked. "Sell the tractor" passes if both words came up earlier.
- **Hestia's own contents.** What is already stored counts as safe, apart from imported recipes.
- **Anything done outside Hestia.** It guards saves to Hestia, not the agent's other tools.
- **Someone at the keyboard.** The person whose computer it is can turn it off.

It keeps the set of words the person typed in each session, without the sentences, for a week in
`~/.local/state/hestia/agent-guard`, readable only by them.
