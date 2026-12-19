import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from longhand.adapters import load_claude, load_codex, load_markdown, load_opencode
from longhand.autopsy import (
    build_retrieval_context,
    corpus_summary,
    render_agents_patch_md,
    run_autopsy,
    verify_autopsy,
)
from longhand.html_report import render_html
from longhand.savant import Reply


SAMPLE_CORPUS = (
    "# Session 2026-05-14 10:15 · auth middleware · 20260514_101500_aaaa1111\n"
    "[hermes · sonnet · C:/proj/app]\n"
    "H: stop force pushing to main, always open a pull request instead\n"
    "A: Understood, I will use feature branches and PRs.\n"
    "~ terminal: git checkout -b fix/auth\n\n"
    "# Session 2026-07-03 14:20 · release deploy · 20260703_142000_bbbb2222\n"
    "[claude-code · claude-opus · C:/proj/app]\n"
    "H: you pushed directly to main again, revert that commit right now\n"
    "A: Reverted and opened PR #42.\n"
    "~ bash: git revert HEAD\n\n"
    "# Session 2026-09-18 09:00 · billing refactor · 20260918_090000_cccc3333\n"
    "[codex · gpt-5 · C:/proj/app]\n"
    "H: let us start migrating the billing worker to SQLite queues\n"
    "A: Created draft schema in billing_queue.sql.\n"
)


class FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def chat(self, system, user, max_tokens=8000, temperature=None, retries=3):
        self.calls.append((system, user, max_tokens))
        payload = self._responses.pop(0)
        return Reply(
            text=json.dumps(payload),
            usage={"prompt_tokens": len(user) // 4, "completion_tokens": 200},
            finish_reason="stop",
            seconds=1.2,
            attempts=1,
        )


class TestAdapters(unittest.TestCase):
    def test_claude_adapter_parses_jsonl(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "sess1.jsonl")
            rows = [
                {"type": "ai-title", "aiTitle": "Fix auth bug", "sessionId": "abc12345"},
                {
                    "type": "user",
                    "sessionId": "abc12345",
                    "timestamp": "2026-06-01T12:00:00Z",
                    "cwd": "/repo",
                    "message": {"role": "user", "content": "<local-command-caveat>ignore</local-command-caveat>fix the login test"},
                },
                {
                    "type": "assistant",
                    "sessionId": "abc12345",
                    "timestamp": "2026-06-01T12:00:05Z",
                    "message": {
                        "role": "assistant",
                        "model": "claude-sonnet",
                        "content": [
                            {"type": "text", "text": "Checking tests."},
                            {"type": "tool_use", "name": "Bash", "input": {"command": "pytest"}},
                        ],
                    },
                },
            ]
            with open(fp, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
            ss = load_claude(td)
            self.assertEqual(len(ss), 1)
            self.assertEqual(ss[0].title, "Fix auth bug")
            self.assertEqual(ss[0].source, "claude-code")
            self.assertEqual(ss[0].messages[0].content, "fix the login test")
            self.assertIn("pytest", ss[0].messages[1].tool_calls)

    def test_codex_adapter_parses_jsonl(self):
        with tempfile.TemporaryDirectory() as td:
            fp = os.path.join(td, "rollout-1.jsonl")
            rows = [
                {"type": "session_meta", "timestamp": "2026-08-02T10:00:00Z", "payload": {"id": "cx99", "cwd": "/work"}},
                {
                    "type": "response_item",
                    "timestamp": "2026-08-02T10:00:01Z",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "add a smoke test for the CLI"}],
                    },
                },
                {
                    "type": "response_item",
                    "timestamp": "2026-08-02T10:00:04Z",
                    "payload": {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "Added test_cli.py."}],
                    },
                },
            ]
            with open(fp, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
            ss = load_codex(td)
            self.assertEqual(len(ss), 1)
            self.assertEqual(ss[0].source, "codex")
            self.assertEqual(len(ss[0].messages), 2)

    def test_opencode_adapter_parses_sqlite(self):
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "opencode.db")
            con = sqlite3.connect(db)
            con.execute("create table session (id text, title text, directory text, model text, time_created integer)")
            con.execute("create table message (id text, session_id text, time_created integer, data text)")
            con.execute("create table part (id text, message_id text, session_id text, time_created integer, data text)")
            con.execute("insert into session values ('ses_1', 'Refactor API', '/api', 'savant', 1780000000000)")
            con.execute("insert into message values ('m1', 'ses_1', 1780000001000, ?)", (json.dumps({"role": "user"}),))
            con.execute("insert into part values ('p1', 'm1', 'ses_1', 1780000001000, ?)", (json.dumps({"type": "text", "text": "split routes.py"}),))
            con.commit()
            con.close()
            ss = load_opencode(db)
            self.assertEqual(len(ss), 1)
            self.assertEqual(ss[0].source, "opencode")
            self.assertEqual(ss[0].messages[0].content, "split routes.py")

    def test_markdown_adapter_extracts_dates(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "2026-06-12-notes.md"), "w", encoding="utf-8") as f:
                f.write("Need to stop rewriting the same config script every Friday.")
            ss = load_markdown(td)
            self.assertEqual(len(ss), 1)
            self.assertEqual(ss[0].source, "journal")
            self.assertEqual(ss[0].when.strftime("%Y-%m-%d"), "2026-06-12")


