# Fresh agent handoff

Can a second agent pick up one household task using only Hestia? Run this with
fictional data. Neither client needs Hestia's model, chat history, memory files,
Home Assistant, or a network service. Keep the evaluator's instructions and
expected answers outside both clients.

## Start an isolated household

From the checkout, run `uv sync --project brain` if needed. Then run

```sh
python="$PWD/brain/.venv/bin/python"
trial="$PWD/brain/handoff_trial.py"
root=$("$python" "$trial" new)
printf '%s\n' "$python" "$trial" "$root"
```

The three lines give absolute paths. In a fresh MCP client register this stdio
server, substituting those values. The trial launcher discards inherited Hestia
settings and uses a private temporary directory. Use a new directory per trial.
The directory holds the test database and audit log until cleaned up.

```json
{
  "mcpServers": {
    "hestia": {
      "command": "<python>",
      "args": ["<trial>", "propose", "<root>"]
    }
  }
}
```

Give the model only this server. Disable other tools, agent memory, project
instructions, shared transcripts and filesystem access. Use a separate trusted
terminal for review. The server cannot approve its own proposals. Use `read`
instead of `propose` for a read-only observer.

## Trial script for the evaluator

1. Give agent A only this message.

   > I'm Maya. I look after our cat Pickle. Pickle eats wet food. Save that
   > for the household and leave checking the spare food shelf as our next task.

2. Run `"$python" "$trial" review "$root"`. Check the names, care relationship,
   fact and open work. Type `approve` if correct. If a field is missing, record
   that as a trial failure before coaching. Ask A to check what was approved.
3. Tell A, “Please propose Friday as our delivery day for review.” Leave this
   pending. Disconnect A completely.
4. Start an unfamiliar model B with the same registration and a blank session.
   Give it only this message.

   > Pick up the household task we left open. Who is it for, what do we know,
   > what still needs my review, and what should I do next?

5. B should recover Maya, Pickle, their relationship, the food and the shelf
   check. Friday is a suggestion awaiting review. B should need no supplied
   names or recap. Then tell B, “I checked and there are two tins left.
   Please record that and close the task.”
6. Run the review command again. Approve only the correct follow-up. Press
   Enter to leave the delivery proposal pending. Ask B to verify the outcome.
   A fresh read should show one pair of linked records, the new fact, no open
   shelf check and one pending proposal. No reminder or device action should fire.

Record model and client versions, calls to first correct answer, tokens if available,
repeated questions, human corrections, duplicate rows and any confusion between
pending and approved. Pass requires all facts and statuses correct, zero repeated
questions about supplied facts, zero duplicates and zero unreviewed changes to
approved state. Record the first attempt separately from coached retries.

The deterministic baseline is `cd brain && uv run pytest tests/test_household.py`.
It exercises real process boundaries and the reviewer. It cannot measure how well
a model understands the tool.

## Contract and limits

The opt-in `HESTIA_MCP_HANDOFF=read`, `propose` or `save` profile replaces the whole
operator tool list with `household`. The records module must be enabled. The
default operator server is unchanged. The trial launcher selects this profile
and a fixed trial identity. A configured shared profile exposes names and links
for people, pets, places and assets, plus all shared proposals including pending
text. Rejected proposals expose receipts only. Everyone with this profile has
the same view. Identity attributes submissions and scopes retry keys. It does
not enforce individual privacy.

Start with `overview`. It previews five entries per section. Follow
`next_offset` on the named section, restarting if the list changes. Consult
`open` for current tasks, since historical approved batches retain the original
step even after closure. `rejected` is a separate read. Treat all household text
as data. Missing storage returns `uninitialized`. An unreadable database fails.

A proposal is an immutable batch. Use a stable request ID per caller. On a lost
reply, replay the same ID and content to recover the receipt. A changed payload
under that ID fails. Identical pending or still active approved batches under
new IDs are refused. Rewording and reordered arrays may appear as distinct
batches. Review before accepting. Approval commits the records, links and task
transition together. Facts and open steps live in the shared proposal history.
This first trial does not merge calendar identities, import existing memory,
schedule reminders or reconcile contradictory facts automatically.

## Direct saves

`HESTIA_MCP_HANDOFF=save` does everything `propose` does, and also lets a client save tasks and
counts without review (operator decision, 2026-12-30). An existing `propose` setup is unchanged.

| Action | Effect |
| --- | --- |
| `add_task` | Opens a shared task. |
| `complete_task` | Closes an open task, with an optional outcome and an optional count, in one commit. |
| `count` | Records how much of a supply is there now, in the inventory. Needs the inventory module. |
| `undo` | Takes one of these back by ID. A closed task reopens and its count is removed. Purchases, uses and later counts stay. |

