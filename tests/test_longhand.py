import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from longhand import corpus as C
from longhand.questions import Q, check_cited, check_scored, parse
from longhand.retrieval import BM25, Retriever, chunk_corpus
from longhand.scaffold import operator_text, tool_diary
from longhand.store import Message, Session


def mk(messages, sid="20260101_000000_aaa", title="t", cwd=None, source="cli"):
    s = Session(id=sid, started_at=1767225600.0, title=title, model="m", cwd=cwd, source=source)
    for i, (role, content) in enumerate(messages):
        s.messages.append(Message(id=i, role=role, content=content, tool_name=None, timestamp=float(i)))
    return s


class TestScaffold(unittest.TestCase):
    def test_cloudroom_wrapper_keeps_the_human_text(self):
        raw = ("<system_instructions>\nYou are working inside Cloudroom...\n</system_instructions>\n"
               "Create a Local loop for this repo that runs every weekday at 9am")
        self.assertEqual(operator_text(raw), "Create a Local loop for this repo that runs every weekday at 9am")

    def test_game_loop_is_not_a_human_turn(self):
        self.assertIsNone(operator_text("You are Boby, a young trainer in the Pokémon world (FireRed).\nORIGIN..."))

    def test_retry_nag_is_not_a_human_turn(self):
        self.assertIsNone(operator_text("You just executed tool calls but returned an empty response."))
        self.assertIsNone(operator_text("This is a connection check. Reply with the single word OK."))
        self.assertIsNone(operator_text("rewrite your last message to be more concise and clear"))

    def test_plain_turn_is_kept_verbatim(self):
        self.assertEqual(operator_text("rebase and land it"), "rebase and land it")

    def test_buzz_wrapper_yields_its_content_lines(self):
        raw = ("[Base]\nYou are operating inside the Buzz platform...\n"
               "[Buzz event: @mention]\nContent: yo, you alive? What you running?\nTags: []")
        self.assertEqual(operator_text(raw), "yo, you alive? What you running?")

    def test_channel_prefix_is_stripped(self):
        self.assertEqual(operator_text("[Kamz D Luffy] hey"), "hey")

    def test_tool_diary_summarises_a_call(self):
        calls = '[{"function": {"name": "terminal", "arguments": "{\\"command\\": \\"git status --short\\"}"}}]'
        self.assertEqual(tool_diary(calls), ["terminal: git status --short"])

    def test_tool_diary_survives_bad_json(self):
        self.assertEqual(tool_diary("not json"), [])


class TestCorpus(unittest.TestCase):
    def test_game_session_is_dropped(self):
        game = mk([("user", "You are Boby, a young trainer"), ("assistant", "hi")], sid="g")
        work = mk([("user", "hello"), ("assistant", "hi there")], sid="w")
        c = C.build([game, work])
        self.assertEqual(c.sessions, ["w"])
        self.assertEqual(c.stats["sessions_game_dropped"], 1)

    def test_transcript_shape(self):
        s = mk([("user", "fix the lock"), ("assistant", "Done."), ("tool", "LOCKED")], cwd="C:\\Users\\x\\proj")
        text, info = C.render_session(s)
        self.assertIn("# Session 2026-01-01", text)
        self.assertIn("H: fix the lock", text)
        self.assertIn("A: Done.", text)
        self.assertEqual(info["human_turns"], 1)

    def test_machine_rows_are_counted_as_dropped(self):
        s = mk([("user", "You just executed tool calls but returned an empty response."), ("assistant", "ok")])
        c = C.build([s])
        self.assertEqual(c.stats["machine_rows_dropped"], 1)


class TestRetrieval(unittest.TestCase):
    corpus = ("# Session 2026-05-01 10:00 · A · s1\nH: the dashboard is locked\nA: ok\n\n"
              "# Session 2026-05-02 10:00 · B · s2\nH: rebase and land it\nA: done\n\n")

    def test_chunks_keep_session_ids(self):
        ps = chunk_corpus(self.corpus, 500)
        self.assertEqual([p.session_id for p in ps], ["s1", "s2"])

    def test_bm25_finds_the_right_session(self):
        r = Retriever(self.corpus, 500)
        self.assertEqual(r.search("dashboard locked", 1)[0].session_id, "s1")
        self.assertEqual(r.search("rebase land", 1)[0].session_id, "s2")

    def test_bm25_rejects_unrelated_query(self):
        r = Retriever(self.corpus, 500)
        self.assertEqual(r.search("quantum chromodynamics", 3), [])


class TestQuestions(unittest.TestCase):
    corpus = ("# Session 2026-05-14 23:02 · greeting · 20260514_230246_41111736\n"
              "H: hey franky\nA: hello\n\n"
              "# Session 2026-05-16 09:00 · fix · 20260516_090000_bbbbbbbbb\n"
              "H: stop creating that file, I already told you\nA: removed it\n")

    def test_parse_indexes_sessions_and_human_turns(self):
        idx = parse(self.corpus)
        self.assertEqual(len(idx["sessions"]), 2)
        self.assertEqual(idx["human"][0], ("2026-05-14", "hey franky"))

    def test_scored_check_needs_all_requirements(self):
        q = Q("x", "p", "scored", needs=[[r"\b2\b"], [r"2026-05"]])
        self.assertTrue(check_scored(q, "2 sessions; 2026-05")[0])
        self.assertFalse(check_scored(q, "2 sessions")[0])

    def test_cited_rejects_a_quote_that_is_not_in_the_transcript(self):
        q = Q("y", "p", "cited")
        ok, why = check_cited(q, 'I said "delete the entire workspace folder" in 20260516_090000_bbbbbbbbb', self.corpus)
        self.assertFalse(ok)

    def test_cited_accepts_a_real_quote_and_session(self):
        q = Q("y", "p", "cited")
        ok, why = check_cited(q, 'I said "stop creating that file, I already told you" in 20260516_090000_bbbbbbbbb', self.corpus)
        self.assertTrue(ok, why)

    def test_cited_rejects_unknown_session_id(self):
        q = Q("y", "p", "cited")
        ok, why = check_cited(q, 'I said "stop creating that file, I already told you" in 20990101_000000_deadbeef0', self.corpus)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
