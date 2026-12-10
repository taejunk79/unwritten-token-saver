#!/usr/bin/env python3
"""token_audit: show token usage and estimated cost from your real Claude Code records.

Reads the usage blocks of assistant messages in the transcripts (*.jsonl, subagent transcripts
included) under ~/.claude/projects. Read-only: it writes and sends nothing. Standard library only.

Usage:
    py -3 token_audit.py   (Windows)
    python3 token_audit.py (macOS, Linux)
    Options: [--claude-dir DIR] [--project NAME-PART] [--days N] [--top N] [--json]

Based on bryanvine/token-saver (MIT). Changes in the Unwritten edition:
  - Counts subagent transcripts (jsonl in subfolders) too and splits main conversation from subagents
  - UTF-8 output so text and symbols do not break in the Windows console
  - 1.2.0: subagent type x model table, delegations that named no model and inherited the main
    model (estimated), main/subagent split per session, sessions grouped by full ID
"""

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# List prices in $/MTok: (input, output, cache read as a share of input).
# Source: Anthropic's pricing page (platform.claude.com/docs/en/about-claude/pricing), read 2026-12-10.
# Keyed by (family, major, minor); minor is None for ids such as claude-opus-4-20250514.
# Cache writes cost 1.25x (5 minutes) and 2x (1 hour) the input price on every model listed.
# Batch, fast mode and US-only inference change these prices; the audit cannot see them in the records.
# When prices change, update this table.
PRICES = {
    ("fable", 5, 2): (8.0, 40.0, 0.025),
    ("mythos", 5, 2): (8.0, 40.0, 0.025),
    ("fable", 5, 1): (10.0, 50.0, 0.025),
    ("mythos", 5, 1): (10.0, 50.0, 0.025),
    ("fable", 5, None): (10.0, 50.0, 0.1),
    ("mythos", 5, None): (10.0, 50.0, 0.1),
    ("opus", 5, 5): (4.0, 20.0, 0.05),
    ("opus", 5, None): (5.0, 25.0, 0.1),
    ("opus", 4, 8): (5.0, 25.0, 0.1),
    ("opus", 4, 7): (5.0, 25.0, 0.1),
    ("opus", 4, 6): (5.0, 25.0, 0.1),
    ("opus", 4, 5): (5.0, 25.0, 0.1),
    ("opus", 4, 1): (15.0, 75.0, 0.1),
    ("opus", 4, None): (15.0, 75.0, 0.1),
    ("sonnet", 5, 5): (2.0, 10.0, 0.05),
    ("sonnet", 5, None): (2.0, 10.0, 0.1),
    ("sonnet", 4, 6): (3.0, 15.0, 0.1),
    ("sonnet", 4, 5): (3.0, 15.0, 0.1),
    ("sonnet", 4, None): (3.0, 15.0, 0.1),
    ("haiku", 5, 5): (0.10, 0.50, 0.1),
    ("haiku", 4, 5): (1.0, 5.0, 0.1),
}
# Haiku 5.5 charges more for a request whose prompt (input + cache reads + cache writes) is over 100,000 tokens.
LONG_PROMPT_PRICES = {("haiku", 5, 5): (100_000, (0.50, 2.50, 0.1))}
LONG_SUFFIX = " (prompt >100k)"
# A model the table does not list is priced like the newest model of its family (or the newest Opus)
# and named in the report, so the estimate is never silently wrong.
FALLBACK = {
    "fable": ("fable", 5, 2), "mythos": ("mythos", 5, 2), "opus": ("opus", 5, 5),
    "sonnet": ("sonnet", 5, 5), "haiku": ("haiku", 5, 5),
}
CACHE_W5M_MULT = 1.25   # 5-minute cache write, relative to the input price
CACHE_W1H_MULT = 2.0    # 1-hour cache write
MODEL_RE = re.compile(r"(fable|mythos|opus|sonnet|haiku)-(\d{1,2})(?:-(\d{1,2})(?!\d))?(?!\d)")


def setup_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def model_key(model):
    """(family, major, minor) parsed from a model id, or None."""
    m = MODEL_RE.search((model or "").lower())
    if not m:
        return None
    return m.group(1), int(m.group(2)), (int(m.group(3)) if m.group(3) else None)


def price_for(model):
    """Return (input, output, cache read share, listed). listed is False for a model not in PRICES."""
    name = model or ""
    long_prompt = name.endswith(LONG_SUFFIX)
    if long_prompt:
        name = name[: -len(LONG_SUFFIX)]
    key = model_key(name)
    if key in PRICES:
        if long_prompt and key in LONG_PROMPT_PRICES:
            return (*LONG_PROMPT_PRICES[key][1], True)
        return (*PRICES[key], True)
    fam = re.search(r"fable|mythos|opus|sonnet|haiku", name.lower())
    fallback = FALLBACK[fam.group(0) if fam else "opus"]
    return (*PRICES[fallback], False)