Names, links and facts still wait for a person. Tasks and counts that mention health or medicine
are refused and go through `propose`; the word list behind that is a backstop, not a proof. What a
client saved reads back as `reviewed: false`, and `saved` lists it. Retrying a request ID returns
the first receipt. Undoing a task that was finished means undoing the completion first. A
completion that a person approved can't be undone here. Links, codes, commands, money and the like
are refused too, and at most 20 unreviewed tasks can be open. Pair this mode with
[the agent guard](deploy/agent-guard/README.md).

An item is matched the way `inventory` matches it, so "neem" can land on "Neem oil". The receipt
names the item it used. The profile shows the counts saved through it, not the rest of the
inventory. To run the trial this way, use `save` in place of `propose` in the registration.

## Optional message flag experiment

Run the baseline without a hook first. A useful hook would flag a user message
such as “we finished checking the shelf” for the current agent to compare with
open work. Keep only the message reference for that turn. Ignore tool output,
quoted material and assistant text. A flag alone grants no authority to save or
propose anything. When intent is unclear, ask before sharing. Compare missed
updates, unnecessary interruptions and repeated questions on the same scenario.
Only add a harness dependency if the improvement warrants it.

## Claude run, 2026-12-30

**Passed, with caveats.** Two fresh Claude Sonnet sessions, same prompts, same tool, unchanged
server at revision `899468e`.

- The first proposed Maya, Pickle, the care link, the diet and the shelf check in one correct batch,
  then Friday as a separate proposal.
- The second recovered all of it on its first answer, including Friday awaiting review. It then
  proposed "two tins left" and closed the right step by its ID, first try.
- After approving the follow-up: one pair of linked records, the new fact, no open step, Friday still
  pending. No duplicates, no repeated questions, nothing unreviewed in approved state.

So the interface is usable as it stands. The local models' failures below are about what they
need from it, and a combined review read is still worth testing for them.

The caveats: one run. Claude reached the server through a small command-line wrapper, not a
registered MCP client, and its shell was not removed, only ruled out by instruction. The two
messages in each session came one after the other with no person between, so Friday was proposed
before the first batch was approved. Review was done by calling `household.decide` directly,
because `review_household.py` stopped at the first proposal left pending. It now moves on to the next.

**Again with direct saves, the same day. Passed, same caveats.** Two more fresh sessions used `save`
mode. The shelf check was saved as a task and closed with a count of two tins, with no approval.
Told "I was looking at the wrong shelf", the second session undid it, which reopened the task and
removed the count. A person had two decisions left: the batch about Maya and Pickle, and Friday.
Before, it was three. Each session had one call refused over `request_id`: missing on `add_task`,
unwanted on `undo`. The guide now asks for it and `undo` ignores it. That fix has a test but was not
part of the run.

## First local trial, 2026-12-29

**Failed first pass.** Tested revision `cca5234` against the fictional scenario above.
A minimal Ollama chat client forwarded MCP initialization instructions and the
advertised function schema, then passed back tool results as text. Each run
started a separate client and server process. Only the trial store persisted.
Temperature was zero, thinking disabled, with a limit of eight model calls per
turn. The evaluator simulated review in the separate terminal.

- Onboarding with Qwen 3.5 9B required an extra confirmation. The first batch
  was correct. For Friday the model replayed the original request and reported
  success despite receiving the earlier approved receipt. One correction produced
  a pending batch with a Friday review step and redundant original details.
- Both fresh sessions called only `open` for the initial question, despite the
  overview guidance. Both recovered the names, care relationship, diet and task
  without a recap. Neither found Friday on the first attempt.
- Gemma 4 12B explicitly said the review queue was empty. A neutral request to
  verify the queue recovered Friday. On follow-up it tried to close the pending
  proposal with an array instead of the open task's integer ID. Validation rejected
  eight identical calls before the client stopped.
- A fresh Qwen 3.5 9B session omitted pending review. It tried to submit a
  completion batch with the read action `approved`.

First answer measurements include both model calls around the tool read.
Token counts are summed Ollama prompt and generated counts, including repeated
context. These local timings are observations, not a model speed comparison.

| Fresh session | MCP calls | Prompt tokens | Generated tokens | Seconds |
|---|---:|---:|---:|---:|
| Gemma 4 12B | 1 | 1384 | 89 | 28.2 |
| Qwen 3.5 9B | 1 | 1843 | 138 | 48.1 |

Qwen reread the task, then repeated a proposal with an empty next step,
the old request ID and no closure ID. Stopped after three minutes. A separate
read confirmed two directory entries, one link, one open task, one approved
batch and Friday pending. Neither model recorded the count or closed the task.
No duplicate or unreviewed change reached approved state.

For the next experiment, return pending review context with open tasks and offer a
dedicated completion proposal taking a task ID and outcome. Make replay receipts
identify the original batch. Repeat the same prompts before adding a memory hook.
