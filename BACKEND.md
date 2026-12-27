# A household backend that outlasts the agent

[Hestia's principles](README.md#principles) give us a practical test. Switch agents
while a garden project is in progress. The new agent should be able to find the
approved plan, the supplies on hand and the next reminder, subject to the same
permissions. The reminder must still fire if nobody opens a chat.

This is a design direction. The built-in brain remains the default. The proposal leaves the current network and permission boundaries in place.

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

## First migration, one read

Start with pending reminders. [Creation](brain/tools/reminder.py) associates a
person with delivery. [Listing](brain/reminders_store.py) currently takes a limit
and returns pending rows across the household. [Phone sync](brain/phone.py) already selects rows
by device, with a fallback for people without a tied phone. That is a delivery
rule. An agent should only get a household-wide view if its permissions allow it.

1. Define the visibility rule explicitly, including unassigned reminders and an
   authorized household-wide view. Preserve existing operator behavior deliberately.
2. Add one Python operation that accepts a trusted caller context and returns
   structured reminders. Derive identity from the connection or launcher. Never
   accept a model-selected identity as authority.
3. Have chat and MCP call it. Compare IDs and due times on the same fixtures for
   two people, shared rows, fired rows, a disabled module and an unavailable store.
   Include enough rows to expose filtering after a limit. Verify the MCP read with
   the chat server and model offline.
4. Only then try one write. Replay the same approved request through both adapters
   and require one reminder, a consistent receipt and no duplicate delivery.
   Test denied, expired and uncertain outcomes before widening access.

No database migration or separate network service is needed for the first read.
Repeat the pattern where it earns its keep. Some features still need specialized
services, such as the [library's local embedder](brain/library_store.py). Independence
from a conversational agent does not mean every feature runs without a model.
