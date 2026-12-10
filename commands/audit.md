---
description: Audit token usage from your real Claude Code records (by model, main vs. subagent, and project)
argument-hint: "[--project NAME] [--days N] [--json]"
allowed-tools: "Bash(bash:*)"
disable-model-invocation: true
---

<!-- Only the user can run this command: its arguments go into a shell line, so Claude must not fill them in.
     When Claude needs the audit itself, it runs the script through the Bash tool, which asks for permission as usual. -->

## Token usage audit

!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/run-py.sh" "${CLAUDE_PLUGIN_ROOT}/skills/token-saver/scripts/token_audit.py" $ARGUMENTS`

(If you see an error above saying Python could not be found, tell the user they need to install Python 3.)

Summarize the result above for the user, in the language they use.

- Start with total tokens and the estimated cost at list prices. On a subscription plan, add one line saying the amount is a comparison figure, not a bill.
- Give the split between the main conversation and subagents, and the split by model.
- From the subagent type × model table, name the two or three largest rows, and the estimated cost of delegations that named no model and inherited the main model. Do not count the "unknown" share as inherited.
- Give the share of input reused from cache, and what it would have cost without caching.
- Name the two or three heaviest sessions and projects.
- Suggest one or two ways to cut usage, grounded in the numbers. Never suggest downgrading the agent model of a protected skill (protected-skills.txt). Instead, if mechanical runs (running scripts) are on a higher model, suggest moving them to runner, and if research or tallying delegations outside protected skills inherited Fable, suggest setting model to opus.
- Do not copy the full tables back out.