class TestAutopsyVerification(unittest.TestCase):
    def test_verify_distinguishes_verified_wrong_session_and_fabricated(self):
        raw = {
            "headline": "Main branch pushes keep recurring",
            "executive_summary": "Summary.",
            "friction_loops": [
                {
                    "id": "loop_1",
                    "title": "Direct pushes to main",
                    "severity": "high",
                    "occurrences_est": "2 sessions",
                    "summary": "Agent pushed directly to main twice.",
                    "proposed_rule": "Never push directly to main; always use a PR.",
                    "evidence": [
                        {
                            "session_id": "20260514_101500_aaaa1111",
                            "date": "2026-05-14",
                            "quote": "stop force pushing to main, always open a pull request instead",
                        },
                        {
                            "session_id": "20260703_142000_bbbb2222",
                            "date": "2026-07-03",
                            "quote": "you pushed directly to main again, revert that commit right now",
                        },
                        {
                            # Real quote, wrong session ID!
                            "session_id": "20260514_101500_aaaa1111",
                            "date": "2026-09-18",
                            "quote": "let us start migrating the billing worker to SQLite queues",
                        },
                        {
                            # Fabricated quote!
                            "session_id": "20260703_142000_bbbb2222",
                            "date": "2026-07-03",
                            "quote": "please delete the entire production database immediately",
                        },
                    ],
                }
            ],
            "abandoned_threads": [],
            "contradictions_and_drift": [],
            "blind_spots": [],
            "agents_md_patch": {
                "filename": "AGENTS.md",
                "intro": "Compiled rules.",
                "sections": [
                    {
                        "heading": "Git",
                        "rules": [
                            {
                                "rule": "Never push to main",
                                "why": "Happened twice",
                                "session_ids": ["20260514_101500_aaaa1111", "nonexistent_id"],
                            }
                        ],
                    }
                ],
            },
        }
        v = verify_autopsy(raw, SAMPLE_CORPUS)
        ev = v["friction_loops"][0]["evidence"]
        self.assertEqual(ev[0]["status"], "verified")
        self.assertEqual(ev[1]["status"], "verified")
        self.assertEqual(ev[2]["status"], "wrong_session")
        self.assertEqual(ev[2]["actual_session_id"], "20260918_090000_cccc3333")
        self.assertEqual(ev[3]["status"], "unverified")

        metrics = v["verification"]
        self.assertEqual(metrics["verified"], 2)
        self.assertEqual(metrics["wrong_session"], 1)
        self.assertEqual(metrics["unverified"], 1)
        self.assertEqual(metrics["multi_session_verified_loops"], 1)
        self.assertEqual(metrics["patch_citations_valid"], 1)
        self.assertEqual(metrics["patch_citations_total"], 2)

    def test_end_to_end_run_and_html_render(self):
        fake_json = {
            "headline": "Repeated branch hygiene failures across </script> tests",
            "executive_summary": "Two agents pushed directly to main.",
            "friction_loops": [
                {
                    "id": "l1",
                    "title": "Direct pushes to main",
                    "severity": "high",
                    "occurrences_est": "2 sessions",
                    "summary": "Repeated main pushes.",
                    "proposed_rule": "Always open a PR.",
                    "evidence": [
                        {
                            "session_id": "20260514_101500_aaaa1111",
                            "date": "2026-05-14",
                            "quote": "stop force pushing to main, always open a pull request instead",
                        }
                    ],
                }
            ],
            "abandoned_threads": [],
            "contradictions_and_drift": [],
            "blind_spots": [],
            "agents_md_patch": {
                "filename": "AGENTS.md",
                "intro": "Compiled rules.",
                "sections": [
                    {
                        "heading": "Git",
                        "rules": [{"rule": "Use feature branches", "why": "Avoid main pushes", "session_ids": ["20260514_101500_aaaa1111"]}],
                    }
                ],
            },
        }
        client = FakeClient([fake_json, fake_json])
        payload = run_autopsy(SAMPLE_CORPUS, compare_retrieval=True, client=client)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(payload["meta"]["sessions"], 3)
        self.assertEqual(payload["full"]["verification"]["verified"], 1)

        md = render_agents_patch_md(payload)
        self.assertIn("## Git", md)
        self.assertIn("Use feature branches", md)

        html_out = render_html(payload)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("Longhand", html_out)
        # Ensure embedded JSON safely escaped </script>
        self.assertNotIn("across </script> tests", html_out)


class TestDemoGenerator(unittest.TestCase):
    def test_demo_corpus_is_deterministic_and_parseable(self):
        from longhand.demo import generate_demo_corpus
        from longhand.questions import parse

        c1 = generate_demo_corpus(seed=7, target_sessions=40, turns_per_session=2)
        c2 = generate_demo_corpus(seed=7, target_sessions=40, turns_per_session=2)
        self.assertEqual(c1, c2)
        idx = parse(c1)
        self.assertGreaterEqual(len(idx["sessions"]), 35)
        self.assertIn("Stop editing existing migration files", c1)


if __name__ == "__main__":
    unittest.main()
