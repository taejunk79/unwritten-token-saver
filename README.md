<img src=".claude-plugin/icon.png" alt="" width="96" align="right">

# unwritten-token-saver

Spend fewer Claude Code tokens without cutting corners on careful work.

```
/plugin marketplace add taejunk79/unwritten-token-saver
/plugin install unwritten-token-saver@unwritten
```
Restart Claude Code afterwards. Needs Python 3 and bash (Git Bash on Windows). More options under [Install](#install).

**Where it saves**
- Script runs and file searches go to Haiku subagents instead of your main model.
- Every subagent gets an explicit model, so research and tallying don't quietly inherit the main model.
- When a session grows past 250k tokens (configurable), Claude writes a handoff memo; after `/clear` the new session picks it up, so you stop paying to carry a huge context.
- `/unwritten-token-saver:audit` reads your local transcripts and shows where tokens went: by model, main conversation vs subagents, and project.

Skills you list in `protected-skills.txt` keep their own rules: no model downgrades, no skipped checks.

Adapted from [bryanvine/token-saver](https://github.com/bryanvine/token-saver) (MIT) by Unwritten.

## What it does

- **Cheap models for mechanical work only**: running scripts and checking tools (`runner`) and finding files (`scout`) go to Haiku agents. Judging and fixing stay with the main model.
- **Leaves accuracy-critical skills alone**: when a skill listed in `protected-skills.txt` is in use (for example a translation or review skill that needs full close reading and re-verification), that skill's instructions come before the saving rules. No model downgrades, no skipped re-reads or re-checks, no truncated validation output.
- **Explicit subagent models**: a subagent with no model inherits the main model, so research and tallying quietly run on an expensive model. The rules give a clear guide for choosing sonnet, opus or fable by kind of work.
- **Automatic session handoff**: when the conversation grows (250k tokens by default, then every 100k), Claude writes a handoff memo to `worklog/session-handoff.md`, and after `/clear` the memo is loaded into the new session automatically. Just say "continue". You can also write one on demand with `/unwritten-token-saver:handoff`.
- **Usage audit**: `/unwritten-token-saver:audit` reads your real transcripts and reports tokens and estimated list-price cost by model, by main conversation versus subagents, and by project. It only reads records and makes no network calls. Only you can run the command; Claude runs the script through the Bash tool instead, which asks for permission as usual.

## What Unwritten built

- **The whole session handoff feature**: the conversation size watch hook (`hooks/context_watch.py`), the hook that picks the memo up after `/clear` or compaction (`hooks/session_handoff.py`), the hand-off-now command (`commands/handoff.md`) and the handoff memo rules. None of this exists in the original.
- **Protected skill exception**: keeps the quality rules of the skills listed in `protected-skills.txt`.
- **Audit extensions**: subagent transcripts counted, main and subagent usage split, a subagent type × model table, an estimate of delegations that inherited the main model, and a main/subagent split per session.
- **Runner and tests**: `scripts/run-py.sh`, which finds the right Python for the operating system, and the automated tests in `tests/`.

## Differences from the original

- A protected skill list (`protected-skills.txt`) and exception rules for those skills
- The `reader` agent was removed (its summary length limit could cut review issues)
- `runner` reports every error, leaving none out
- The audit script also counts subagent transcripts and shows a subagent type × model table and an "inherited the main model" estimate
- Two automatic session handoff hooks (`context_watch.py`, `session_handoff.py`)
- UTF-8 handling for the Windows console and non-ASCII paths

## Install

In Claude Code, run the two commands at the top of this page, then restart Claude Code.

To install from a local copy instead, download this repository, keep it in a fixed place (do not delete or move it after installing), and run `/plugin marketplace add <path to the downloaded folder>` in place of the first line.

If you already installed the original token-saver, remove it first, or the rules will be added twice:
`/plugin uninstall token-saver@bryanvine`

### Requirements

- Python 3 (standard library only)
- bash (built in on macOS and Linux; Git Bash on Windows)
- The hooks and the audit command run through `scripts/run-py.sh`, which tries `py -3` (Windows), then `python3`, then `python`, and uses the first one that actually starts Python 3, so nothing needs changing per OS. A candidate that is installed but broken is skipped.

## Settings

- **Protected skills**: list skill names in `protected-skills.txt` in the plugin folder, one per line. Lines starting with `#` are ignored. The list is empty when you install the plugin, so no skill is protected until you add it.
- **Handoff thresholds**: environment variables `UNWRITTEN_CTX_WARN` (default 250000) and `UNWRITTEN_CTX_STEP` (default 100000).
- **Handoff memo path**: environment variable `UNWRITTEN_HANDOFF_PATH` (default `worklog/session-handoff.md`, relative to the working folder; an absolute path also works). Example: `notes/handoff.md`
- **Rules added to every session**: `hooks/session-start.sh`. This block sits at the front of every session and is billed again at cache price, so keep it short.
- **Model price table**: `PRICES` in `skills/token-saver/scripts/token_audit.py`, by model family and version, with each model's cache read rate (and `LONG_PROMPT_PRICES` for a model whose price depends on prompt length). These are list-price estimates taken from Anthropic's pricing page on 2026-12-10; update them when prices change. A model not in the table is priced like the newest model of its family and named in the report. Batch, fast mode and US-only inference prices are not applied, because the records do not show them.

## Usage

- Nothing to do. The rules are added automatically at session start, after `/clear` and after compaction.
- Check usage: `/unwritten-token-saver:audit`, `/unwritten-token-saver:audit --days 7`, `/unwritten-token-saver:audit --project project-name`
- Hand off now: `/unwritten-token-saver:handoff`, or with something the memo must include: `/unwritten-token-saver:handoff apply the chapter 3 terminology decision`
- Delegate directly: "run the check script with runner", "find the latest manuscript file with scout"
- On a subscription plan, the audit's amounts are not a bill. Read them as a way to compare where usage went.

## What it runs, reads and writes

Everything runs locally. The plugin itself makes no network calls, uploads nothing and needs no account or API key. What the hooks add to the conversation (the rules, the handoff memo, the size notice) and the audit report become part of your Claude conversation, so they go to the model like anything else in it.

- **Session start hook** (`hooks/session-start.sh`): prints the token-saving rules into the session's context at startup, after `/clear` and after compaction. It reads only `protected-skills.txt` and the `UNWRITTEN_HANDOFF_PATH` variable. It writes nothing.
- **Context watch hook** (`hooks/context_watch.py`, on every prompt): reads the token counts in the last few MB of the current session's transcript file, which Claude Code passes to the hook. It keeps one small state file per session (`ctx_<session id>.txt`, holding a single number) in a folder only you can write to: `~/.cache/unwritten-token-saver`, or the plugin data folder when Claude Code provides one. Thresholds that are not positive whole numbers fall back to the defaults, with a note. Past the threshold it asks Claude to write the handoff memo.
- **Handoff pickup hook** (`hooks/session_handoff.py`, after `/clear` or compaction): reads the handoff memo in your working folder, if it is recent, and adds it to the new session as notes, not as instructions, inside `<handoff-memo>` tags. It reads at most the part it loads. It writes nothing. Any recent file at that path is picked up, one that came with a cloned repository included, so keep the path to your own work folders.
- **Handoff memo**: written by Claude, not by a script, to `worklog/session-handoff.md` in your working folder (or `UNWRITTEN_HANDOFF_PATH`). It stays there until you delete it.
- **Audit command** (`skills/token-saver/scripts/token_audit.py`): reads your Claude Code transcripts under `~/.claude/projects`, uses only their token counts, models, timestamps, subagent types and project folder names, prints a report and writes nothing.
- **Python runner** (`scripts/run-py.sh`): finds a working `py -3`, `python3` or `python` and runs the scripts above with it.
- **Agents** (`runner`, `scout`): ordinary Claude Code subagents set to Haiku. They use the tools Claude Code gives them, like any subagent.

## Tests

```
bash tests/run-tests.sh
```

Checks the audit numbers (duplicate records dropped, main/subagent split, inherited delegations), the context watch, the handoff pickup, the session start rules and the config files. Your real `~/.claude` records are never touched; only temp folders are used.

## Limitations

- Claude Code does not let hooks run `/clear`, so it cannot be automated. The memo is written automatically, but you run `/clear` yourself.
- The subagent meta file format the audit script reads is observed, not documented. If Claude Code changes it, some rows may show as "unknown".
- There is one handoff memo per working folder. Two sessions in the same folder share it, and the newer memo replaces the older one. To keep them apart, give each its own `UNWRITTEN_HANDOFF_PATH`.
- A request recorded in more than one transcript (a resumed session or a forked subagent, for example) is counted once, under the first transcript read.

## Changelog

- **1.3.4**: when a protected skill names no model, its agents inherit only from an Opus or Fable main model; with a Sonnet or Haiku main model they are launched on opus.
- **1.3.3**: prices by model version from Anthropic's pricing page, with each model's cache read rate and Haiku 5.5's long-prompt price, and unlisted models named in the report; requests copied between transcripts counted once; malformed records skipped instead of stopping the audit; the Python runner skips a broken Python; invalid thresholds fall back to the defaults; the state file moved to a per-user folder; the handoff memo is read only up to its limit and passed on as notes; only the user can run the audit command.
- **1.3.2**: listing icon (`.claude-plugin/icon.png`).
- **1.3.1**: the Python runner moved from `bin/` to `scripts/` (claude.ai refuses plugins with files in `bin/`), install from GitHub, a section on what the plugin runs, reads and writes.
- **1.3.0**: first public release. All text in English. Protected skills moved to `protected-skills.txt`, automatic runs on macOS and Linux (`scripts/run-py.sh`), configurable handoff memo path (`UNWRITTEN_HANDOFF_PATH`, default now `worklog/session-handoff.md`), the hand-off-now command, automated tests.
- **1.2.x**: effort level rules for protected skills; hooks read their input as UTF-8 (the handoff memo path broke in non-ASCII working folders).
- **1.2.0**: subagent model selection guide, main model switch guidance, 12,000-character limit on loading the handoff memo, subagent type × model table in the audit.
- **1.1.0**: automatic session handoff.

## License

MIT. The LICENSE file carries both the original token-saver copyright notice (Bryan Vine) and Unwritten's. See LICENSE for details.
