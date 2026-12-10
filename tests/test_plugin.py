"""Automated tests for unwritten-token-saver (standard library only).

Run from the plugin folder:
    python3 -m unittest discover -s tests -v      (macOS, Linux)
    py -3 -m unittest discover -s tests -v        (Windows)
or bash tests/run-tests.sh

Your real ~/.claude records are never touched. Every transcript and memo is created in a temp folder.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "skills" / "token-saver" / "scripts" / "token_audit.py"
CONTEXT_WATCH = ROOT / "hooks" / "context_watch.py"
SESSION_HANDOFF = ROOT / "hooks" / "session_handoff.py"
SESSION_START = ROOT / "hooks" / "session-start.sh"
RUN_PY = ROOT / "scripts" / "run-py.sh"
BASH = shutil.which("bash")


def run(args, stdin=None, env=None, cwd=None):
    e = dict(os.environ)
    e.pop("UNWRITTEN_HANDOFF_PATH", None)
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    p = subprocess.run(args, input=(stdin or "").encode("utf-8"), capture_output=True,
                       env=e, cwd=cwd, timeout=60)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def assistant(msg_id, model, inp=0, out=0, cache_read=0, sidechain=False):
    return json.dumps({
        "type": "assistant",
        "isSidechain": sidechain,
        "timestamp": "2026-12-01T00:00:00Z",
        "message": {"id": msg_id, "model": model,
                    "usage": {"input_tokens": inp, "output_tokens": out,
                              "cache_read_input_tokens": cache_read}},
    })


class AuditTest(unittest.TestCase):
    """Audit script: main and subagent totals, streaming duplicates dropped, inherited model estimate."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        proj = cls.tmp / "projects" / "-work-demo"
        sub = proj / "sess1" / "subagents"
        sub.mkdir(parents=True)
        (proj / "sess1.jsonl").write_text("\n".join([
            # The same message recorded twice while streaming: only the one with larger output counts
            assistant("m1", "claude-opus-x", inp=1_000_000, out=10),
            assistant("m1", "claude-opus-x", inp=1_000_000, out=100_000),
            json.dumps({"type": "user", "message": {"content": "hi"}}),
        ]) + "\n", encoding="utf-8")
        (sub / "agent-a.jsonl").write_text(assistant("s1", "claude-haiku-x", inp=1_000_000) + "\n",
                                           encoding="utf-8")
        (sub / "agent-a.meta.json").write_text(json.dumps(
            {"agentType": "unwritten-token-saver:runner", "model": "haiku"}), encoding="utf-8")
        (sub / "agent-b.jsonl").write_text(assistant("s2", "claude-fable-x", inp=100_000) + "\n",
                                           encoding="utf-8")
        (sub / "agent-b.meta.json").write_text(json.dumps({"agentType": "general-purpose"}),
                                               encoding="utf-8")
        code, out, err = run([sys.executable, str(AUDIT), "--claude-dir", str(cls.tmp),
                              "--days", "0", "--json"])
        assert code == 0, err
        cls.report = json.loads(out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_files_and_totals(self):
        r = self.report
        self.assertEqual(r["files_scanned"], 3)
        self.assertEqual(r["totals"]["input"], 2_100_000)
        self.assertEqual(r["totals"]["output"], 100_000)   # duplicate record dropped
        self.assertEqual(r["totals"]["requests"], 3)

    def test_cost(self):
        # opus 5+2.5, haiku 1.0, fable 1.0
        self.assertAlmostEqual(self.report["estimated_cost_usd"], 9.5, places=2)

    def test_main_vs_subagent(self):
        kinds = self.report["by_kind"]
        self.assertAlmostEqual(kinds["main"]["cost_usd"], 7.5, places=2)
        self.assertAlmostEqual(kinds["subagent"]["cost_usd"], 2.0, places=2)

    def test_agent_model_source(self):
        rows = {(a["agent"], a["model_source"]): a for a in self.report["by_agent"]}
        self.assertIn(("unwritten-token-saver:runner", "explicit"), rows)
        self.assertIn(("general-purpose", "inherited"), rows)
        self.assertEqual(rows[("general-purpose", "inherited")]["models"], ["claude-fable-x"])

    def test_text_report(self):
        code, out, err = run([sys.executable, str(AUDIT), "--claude-dir", str(self.tmp), "--days", "0"])
        self.assertEqual(code, 0, err)
        self.assertIn("Subagent type x model", out)
        self.assertIn("inherited the main model", out)

    def test_missing_dir(self):
        code, _, err = run([sys.executable, str(AUDIT), "--claude-dir", str(self.tmp / "none")])
        self.assertNotEqual(code, 0)
        self.assertIn("not found", err)


class ContextWatchTest(unittest.TestCase):
    """Context watch hook: warns once per threshold step and asks for the handoff memo."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.sid = "test-" + uuid.uuid4().hex
        self.transcript = self.tmp / "t.jsonl"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        try:
            (Path(tempfile.gettempdir()) / f"unwritten_ctx_{self.sid}.txt").unlink()
        except OSError:
            pass

    def watch(self, ctx_tokens, env=None, sidechain_after=False):
        lines = [assistant("a", "claude-opus-x", inp=ctx_tokens)]
        if sidechain_after:
            lines.append(assistant("b", "claude-haiku-x", inp=999_999_999, sidechain=True))
        self.transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")
        payload = json.dumps({"transcript_path": str(self.transcript), "session_id": self.sid,
                              "cwd": str(self.tmp)}, ensure_ascii=False)
        code, out, err = run([sys.executable, str(CONTEXT_WATCH)], stdin=payload, env=env)
        self.assertEqual(code, 0, err)
        return json.loads(out) if out.strip() else None

    def test_below_threshold_silent(self):
        self.assertIsNone(self.watch(100_000))

    def test_over_threshold_once(self):
        first = self.watch(260_000)
        self.assertIsNotNone(first)
        self.assertIn("260k", first["systemMessage"])
        ctx = first["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(Path(self.tmp) / "worklog" / "session-handoff.md"), ctx)
        self.assertIsNone(self.watch(270_000))        # same step: no second warning
        self.assertIsNotNone(self.watch(360_000))     # next step (+100k)

    def test_sidechain_ignored(self):
        self.assertIsNone(self.watch(100_000, sidechain_after=True))

    def test_custom_handoff_path(self):
        out = self.watch(300_000, env={"UNWRITTEN_HANDOFF_PATH": "notes/handoff.md"})
        self.assertIn(str(Path(self.tmp) / "notes" / "handoff.md"),
                      out["hookSpecificOutput"]["additionalContext"])

    def test_custom_threshold(self):
        self.assertIsNotNone(self.watch(60_000, env={"UNWRITTEN_CTX_WARN": "50000"}))

    def test_bad_input_silent(self):
        code, out, _ = run([sys.executable, str(CONTEXT_WATCH)], stdin="not json")
        self.assertEqual((code, out.strip()), (0, ""))


class SessionHandoffTest(unittest.TestCase):
    """Handoff hook: only after /clear or compaction, only recent memos, truncation marker when long."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def memo(self, text, rel="worklog/session-handoff.md", age=0):
        f = self.tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        if age:
            t = time.time() - age
            os.utime(f, (t, t))
        return f

    def handoff(self, source, env=None):
        payload = json.dumps({"source": source, "cwd": str(self.tmp)}, ensure_ascii=False)
        code, out, err = run([sys.executable, str(SESSION_HANDOFF)], stdin=payload, env=env)
        self.assertEqual(code, 0, err)
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else None

    def test_clear_loads_memo(self):
        self.memo("## Next\nReview chapter 3")
        ctx = self.handoff("clear")
        self.assertIn("Review chapter 3", ctx)

    def test_startup_ignored(self):
        self.memo("memo")
        self.assertIsNone(self.handoff("startup"))

    def test_compact_only_recent(self):
        self.memo("old memo", age=3 * 3600)
        self.assertIsNone(self.handoff("compact"))
        self.assertIsNotNone(self.handoff("clear"))

    def test_too_old(self):
        self.memo("very old memo", age=25 * 3600)
        self.assertIsNone(self.handoff("clear"))

    def test_truncated(self):
        self.memo("x" * 13000)
        self.assertIn("Truncated", self.handoff("clear"))

    def test_custom_path(self):
        self.memo("memo elsewhere", rel="notes/handoff.md")
        self.assertIsNone(self.handoff("clear"))
        ctx = self.handoff("clear", env={"UNWRITTEN_HANDOFF_PATH": "notes/handoff.md"})
        self.assertIn("memo elsewhere", ctx)

    def test_non_ascii_memo(self):
        # Memos are often written in other languages; they must load intact (UTF-8 on every OS).
        text = "## Next\n\uac00\ub098\ub2e4 caf\u00e9"
        self.memo(text)
        self.assertIn(text, self.handoff("clear"))

    def test_no_memo(self):
        self.assertIsNone(self.handoff("clear"))


@unittest.skipIf(BASH is None, "bash not found, skipping shell hook tests")
class ShellTest(unittest.TestCase):
    """Session start hook and the Python runner."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / "hooks", self.tmp / "hooks")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, env=None):
        e = {"CLAUDE_PLUGIN_ROOT": str(self.tmp)}
        e.update(env or {})
        code, out, err = run([BASH, str(self.tmp / "hooks" / "session-start.sh")], env=e)
        self.assertEqual(code, 0, err)
        return out

    def test_rules_block(self):
        out = self.start()
        self.assertTrue(out.startswith("<token-saver-mode>"))
        self.assertTrue(out.rstrip().endswith("</token-saver-mode>"))
        self.assertIn("none listed yet", out)
        self.assertIn("handoff memo to worklog/session-handoff.md", out)

    def test_protected_skills(self):
        (self.tmp / "protected-skills.txt").write_text(
            "# comment\nskill-a\n\n  # indented comment\nskill-b   \n", encoding="utf-8")
        self.assertIn("protected skill (skill-a, skill-b)", self.start())

    def test_handoff_path_env(self):
        self.assertIn("handoff memo to notes/handoff.md",
                      self.start({"UNWRITTEN_HANDOFF_PATH": "notes/handoff.md"}))

    def test_run_py(self):
        code, out, err = run([BASH, str(RUN_PY), str(AUDIT), "--help"])
        self.assertEqual(code, 0, err)
        self.assertIn("--days", out)


class ManifestTest(unittest.TestCase):
    """Config files are valid JSON and hooks point at real files."""

    def test_json_files(self):
        for rel in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "hooks/hooks.json"):
            with open(ROOT / rel, encoding="utf-8") as fh:
                json.load(fh)

    def test_hook_targets_exist(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        for groups in hooks.values():
            for g in groups:
                for h in g["hooks"]:
                    for part in h["command"].split('"'):
                        if part.startswith("${CLAUDE_PLUGIN_ROOT}/"):
                            rel = part[len("${CLAUDE_PLUGIN_ROOT}/"):]
                            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_commands_exist(self):
        for name in ("audit.md", "handoff.md"):
            self.assertTrue((ROOT / "commands" / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