def priced_model_name(model, usage):
    """Model name used for grouping: Haiku 5.5 requests over its prompt threshold are kept apart."""
    key = model_key(model)
    if key in LONG_PROMPT_PRICES:
        prompt = (num(usage.get("input_tokens")) + num(usage.get("cache_read_input_tokens"))
                  + num(usage.get("cache_creation_input_tokens")))
        if prompt > LONG_PROMPT_PRICES[key][0]:
            return model + LONG_SUFFIX
    return model


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def new_bucket():
    return {"input": 0, "output": 0, "cache_read": 0, "cache_w5m": 0, "cache_w1h": 0, "requests": 0}


def add_usage(bucket, usage):
    cc = usage.get("cache_creation")
    cc = cc if isinstance(cc, dict) else {}
    w5 = cc.get("ephemeral_5m_input_tokens")
    w1 = cc.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        w5, w1 = usage.get("cache_creation_input_tokens"), 0
    bucket["input"] += num(usage.get("input_tokens"))
    bucket["output"] += num(usage.get("output_tokens"))
    bucket["cache_read"] += num(usage.get("cache_read_input_tokens"))
    bucket["cache_w5m"] += num(w5)
    bucket["cache_w1h"] += num(w1)
    bucket["requests"] += 1


def merge(dst, src):
    for k in dst:
        dst[k] += src[k]


def cost_of(bucket, model):
    inp, out, cache_read_mult, _ = price_for(model)
    return (
        bucket["input"] / 1e6 * inp
        + bucket["output"] / 1e6 * out
        + bucket["cache_read"] / 1e6 * inp * cache_read_mult
        + bucket["cache_w5m"] / 1e6 * inp * CACHE_W5M_MULT
        + bucket["cache_w1h"] / 1e6 * inp * CACHE_W1H_MULT
    )


def nocache_cost_of(bucket, model):
    inp, out, _, _ = price_for(model)
    total_in = bucket["input"] + bucket["cache_read"] + bucket["cache_w5m"] + bucket["cache_w1h"]
    return total_in / 1e6 * inp + bucket["output"] / 1e6 * out


def total_tokens(b):
    return b["input"] + b["output"] + b["cache_read"] + b["cache_w5m"] + b["cache_w1h"]


def classify(path, projects_dir):
    """Return (project, session, kind). kind is main or subagent."""
    rel = path.relative_to(projects_dir).parts
    project = rel[0]
    if len(rel) == 2:  # projects/<project>/<session>.jsonl
        session = Path(rel[1]).stem
    else:               # projects/<project>/<session>/.../agent-*.jsonl
        session = rel[1]
    is_sub = any(p == "subagents" for p in rel[:-1]) or path.name.startswith("agent-") or len(rel) > 2
    return project, session, ("subagent" if is_sub else "main")


