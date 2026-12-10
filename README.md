# unwritten-token-saver

A Claude Code plugin that cuts token usage without trading away accuracy.
It is an adaptation of [bryanvine/token-saver](https://github.com/bryanvine/token-saver) (MIT) by Unwritten.

## What it does

- **Cheap models for mechanical work only**: running scripts and checking tools (`runner`) and finding files (`scout`) go to Haiku agents. Judging and fixing stay with the main model.
- **Leaves accuracy-critical skills alone**: when a skill listed in `protected-skills.txt` is in use (for example a translation or review skill that needs full close reading and re-verification), that skill's instructions come before the saving rules. No model downgrades, no skipped re-reads or re-checks, no truncated validation output.
- **Explicit subagent models**: a subagent with no model inherits the main model, so research and tallying quietly run on an expensive model. The rules give a clear guide for choosing sonnet, opus or fable by kind of work.
- **Automatic session handoff**: when the conversation grows (250k tokens by default, then every 100k), Claude writes a handoff memo to `worklog/session-handoff.md`, and after `/clear` the memo is loaded into the new session automatically. Just say "continue". You can also write one on demand with `/unwritten-token-saver:handoff`.
- **Usage audit**: `/unwritten-token-saver:audit` reads your real transcripts and reports tokens and estimated list-price cost by model, by main conversation versus subagents, and by project. It only reads records and sends nothing anywhere.

## What Unwritten built

- **The whole session handoff feature**: the conversation size watch hook (`hooks/context_watch.py`), the hook that picks the memo up after `/clear` or compaction (`hooks/session_handoff.py`), the hand-off-now command (`commands/handoff.md`) and the handoff memo rules. None of this exists in the original.
- **Protected skill exception**: keeps the quality rules of the skills listed in `protected-skills.txt`.
- **Audit extensions**: subagent transcripts counted, main and subagent usage split, a subagent type × model table, an estimate of delegations that inherited the main model, and a main/subagent split per session.
- **Runner and tests**: `bin/run-py.sh`, which finds the right Python for the operating system, and the automated tests in `tests/`.

## Differences from the original

- A protected skill list (`protected-skills.txt`) and exception rules for those skills
- The `reader` agent was removed (its summary length limit could cut review issues)
- `runner` reports every error, leaving none out
- The audit script also counts subagent transcripts and shows a subagent type × model table and an "inherited the main model" estimate
- Two automatic session handoff hooks (`context_watch.py`, `session_handoff.py`)
- UTF-8 handling for the Windows console and non-ASCII paths

## Install

1. Download this repository and keep it in a fixed place (do not delete or move it after installing).
2. In Claude Code:
   ```
   /plugin marketplace add <path to the downloaded folder>
   /plugin install unwritten-token-saver@unwritten
   ```
3. Restart Claude Code.

If you already installed the original token-saver, remove it first, or the rules will be added twice:
`/plugin uninstall token-saver@bryanvine`

### Requirements

- Python 3 (standard library only)
- bash (built in on macOS and Linux; Git Bash on Windows)
- The hooks and the audit command run through `bin/run-py.sh`, which tries `py -3` (Windows), then `python3`, then `python`, so nothing needs changing per OS.

## Settings

- **Protected skills**: list skill names in `protected-skills.txt` in the plugin folder, one per line. Lines starting with `#` are ignored.
- **Handoff thresholds**: environment variables `UNWRITTEN_CTX_WARN` (default 250000) and `UNWRITTEN_CTX_STEP` (default 100000).
- **Handoff memo path**: environment variable `UNWRITTEN_HANDOFF_PATH` (default `worklog/session-handoff.md`, relative to the working folder; an absolute path also works). Example: `notes/handoff.md`
- **Rules added to every session**: `hooks/session-start.sh`. This block sits at the front of every session and is billed again at cache price, so keep it short.
- **Model price table**: `PRICES` in `skills/token-saver/scripts/token_audit.py`. These are list-price estimates; update them when prices change.

## Usage

- Nothing to do. The rules are added automatically at session start, after `/clear` and after compaction.
- Check usage: `/unwritten-token-saver:audit`, `/unwritten-token-saver:audit --days 7`, `/unwritten-token-saver:audit --project project-name`
- Hand off now: `/unwritten-token-saver:handoff`, or with something the memo must include: `/unwritten-token-saver:handoff apply the chapter 3 terminology decision`
- Delegate directly: "run the check script with runner", "find the latest manuscript file with scout"
- On a subscription plan, the audit's amounts are not a bill. Read them as a way to compare where usage went.

## Tests

```
bash tests/run-tests.sh
```

Checks the audit numbers (duplicate records dropped, main/subagent split, inherited delegations), the context watch, the handoff pickup, the session start rules and the config files. Your real `~/.claude` records are never touched; only temp folders are used.

## Limitations

- Claude Code does not let hooks run `/clear`, so it cannot be automated. The memo is written automatically, but you run `/clear` yourself.
- The subagent meta file format the audit script reads is observed, not documented. If Claude Code changes it, some rows may show as "unknown".

## Changelog

- **1.3.0**: first public release. All text in English. Protected skills moved to `protected-skills.txt`, automatic runs on macOS and Linux (`bin/run-py.sh`), configurable handoff memo path (`UNWRITTEN_HANDOFF_PATH`, default now `worklog/session-handoff.md`), the hand-off-now command, automated tests.
- **1.2.x**: effort level rules for protected skills; hooks read their input as UTF-8 (the handoff memo path broke in non-ASCII working folders).
- **1.2.0**: subagent model selection guide, main model switch guidance, 12,000-character limit on loading the handoff memo, subagent type × model table in the audit.
- **1.1.0**: automatic session handoff.

## License

MIT. The LICENSE file carries both the original token-saver copyright notice (Bryan Vine) and Unwritten's. See LICENSE for details.
