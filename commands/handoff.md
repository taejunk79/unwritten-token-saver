---
description: Write the session handoff memo now (before /clear, whatever the conversation size)
argument-hint: "[anything the memo must include]"
allowed-tools: "Bash(echo:*)"
---

## Hand off now

Handoff memo path (relative to the working folder; an absolute path is used as is): !`echo "${UNWRITTEN_HANDOFF_PATH:-worklog/session-handoff.md}"`

What the user added: $ARGUMENTS

Write the session handoff memo to the path above now (overwrite it if it exists). Create the folder if it is missing.

Format (60 lines at most, in the language the user writes in):
- ## Task and skill
- ## Current stage (how far you got, the range already handled)
- ## Done (output file paths)
- ## Next (specific enough for a new session to start right away)
- ## Decisions confirmed this session that are not yet in the worklog or decision log
- ## Files to consult

Rules:
- If the user added anything, it must go in the memo.
- Do not copy manuscript, source or log text into the memo. Point to paths and locations.
- If a confirmed decision is missing from the worklog or decision log, record it there too.
- Do not interrupt parallel agent work that is still running.

When done, say only one or two lines: the memo path, and that after `/clear` the memo loads into the new session automatically, so the user only needs to say "continue".