def agent_meta(path):
    """Read (type, model source) from the agent-*.meta.json next to a subagent transcript.
    Source: 'explicit' (the call or the agent definition set the model) / 'inherited' (no model in
    meta; estimated) / 'unknown' (no meta file). The meta format is observed, not documented."""
    meta = path.with_name(path.stem + ".meta.json")
    try:
        with open(meta, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return "(no type recorded)", "unknown"
    if not isinstance(d, dict):
        return "(no type recorded)", "unknown"
    atype = d.get("agentType") or "(no type)"
    if d.get("isFork") or atype == "fork":
        return atype, "explicit"   # a fork always runs on the main model (it cannot be chosen)
    return atype, ("explicit" if d.get("model") else "inherited")


def scan(claude_dir, project_filter, since):
    # Every table maps to a (model -> bucket) dict, so cost is computed exactly with each model's price.
    by_model, by_kind, by_project, by_session = {}, {}, {}, {}
    by_agent, by_session_kind, agent_runs = {}, {}, {}
    projects_dir = claude_dir / "projects"
    if not projects_dir.is_dir():
        sys.exit(f"error: folder {projects_dir} not found (check --claude-dir)")
    files = 0
    skipped = 0
    # One request can be recorded more than once: while streaming, and when a record is copied into
    # another transcript (a resumed session or a forked subagent, for example). Keep one record per
    # message id across all files: the one with the most output, and on a tie the first file read.
    # Main transcripts are read before subagent transcripts, so a copy is credited to the main one.
    seen = {}   # key -> (output_tokens, model, usage, file context)
    paths = sorted(projects_dir.rglob("*.jsonl"),
                   key=lambda p: (len(p.relative_to(projects_dir).parts) > 2, str(p)))
    for path in paths:
        project, session, kind = classify(path, projects_dir)
        if project_filter and project_filter.lower() not in project.lower():
            continue
        try:
            if since and datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc) < since:
                continue
        except OSError:
            continue
        files += 1
        skey = f"{project}/{session}"
        ctx = {"kind": kind, "project": project, "skey": skey,
               "akey": agent_meta(path) if kind == "subagent" else None}
        records = 0
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(rec, dict) or rec.get("type") != "assistant":
                        continue
                    msg = rec.get("message")
                    usage = msg.get("usage") if isinstance(msg, dict) else None
                    if not isinstance(usage, dict) or not usage:
                        if isinstance(msg, dict) and "usage" in msg:
                            skipped += 1
                        continue
                    if since:
                        ts = rec.get("timestamp")
                        if isinstance(ts, str):
                            try:
                                if datetime.fromisoformat(ts.replace("Z", "+00:00")) < since:
                                    continue
                            except ValueError:
                                pass
                    model = msg.get("model") if isinstance(msg.get("model"), str) else "unknown"
                    mid = msg.get("id") or rec.get("uuid")
                    # A record with no id can't be matched with another, so it counts on its own.
                    key = mid if isinstance(mid, str) and mid else f"{path}#{lineno}"
                    out = num(usage.get("output_tokens"))
                    records += 1
                    prev = seen.get(key)
                    if prev is None or out > prev[0]:
                        seen[key] = (out, model, usage, ctx)
        except OSError:
            continue
        if kind == "subagent" and records:
            agent_runs[ctx["akey"]] = agent_runs.get(ctx["akey"], 0) + 1
    for _, model, usage, ctx in seen.values():
        if model == "<synthetic>":
            continue
        model = priced_model_name(model, usage)
        skey, kind = ctx["skey"], ctx["kind"]
        tables = [(by_model, None), (by_kind, kind), (by_project, ctx["project"]), (by_session, skey),
                  (by_session_kind, (skey, kind))]
        if ctx["akey"] is not None:
            tables.append((by_agent, ctx["akey"]))
        for table, key in tables:
            add_usage(table.setdefault(model if key is None else key, {}).setdefault(model, new_bucket()), usage)
    extra = {"by_agent": by_agent, "by_session_kind": by_session_kind, "agent_runs": agent_runs,
             "skipped": skipped}
    return by_model, by_kind, by_project, by_session, files, extra


def table_cost(models):
    return sum(cost_of(b, m) for m, b in models.items())


def table_bucket(models):
    tot = new_bucket()
    for b in models.values():
        merge(tot, b)
    return tot


def fmt_tok(n):
    if n >= 1e9:
        return f"{n / 1e9:.2f}B"
    if n >= 1e6:
        return f"{n / 1e6:.1f}M"
    if n >= 1e3:
        return f"{n / 1e3:.0f}k"
    return str(n)


