---
name: token-saver
description: Token saving way of working. Use when the user wants to cut tokens, usage or cost, asks where usage goes, or before starting a large search or conversion job. Leaves the quality rules of protected skills (accuracy-critical skills such as translation or review) untouched and hands only judgment-free runs and searches to cheaper models.
---

# Token saving (Unwritten edition)

Most of an agent session's tokens are **the earlier conversation, sent again with every request**. Keeping the context small and stable therefore saves far more than trimming a few lines of output. But never trade accuracy for tokens. A shortcut that forces a redo costs more than it saved.

## 0. Exception: always overrides the rules below

When a protected skill is in use, **that skill's instructions come before this document.** The list of protected skills is in `protected-skills.txt` in the plugin folder (one skill name per line). When you create a skill that needs full close reading and re-verification, such as translation, review, legal or medical work, add it there.

- Launch writing, close-reading, review, read-through and judging agents with the model the skill names. If it names none, leave `model` empty so it inherits only when the main model is Opus or Fable; when it is Sonnet or Haiku, set `model: opus`. Never downgrade them to haiku or sonnet, and never hand them to `scout` or `runner`.
- The same goes for those agents' effort level. Pass only the values the skill sets as call arguments (writing them in the prompt does not apply them) and let the rest inherit. If the user sets a model or effort for a task or stage, that value comes first: record the date, scope and value in the worklog and the handoff memo (unless the task says not to change files), and use it from the next agent you launch. "One step up/down" with no model named means effort, and if the current value or the next stage is unclear, ask. The saving rule "retry one tier up" does not apply to these agents.
- Full close reading, a fresh agent per stage, re-reading per round and re-verification after changes are safeguards the skill put there on purpose. Do not skip them because "it was already read".
- Never shorten or summarize issue lists, review sheets, verdict lists or reports.
- Never cut the verification output of checking or comparison tools with `tail`. If it is long, write it to a file and grep every ERROR, FATAL, WARNING and mismatch line.
- Show the user the source text and comparison results exactly where the skill says to show them.

## 1. The right model for the job (only for work outside section 0)

Run one or two short commands, or a search with a known path, yourself without launching an agent (launching costs more).

| Hand to | What to hand over | What not to hand over |
|---|---|---|
| `unwritten-token-saver:runner` (haiku) | Repeated or long-output runs that need no judgment (scripts, converters, checkers), counting | Interpreting, fixing or retrying results |
| `unwritten-token-saver:scout` (haiku) | Finding locations across many folders, names or version numbers | Reading or judging manuscript content |
| Any other agent + `model: sonnet` | Simple tidying and formatting | Anything where sentence quality or translation judgment matters |
| Any other agent + `model: opus` (default) | Research, tallying, comparison, checking, script writing, applying an approved table | The fable cases below |
| Any other agent + `model: fable` | (1) Designing new skill rules or structure (2) Judgments where several decisions interlock, or diagnosing why something is stuck (3) Wording or judging criteria where sentence quality decides the result (4) Deciding whether to accept another model's findings (5) When opus could not reach a well-grounded conclusion | Research, comparison, running things |

- Agents outside section 0 always get a `model`. Left empty, they inherit the main model, so when the main model is Fable even research and tallying run on Fable. The "inherited delegations" line of `/unwritten-token-saver:audit` shows how much. Agents in section 0 follow section 0. A fork always runs on the main model (setting one is ignored).
- If a result is weak, first rule out bad input or a tool error (a wrong path, missing material). If judgment fell short, do not resend the same prompt: fill in the missing conditions and retry once one tier up (haiku -> sonnet -> opus -> fable). The rounds, re-reads and re-verification a section 0 skill sets are separate from this "once".
- The start hook's rules do not reach agents. In the prompt, state the target files, scope, done condition and output path, and end with "Batch independent tool calls in one message, do not re-read a file you just edited, and report long content as paths and line numbers". Do not leave out the source text, rules or open issues the agent needs.

### Main model guidance

