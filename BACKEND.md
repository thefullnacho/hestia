# A household backend that outlasts the agent

[Hestia's principles](README.md#principles) give us a practical test. Switch agents
while a garden project is in progress. The new agent should be able to find the
approved plan, the supplies on hand and the next reminder, subject to the same
permissions. The reminder must still fire if nobody opens a chat.

The [fresh agent handoff](HANDOFF.md) is the first product test. New agent-loop
work is paused. The built-in brain remains available as a client. The shared
backend owns discovery, approval and continuity across clients.

## What already works

Hestia already supports two ways to reach a household tool.

```text
Phone, voice, chat  -> built-in agent loop -> tools.dispatch -> tool -> store or integration
External agent     -> operator MCP server -> tools.dispatch -> tool -> store or integration
Scheduled job      -----------------------------------------------> store or integration
```

The [stdio server](brain/mcp_server.py) can run without a chat turn. It narrows the
[tool registry](brain/tools/__init__.py) to enabled operations, defaults to read-only
and audits mutations before dispatch. It deliberately excludes web search. The
[contract validator](brain/tool_contract.py) checks arguments. These pieces let
another runtime use Hestia today without learning its database schema.

Changing the [model provider](brain/backend.py) still leaves Hestia in charge of the
conversation. Changing the runtime gives another application control of prompts,
tool selection, retries and conversation history. A new runtime can use approved
household facts even if it has never seen the old transcript. It cannot recover a
decision that only exists in that transcript. Keep a human approval step when
promoting a proposed memory to a durable fact.

## What needs to change

| Area | Keep | Work needed for independent clients |
| --- | --- | --- |
| Household data and automation | Existing stores, Home Assistant integrations and deterministic timers | Give callers named operations so they never need private SQL, schema initialization or a copy of the store code. |
| Reads | Existing validation and module switches | Return structured records, stable IDs, source and explicit empty or unavailable outcomes. Apply visibility before sorting and limiting results. Render prose at the edge. |
| Writes | Existing approval workflows, audit and [operation records](brain/operation_store.py) | Enforce permissions, confirmation, duplicate protection and outcome reporting beneath every adapter. This is the largest change. |
| Conversation | Built-in chat, PWA, voice and their current behavior | Leave prompting, model-specific routing, compaction and presentation with each runtime. Keep operator-only review separate from model tools. |
| Extensions | Existing tool and module registry | Document how to add an operation with a schema, access scope, side effects, outbound destinations and tests. Default to hidden until explicitly granted. |

Today's [chat loop](brain/hestia.py) checks the user's words before certain writes,
guards against instructions in fetched pages and stops further writes after an
unknown outcome. The MCP path has its own gates. Sharing dispatch does not make
the two paths equivalent. A runtime can ask for confirmation in its own UI, but a
model-supplied claim that the user approved an action is insufficient. For sensitive
writes, bind trusted approval to the caller and the exact proposed operation.

Keep [the existing trust boundary](SECURITY.md). A local client can still pass a
tool result to a cloud model. Give each integration only the operations and fields
the household chooses to share. A client with direct access to household files can
bypass tool restrictions, so use a separate account or process boundary when the
client is less trusted. No public HTTP endpoint is needed.

## First migration, pending reminders

[The shared read](brain/reminder_reads.py) accepts a database connection and a
trusted identity. It returns the reminder ID, local ISO due time and text, ordered
by due time then ID. It excludes fired rows and filters scope before the limit.
The brain and MCP return up to 50 rows per page. For a stable list, pass the
returned offset with the next list request. Restart at zero if the list changes. An empty list means there are no matching rows. A missing
or unreadable store is an error. Reading does not initialize a new database.

The [brain tool](brain/tools/reminder.py) and [operator MCP server](brain/mcp_server.py)
use this read and format the same human-readable list. An adapter can render the
same records as structured data. Caller identity comes from the trusted launcher.

| Process configuration | List visibility |
| --- | --- |
| Valid `HESTIA_PERSON` | That person's rows and unassigned household rows |
| Variable absent | Existing trusted operator view across the household |
| Variable present but blank or malformed | Refuse the read |

This is process scope. A shared chat process cannot identify individuals from
their words. A named session cannot select operator scope in a tool call. The
operator still controls process launch and database access. See [security](SECURITY.md).

This change covers only `reminder(action="list")`. Phone sync uses device delivery
rules, including fallback for people without a tied device. Dashboards still use
household views. Creation and cancellation retain their existing semantics.
Keep write access disabled for clients that should only see their own records.

[Tests](brain/tests/test_reminder_reads.py) cover denied overrides, scope before
limits, deterministic ordering and unavailable stores. The next candidate is
one write with trusted approval and a stable request ID. Require a replay across
adapters to produce one row and a consistent receipt before widening access.
