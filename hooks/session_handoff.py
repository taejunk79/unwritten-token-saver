"""SessionStart hook (after /clear or compaction): if the handoff memo in the working folder
(default worklog/session-handoff.md, configurable with the UNWRITTEN_HANDOFF_PATH environment variable)
was written in the last 24 hours (2 hours after compaction), add its contents to the new session's context.
Over 12,000 characters, only the start is added, with a truncation marker and the original path.
So after /clear, saying "continue" is enough to pick up where you left off. Read-only.
"""
import json
import os
import sys
import time
from pathlib import Path

MAX_CHARS = 12000
MAX_AGE = 24 * 3600          # after /clear
MAX_AGE_COMPACT = 2 * 3600   # after compaction: only a fresh memo (so an old stage memo does not mix with the new summary)
DEFAULT_HANDOFF = "worklog/session-handoff.md"


def handoff_path(cwd):
    p = Path(os.environ.get("UNWRITTEN_HANDOFF_PATH") or DEFAULT_HANDOFF).expanduser()
    return p if p.is_absolute() else Path(cwd) / p


def main():
    try:
        # Claude Code sends UTF-8. Reading it with the Windows default code page breaks non-ASCII paths (1.2.1).
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    except (json.JSONDecodeError, ValueError):
        return
    source = data.get("source")
    if source not in ("clear", "compact"):
        return
    max_age = MAX_AGE_COMPACT if source == "compact" else MAX_AGE
    f = handoff_path(data.get("cwd") or ".")
    try:
        if time.time() - f.stat().st_mtime > max_age:
            return
        full = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    text = full[:MAX_CHARS]
    if len(full) > MAX_CHARS:
        text += (f"\n\n[Truncated: only the first {MAX_CHARS} of the memo's {len(full)} characters were loaded. "
                 f"Read the rest of {f} before continuing.]")
    context = (
        "[Session handoff] This is the handoff memo the previous session left. When the user says 'continue', "
        "start from 'Next'. If it disagrees with the worklog or decision log, follow the worklog or decision log. "
        "Do not read the memo back to the user before continuing.\n\n"
        + text
    )
    print(json.dumps({
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context},
    }, ensure_ascii=True))


if __name__ == "__main__":
    main()