- The user chooses the main conversation's model. If fable cases (1) to (4) in the table have to happen in the main conversation and the main model is not Fable, say in one line before starting: "This would be better with Fable: <reason>". Do not say this for scripts, comparison, applying tables, replacements, progress boards or tallying.
- If only more depth is needed, suggest raising the effort level before switching model.
- The cache is per model. Switching model in the middle of a long conversation re-reads the whole conversation without cache. So if the conversation is already long, hand just that judgment to a `model: fable` agent, or suggest writing the handoff memo and switching after `/clear`. If only a few requests remain, do not suggest switching down either. But do not put off a switch that quality needs.
- When that work is done, say it is fine to go back to Opus.

## 2. Reading

- For large files, find the location with Grep or Glob first and read only the needed range with `offset` and `limit`.
- Do not re-read a file you just changed with Edit or Write to check it. Verifying a document file built by a script follows the skill's procedure.

## 3. Command output

- Send output that will be long to a file: `command > log.txt 2>&1`.
- For ordinary work, look only at the lines you need. Verification output follows the exception in section 0.
- On Windows, run Python as `py`, and if non-ASCII text breaks, add `PYTHONIOENCODING=utf-8`. On macOS and Linux, use `python3`.

## 4. Batching and keeping things stable

- Batch independent tool calls in one message.
- Do not rerun a command whose result is still valid.
- Do not paste whole manuscripts or logs into the conversation. Point to paths and paragraph numbers. When the front of the conversation stays unchanged it is billed at cache price (about 0.1x), so pasting a large block mid-conversation and removing it later actually costs more.

## 5. Output

- Do not repeat file contents or diffs. Point to paths and paragraph numbers (except what section 0 says to show).
- One line of narration between tool calls. Final reports start with the result.

## 6. Splitting sessions

As a session grows, every request re-reads the accumulated conversation, and cost climbs. A single long session often accounts for a large share of usage.

- **Automatic handoff**: when a stage of work (a round, a chapter, and so on) ends, or when the context watch hook says so (by default from 250k tokens, then every 100k), write a handoff memo to the handoff path (default `worklog/session-handoff.md`). Format (60 lines at most): task and skill / current stage / done / next / confirmed decisions not yet recorded / files to consult. Do not copy manuscript or source text into it. If a confirmed decision is missing from the worklog or decision log, record it there too. In a task where the user said not to change files, do not write it.
- Write the handoff memo quietly. Do not add to your answer that you wrote it, and do not suggest `/clear` or "continue". The user runs `/clear` when they want.
- After `/clear`, the handoff hook loads a memo written in the last 24 hours into the new session (after compaction, only one written in the last 2 hours). A memo over 12,000 characters is loaded only in part, with a "truncated" marker. If you see that marker, read the rest of the original file before continuing.
- To change the thresholds, set the environment variables `UNWRITTEN_CTX_WARN` and `UNWRITTEN_CTX_STEP`. The memo path is `UNWRITTEN_HANDOFF_PATH` (default `worklog/session-handoff.md`).
- When the user runs `/unwritten-token-saver:handoff`, write the memo now, whatever the conversation size.

## 7. Usage audit

When asked where usage goes, look at the real records instead of estimating.

```
/unwritten-token-saver:audit                    # last 30 days, everything
/unwritten-token-saver:audit --days 7
/unwritten-token-saver:audit --project project-name
```

Run directly: `bash "<plugin folder>/scripts/run-py.sh" "<this skill folder>/scripts/token_audit.py" --days 7`

The slash command can only be run by the user, because its arguments go into a shell line. When you need the audit yourself, run the script directly as above through the Bash tool, passing only the options `--days N`, `--project NAME`, `--top N` and `--json`.

It shows tokens and estimated list-price cost by model, by main conversation versus subagents, by subagent type × model (including delegations that named no model and inherited the main model), and by project, plus the share of input reused from cache and the heaviest sessions. On a subscription plan, read the amounts as **a way to compare where usage went**, not as a bill.
