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

The opt-in `HESTIA_MCP_HANDOFF=read` or `propose` profile replaces the whole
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

## Optional message flag experiment

Run the baseline without a hook first. A useful hook would flag a user message
such as “we finished checking the shelf” for the current agent to compare with
open work. Keep only the message reference for that turn. Ignore tool output,
quoted material and assistant text. A flag alone grants no authority to save or
propose anything. When intent is unclear, ask before sharing. Compare missed
updates, unnecessary interruptions and repeated questions on the same scenario.
Only add a harness dependency if the improvement warrants it.