def main():
    setup_stdout()
    ap = argparse.ArgumentParser(description="Claude Code token usage audit")
    ap.add_argument("--claude-dir", default=str(Path.home() / ".claude"))
    ap.add_argument("--project", help="filter by part of a project folder name")
    ap.add_argument("--days", type=int, default=30, help="last N days (default 30, 0 for all)")
    ap.add_argument("--top", type=int, default=10, help="how many heavy sessions to show")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()

    since = datetime.now(timezone.utc) - timedelta(days=args.days) if args.days else None
    by_model, by_kind, by_project, by_session, files, extra = scan(
        Path(args.claude_dir).expanduser(), args.project, since
    )

    models_flat = {m: next(iter(t.values())) for m, t in by_model.items()}
    total_cost = table_cost(models_flat)
    nocache_cost = sum(nocache_cost_of(b, m) for m, b in models_flat.items())
    tot = table_bucket(models_flat)
    total_input = tot["input"] + tot["cache_read"] + tot["cache_w5m"] + tot["cache_w1h"]
    reused = tot["cache_read"] / total_input if total_input else 0.0
    grand = total_tokens(tot)

    unlisted = sorted(m for m in models_flat if not price_for(m)[3])

    def ranked(table):
        return sorted(table.items(), key=lambda kv: -table_cost(kv[1]))

    if args.as_json:
        def summarize(table):
            return {k: {**table_bucket(v), "cost_usd": round(table_cost(v), 2),
                        "models": sorted(v)} for k, v in ranked(table)}
        print(json.dumps({
            "files_scanned": files,
            "unlisted_price_models": unlisted,
            "records_skipped": extra["skipped"],
            "totals": tot,
            "reused_input_share": round(reused, 4),
            "estimated_cost_usd": round(total_cost, 2),
            "cost_without_caching_usd": round(nocache_cost, 2),
            "by_model": summarize(by_model),
            "by_kind": summarize(by_kind),
            "by_project": summarize(by_project),
            "by_agent": [
                {"agent": a, "model_source": src, "runs": extra["agent_runs"].get((a, src), 0),
                 **table_bucket(v), "cost_usd": round(table_cost(v), 2), "models": sorted(v)}
                for (a, src), v in ranked(extra["by_agent"])],
            "top_sessions": dict(list(summarize(by_session).items())[: args.top]),
        }, indent=2, ensure_ascii=False))
        return

    window = f"last {args.days} days" if args.days else "all time"
    print(f"Token audit — {window}, {files} transcript files"
          + (f", project~'{args.project}'" if args.project else ""))
    if not files or not grand:
        print("No matching records.")
        return

    print()
    print(f"{'model':<24}{'requests':>9}{'input':>9}{'output':>9}{'cache rd':>10}{'cache wr':>10}{'est. cost':>11}")
    for m, t in ranked(by_model):
        b = next(iter(t.values()))
        wr = b["cache_w5m"] + b["cache_w1h"]
        print(f"{m[:23]:<24}{b['requests']:>9}{fmt_tok(b['input']):>9}{fmt_tok(b['output']):>9}"
              f"{fmt_tok(b['cache_read']):>10}{fmt_tok(wr):>10}{'$' + format(cost_of(b, m), '.2f'):>11}")

    if unlisted:
        print(f"  Not on the price list, priced like the newest model of the same family: {', '.join(unlisted)}")
    if extra["skipped"]:
        print(f"  Skipped {extra['skipped']} records whose usage could not be read")

    print()
    labels = {"main": "main", "subagent": "subagents"}
    for kind, t in ranked(by_kind):
        b = table_bucket(t)
        share = total_tokens(b) / grand
        mods = ", ".join(sorted(t))
        print(f"{labels.get(kind, kind):<10} tokens {share:6.1%}  est. ${table_cost(t):,.2f}  ({mods})")

    if extra["by_agent"]:
        print()
        print("Subagent type x model (by estimated cost, top 12):")
        rows = []
        for (atype, src), t in extra["by_agent"].items():
            for m, b in t.items():
                rows.append((cost_of(b, m), atype, m, src, b["requests"]))
        for c, atype, m, src, reqs in sorted(rows, reverse=True)[:12]:
            print(f"  {'$' + format(c, ',.2f'):>11}  {atype[:34]:<35}{m[:22]:<23}{src:<10} {reqs} requests")
        inherited = {}
        unknown = 0.0
        for (atype, src), t in extra["by_agent"].items():
            for m, b in t.items():
                if src == "inherited":
                    inherited[m] = inherited.get(m, 0.0) + cost_of(b, m)
                elif src == "unknown":
                    unknown += cost_of(b, m)
        if inherited:
            parts = ", ".join(f"{m} ${c:,.2f}" for m, c in sorted(inherited.items(), key=lambda kv: -kv[1]))
            print(f"  Delegations that named no model and inherited the main model (estimated): {parts}")
        if unknown:
            print(f"  Type and model source unknown (no meta): ${unknown:,.2f}, not counted as inherited")
        print("  (agent runs: "
              + ", ".join(f"{a}[{src}] {n}" for (a, src), n in sorted(extra["agent_runs"].items(), key=lambda kv: -kv[1])[:6])
              + ")")

    print()
    print(f"Input reused from cache:  {reused:.1%} of all input")
    print(f"Estimated cost (list):    ${total_cost:,.2f}")
    print(f"Without caching:          ${nocache_cost:,.2f}  (cache saved about ${nocache_cost - total_cost:,.2f})")

    print()
    print("By project:")
    for p, t in ranked(by_project)[:8]:
        print(f"  {'$' + format(table_cost(t), '.2f'):>10}  {p}")

    print()
    print(f"Top {args.top} heaviest sessions:")
    for s, t in ranked(by_session)[: args.top]:
        b = table_bucket(t)
        proj, _, sid = s.rpartition("/")
        mt = extra["by_session_kind"].get((s, "main"), {})
        st = extra["by_session_kind"].get((s, "subagent"), {})
        split = (f"main ${table_cost(mt):,.2f}, {table_bucket(mt)['requests']} req / "
                 f"sub ${table_cost(st):,.2f}, {table_bucket(st)['requests']} req")
        print(f"  {'$' + format(table_cost(t), '.2f'):>10}  {proj}/{sid[:8]}  ({', '.join(sorted(t))}, {split})")


if __name__ == "__main__":
    main()
