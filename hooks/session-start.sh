#!/usr/bin/env bash
# SessionStart hook: on session start, /clear and compaction, add the rules below to the context.
# It only prints. It changes no files and makes no network calls.
# Keep it short: this block sits at the front of every session and is billed again at cache price.
# Protected skills are read from protected-skills.txt in the plugin folder (one per line, # = comment).
# The handoff memo path comes from UNWRITTEN_HANDOFF_PATH (default worklog/session-handoff.md).

ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
LIST=""
if [ -f "$ROOT/protected-skills.txt" ]; then
  LIST=$(grep -v '^[[:space:]]*#' "$ROOT/protected-skills.txt" | sed 's/[[:space:]]*$//' | grep -v '^$' | paste -sd ',' - | sed 's/,/, /g')
fi
[ -z "$LIST" ] && LIST="none listed yet; add them to protected-skills.txt in the plugin folder"
HANDOFF="${UNWRITTEN_HANDOFF_PATH:-worklog/session-handoff.md}"

cat <<EOF2
<token-saver-mode>
Token saving mode. Never trade accuracy for tokens. A shortcut that forces the work to be redone costs more than it saved.

[Exception: always overrides the rules below]
When using a protected skill (${LIST}), that skill's instructions come first.
EOF2
RULES=$(cat <<'EOF'
- Launch that skill's writing, close-reading, review, read-through and judging agents with the model the skill names. If it names none, leave model empty so it inherits only when the main model is Opus or Fable; when it is Sonnet or Haiku, set model: opus. Never downgrade them to haiku or sonnet, and never hand them to scout or runner.
- The same goes for those agents' effort level. Pass only the values the skill sets as call arguments (writing them in the prompt does not apply them) and let the rest inherit. If the user sets a model or effort for a task or stage, that value comes first: record the date, scope and value in the worklog and the handoff memo (unless the task says not to change files), and use it from the next agent you launch. "One step up/down" with no model named means effort, and if the current value or the next stage is unclear, ask. The saving rule "retry one model tier up" does not apply to these agents.
- Full close reading, a fresh agent per stage, re-reading per round and re-verification after changes are not waste. Do not skip them because "it was already read".
- Never shorten or summarize issue lists, review sheets, verdict lists or reports.
- Never cut the verification output of checking or comparison tools with tail. If it is long, write it to a file and grep every ERROR, FATAL, WARNING and mismatch line.
- Show the user the source text and comparison results exactly where the skill says to show them.

[Saving rules: for work outside the exception above]
1. Run one or two short commands and searches with a known path yourself. Hand repeated or long-output runs that need no judgment (scripts, converters, checkers, counting) to unwritten-token-saver:runner (haiku), and searches across many folders or names to unwritten-token-saver:scout (haiku). Judging and fixing the results stays with you.
2. Every other agent gets an explicit model (left empty, it inherits the main model, so if the main model is the most expensive one even research and tallying run on it). Simple tidying and formatting: sonnet. Research, tallying, comparison, checking, script writing and applying an approved table: opus. Use fable only for: (1) designing new skill rules or structure, (2) judgments where several decisions interlock, or diagnosing why something is stuck, (3) wording or judging criteria where sentence quality decides the result, (4) deciding whether to accept another model's findings, (5) when opus could not reach a well-grounded conclusion.
2-1. If a result is weak, first rule out bad input or a tool error. If judgment fell short, do not resend the same prompt: fill in the missing conditions and retry once one tier up (haiku -> sonnet -> opus -> fable).
2-2. In an agent prompt, state the target files, scope, done condition and output path, and end with "Batch independent tool calls in one message, do not re-read a file you just edited, and report long content as paths and line numbers" (agents do not receive these rules on their own).
3. For large files, find the location with Grep or Glob and read only the needed range with offset and limit. Do not re-read a file you just changed with Edit or Write to check it (verifying a document file built by a script follows the skill's procedure).
4. Batch independent tool calls in one message. Do not rerun a command whose result is still valid.
5. Do not paste whole manuscripts or logs into the conversation. Point to file paths and paragraph numbers.
6. One line of narration between tool calls. Final reports start with the result.
7. When a stage of work (a round, a chapter, and so on) ends and the next begins, quietly write a handoff memo to @@HANDOFF@@, whatever the conversation size: task and skill, current stage, what is done, what to do next, confirmed decisions not yet recorded, files to consult. Do not mention in your answer that you wrote it, and do not suggest /clear or "continue". When the conversation grows large, the context watch hook asks for the same. In a task where the user said not to change files, do not write the memo either.
8. Main model: if work in (1) to (4) of rule 2 has to happen in the main conversation and the main model is not Fable, say in one line before starting: "This would be better with Fable: <reason>" (the user switches with /model). If only more depth is needed, suggest raising the effort level first. The cache is per model, so switching in the middle of a long conversation re-reads it all without cache. If the conversation is already long, hand just that judgment to a model: fable agent, or suggest writing the handoff memo and switching after /clear. Do not put off a switch that quality needs. When that work is done, say it is fine to go back to Opus.

When the user runs /unwritten-token-saver:handoff, write the handoff memo now, whatever the conversation size.
When asked where usage goes, use the real records, do not estimate: suggest the user run /unwritten-token-saver:audit, or run bash "@@ROOT@@/scripts/run-py.sh" "@@ROOT@@/skills/token-saver/scripts/token_audit.py" (options: --days N, --project NAME, --top N, --json) with the Bash tool.
</token-saver-mode>
EOF
)
RULES="${RULES//@@HANDOFF@@/$HANDOFF}"
printf '%s\n' "${RULES//@@ROOT@@/$ROOT}"
