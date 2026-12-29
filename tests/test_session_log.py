import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
import session_log
from model import Call
from naming import ASK

NOON = datetime(2030, 1, 2, 12, 0, tzinfo=timezone.utc)


class SessionLog(unittest.TestCase):
    def setUp(self):
        self.rows, self.now = [], NOON
        fake = patch.object(db, "call", self.call)
        fake.start()
        self.addCleanup(fake.stop)

    def call(self, method, table, query, rows=None, prefer=""):
        self.assertEqual(table, "messages")
        if method == "POST":
            for row in rows:
                self.rows.append({"call_id": None, "waiting": None, **row, "id": len(self.rows) + 1, "at": self.now.isoformat()})
            return [self.rows[-1]], {}
        self.assertEqual(method, "GET")          # nothing is ever changed or deleted
        mine = [row for row in self.rows if f"eq.{row['user_id']}" == query["user_id"]
                and row["id"] > int(query.get("id", "gt.0")[3:])
                and {"eq.summary": row["kind"] == "summary", "neq.summary": row["kind"] != "summary"}.get(query.get("kind"), True)]
        return (mine[::-1][:query["limit"]] if query["order"] == "id.desc" else mine[query["offset"]:]), {}

    def turn(self, text, *steps, user="me"):
        session, turn = session_log.begin(user, self.now)
        session_log.save(user, session, turn, "user", text)
        for kind, content, *more in steps:
            if kind == "call":
                session_log.save_call(user, session, turn, content)
            else:
                session_log.save(user, session, turn, kind, content, **(more[0] if more else {}))
        return session, turn

    def rows_of(self, session, user="me"):
        return [row for row in session_log.read_after(user, 0) if row["session_id"] == session]

    def test_a_session_ends_after_an_hour_of_silence(self):
        first, _ = self.turn("one")
        self.now += timedelta(minutes=59)
        self.assertEqual(self.turn("two"), (first, 2))
        self.now += timedelta(minutes=60)        # counted from the last message, not from the first
        self.assertEqual(self.turn("three"), (first, 3))
        self.now += timedelta(minutes=60, seconds=1)
        later, turn = self.turn("four")
        self.assertNotEqual(later, first)
        self.assertEqual((turn, len(self.rows)), (1, 4))

    def test_two_people_never_share_a_session(self):
        mine, _ = self.turn("mine")
        theirs, _ = self.turn("theirs", user="them")
        self.assertNotEqual(mine, theirs)
        self.assertEqual(self.rows_of(theirs), [])

    def test_the_model_sees_what_the_tool_said_but_not_its_old_thoughts(self):
        session, _ = self.turn("where was I?", ("reasoning", "hm"), ("call", Call("c1", "find_stops", {"start": "x"})),
                               ("tool_result", "a place with no name yet (stop 10)", {"call_id": "c1"}),
                               ("reply", "somewhere without a name"))
        talk = session_log.as_talk(self.rows_of(session))
        self.assertEqual([part["role"] for part in talk], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(json.loads(talk[1]["tool_calls"][0]["function"]["arguments"]), {"start": "x"})
        self.assertEqual((talk[1]["tool_calls"][0]["id"], talk[2]["tool_call_id"]), ("c1", "c1"))
        self.assertIn("stop 10", talk[2]["content"])
        self.assertNotIn("hm", [part["content"] for part in talk])
        self.assertEqual(len(self.rows), 5)      # but the log has it all

    def test_a_turn_that_broke_off_halfway(self):
        session, _ = self.turn("where was I?", ("call", Call("c1", "find_stops", {})))       # the server died here
        self.assertEqual(session_log.as_talk(self.rows_of(session)), [{"role": "user", "content": "where was I?"}])

    def test_unreadable_arguments_are_kept_and_can_be_sent(self):
        session, _ = self.turn("q", ("call", Call("c1", "find_stops", None)), ("tool_result", "Not looked up", {"call_id": "c1"}))
        self.assertEqual(session_log.as_talk(self.rows_of(session))[1]["tool_calls"][0]["function"]["arguments"], "{}")

    def test_a_question_to_me_counts_for_the_next_message_only(self):
        change = {"place": "p", "old": "A", "new": "B"}
        session, _ = self.turn("rename A to B", ("call", Call("c1", "rename_place", {})),
                               ("tool_result", f"Not changed yet. {ASK} rename?", {"call_id": "c1", "waiting": change}),
                               ("reply", "Shall I?"))
        self.assertEqual(session_log.question(self.rows_of(session)), ("rename_place", change))
        self.turn("what's the weather?", ("reply", "no idea"))
        self.assertIsNone(session_log.question(self.rows_of(session)))
        self.assertIsNone(session_log.question([]))

    # the agent speaks first
    def test_a_question_is_something_the_agent_said(self):
        number = session_log.save_question("me", "What was stop 31?", self.now)
        self.assertEqual(session_log.as_talk(self.rows), [{"role": "assistant", "content": "What was stop 31?"}])
        self.assertEqual((number, self.rows[0]["kind"], self.rows[0]["turn"]), (1, "question", 1))

    def test_an_open_question_keeps_the_chat_open_however_late_i_answer(self):
        morning, _ = self.turn("hi", ("reply", "hello"))
        self.now += timedelta(hours=5)
        session_log.save_question("me", "What was stop 31?", self.now)
        self.assertNotEqual(self.rows[-1]["session_id"], morning)
        self.now += timedelta(hours=8)
        self.assertEqual(self.turn("a bakery"), (self.rows[-1]["session_id"], 2))
        self.assertEqual([part["content"] for part in session_log.as_talk(self.rows_of(self.rows[-1]["session_id"]))],
                         ["What was stop 31?", "a bakery"])

    def test_four_questions_stay_together(self):
        for number in range(1, 5):
            session_log.save_question("me", f"What was stop {number}?", self.now)
            self.now += timedelta(hours=2)
        self.assertEqual((len({row["session_id"] for row in self.rows}), [row["turn"] for row in self.rows]), (1, [1, 2, 3, 4]))

    def test_a_bad_moment_for_a_question(self):
        later = lambda **time: session_log.in_the_middle("me", self.now + timedelta(**time))
        self.assertFalse(later())                                 # nothing was ever said
        self.turn("hi", ("reply", "hello"))
        self.assertEqual((later(minutes=1), later(minutes=3)), (True, False))
        self.turn("rename A to B", ("call", Call("c1", "rename_place", {})),
                  ("tool_result", f"Not changed yet. {ASK} rename?", {"call_id": "c1", "waiting": {"place": "p"}}),
                  ("reply", "Shall I?"))
        self.assertEqual((later(minutes=30), later(minutes=61)), (True, False))     # my yes only counts for an hour
        session_log.save_question("me", "What was stop 31?", self.now)
        self.assertFalse(later())                                 # a second question may follow the first

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            session_log.save("me", "s", 1, "gossip", "psst")


if __name__ == "__main__":
    unittest.main()
