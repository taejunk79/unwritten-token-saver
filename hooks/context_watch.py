"""UserPromptSubmit hook: measure the current conversation size and, once it passes the threshold,
(1) have Claude write the session handoff memo automatically, and
(2) show a one-time conversation size notice at the top of the screen (Claude's answer gets no notice text).

The context size is read from the usage of the last response in the transcript.
Read-only, apart from one small state file per session in a folder only you can write to
(~/.cache/unwritten-token-saver, or CLAUDE_PLUGIN_DATA when Claude Code sets it). No network access.

Thresholds: environment variables UNWRITTEN_CTX_WARN (default 250000) and UNWRITTEN_CTX_STEP (default 100000)
Handoff memo path: environment variable UNWRITTEN_HANDOFF_PATH (default worklog/session-handoff.md, relative to
the working folder; an absolute path also works)
"""
import json
import os
import re
import sys
from pathlib import Path


def positive_int(name, default):
    """Read a positive whole number from an environment variable; anything else falls back to the default."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default, None
    try:
        value = int(raw.strip())
    except ValueError:
        value = 0
    if value <= 0:
        return default, f"{name}={raw!r} is not a positive whole number, so the default {default} is used."
    return value, None


WARN, WARN_PROBLEM = positive_int("UNWRITTEN_CTX_WARN", 250000)
STEP, STEP_PROBLEM = positive_int("UNWRITTEN_CTX_STEP", 100000)
TAIL_BYTES = 4 * 1024 * 1024
DEFAULT_HANDOFF = "worklog/session-handoff.md"


def handoff_path(cwd):
    p = Path(os.environ.get("UNWRITTEN_HANDOFF_PATH") or DEFAULT_HANDOFF).expanduser()
    return p if p.is_absolute() else Path(cwd) / p


def state_dir():
    """A per-user folder for the state file. The shared temp folder is not used, so another user
    cannot plant a link there that this hook would follow."""
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    d = Path(base) if base else Path.home() / ".cache" / "unwritten-token-saver"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def write_state(path, text):
    """Write the state file without following a link at its path."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    if path.is_symlink():
        path.unlink()
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)


def last_context_tokens(transcript):
    try:
        size = transcript.stat().st_size
        with open(transcript, "rb") as fh:
            fh.seek(max(0, size - TAIL_BYTES))
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return 0
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict) or rec.get("type") != "assistant" or rec.get("isSidechain"):
            continue
        msg = rec.get("message")
        u = msg.get("usage") if isinstance(msg, dict) else None
        if not isinstance(u, dict):
            continue
        n = sum(v for v in (u.get("input_tokens"), u.get("cache_read_input_tokens"),
                            u.get("cache_creation_input_tokens"))
                if isinstance(v, int) and not isinstance(v, bool))
        if n:
            return n
    return 0


def save_level(state_file, level):
    if state_file is None:
        return
    try:
        write_state(state_file, str(level))
    except OSError:
        pass


def main():
    try:
        # Claude Code sends UTF-8. Reading it with the Windows default code page breaks non-ASCII paths (1.2.1).
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    except (json.JSONDecodeError, ValueError):
        return
    if not isinstance(data, dict):
        return
    tp = data.get("transcript_path")
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id") or "unknown"))[:100]
    if not tp:
        return
    ctx = last_context_tokens(Path(tp))
    if not ctx:
        return
    try:
        state_file = state_dir() / f"ctx_{sid}.txt"
    except OSError:
        state_file = None
    try:
        last_level = int(state_file.read_text()) if state_file else 0
    except (OSError, ValueError):
        last_level = 0
    level = WARN + ((ctx - WARN) // STEP) * STEP if ctx >= WARN else 0
    if level < last_level:
        # The conversation shrank (compaction, for example): drop the level to the current size so it warns again as it grows.
        save_level(state_file, level)
        return
    if level == 0 or level == last_level:
        return
    save_level(state_file, level)

    k = ctx // 1000
    cwd = data.get("cwd") or "."
    handoff = str(handoff_path(cwd))
    context = (
        f"[Context watch] The conversation is now about {k}k tokens, and every request re-reads all of it.\n"
        "Before handling the user's current request, first write the session handoff memo to this path "
        "(overwrite it if it exists):\n"
        f"  {handoff}\n"
        "Format (60 lines at most, in the language the user writes in): ## Task and skill / "
        "## Current stage (round, part or chapter, the range of paragraphs handled) / "
        "## Done (output file paths) / ## Next (specific enough to start right away) / "
        "## Decisions confirmed this session that are not yet in the worklog or decision log / "
        "## Files to consult.\n"
        "If a confirmed decision is missing from the worklog or decision log, record it there too. "
        "Do not copy manuscript or source text into the memo.\n"
        "But if the user said not to change files in this task, write neither the memo nor the logs, "
        "and just handle the request.\n"
        "Write the memo quietly. Do not add to your answer that you wrote it, and do not suggest /clear or "
        "'continue'. Then handle the request as usual. Do not interrupt parallel agent work that is still running."
    )
    notice = f"The conversation is {k}k tokens. Saving a handoff memo and running /clear will cut cost a lot."
    problems = " ".join(p for p in (WARN_PROBLEM, STEP_PROBLEM) if p)
    if problems:
        notice += " (unwritten-token-saver: " + problems + ")"
    print(json.dumps({
        "systemMessage": notice,
        "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context},
    }, ensure_ascii=True))


if __name__ == "__main__":
    main()
