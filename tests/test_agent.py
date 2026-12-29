import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import agent
import model
import renaming
import tools
from model import Call, Reply
from naming import ASK
import session_log
import test_session_log

NOON = datetime(2030, 1, 2, 6, 30, tzinfo=timezone.utc)          # 12:00 in India
CHANGE = {"place": "p", "old": "A", "new": "B"}


def says(text, reasoning=""):
    return Reply(text, [], {"role": "assistant", "content": text}, 10, {}, reasoning)


def calls(*wanted, reasoning=""):
    found = [Call(f"c{id(one)}-{number}", *one) for number, one in enumerate(wanted)]
    return Reply("", found, {"role": "assistant", "content": "", "tool_calls": [call.id for call in found]}, 20, {}, reasoning)


class Loop(unittest.TestCase):
    call = test_session_log.SessionLog.call                       # the same pretend messages table

    def setUp(self):
        test_session_log.SessionLog.setUp(self)
        self.now, self.script, self.sent, self.ran = NOON, [], [], []
        self.folds, self.summary = [], "The user likes tea."
        self.answers = {"find_stops": "At 11:00: at home (stop 3).", "name_stop": "Saved: stop 3 is now X.",
                        "rename_place": (f"Not changed yet. {ASK} rename the place A to B? Yes or no?", CHANGE)}
        for where, name, fake in [
            (model, "ask", self.ask), (renaming, "apply", lambda _, change: self.ran.append(("APPLY", change)) or "Saved: A is now B."),
            *[(tools, tool, self.tool(tool)) for tool in self.answers],
        ]:
            fake = patch.object(where, name, fake)
            fake.start()
            self.addCleanup(fake.stop)

    def ask(self, talk, specs=None, which=None):
        if which:                                # the small model, which only writes summaries
            self.folds.append(talk[-1]["content"])
            if isinstance(self.summary, Exception):
                raise self.summary
            return says(self.summary)
        self.sent.append(([dict(part) for part in talk], specs))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    def tool(self, name):
        def fake(_, arguments, extra=None):
            self.ran.append((name, arguments, extra) if name != "find_stops" else (name, arguments))
            return self.answers[name]
        return fake

    def say(self, words, *script):
        self.script = list(script)
        said = agent.answer("me", words, self.now)
        self.assertEqual(self.script, [], "the model was called less often than expected")
        return said

    def kinds(self):
        return [row["kind"] for row in self.rows]

    def test_a_question_takes_two_calls_and_everything_is_written_down(self):
        said = self.say("where was I at 11?", calls(("find_stops", {"start": "2030-01-02 11:00"}), reasoning="hm"), says("At home."))
        self.assertEqual((said, self.ran), ("At home.", [("find_stops", {"start": "2030-01-02 11:00"})]))
        self.assertEqual(self.kinds(), ["user", "reasoning", "tool_call", "tool_result", "reply"])
        self.assertEqual([row.get("tokens") for row in self.rows], [None, None, 20, None, 10])
        self.assertEqual(self.sent[1][0][-1]["content"], "At 11:00: at home (stop 3).")

    def test_just_talking(self):
        self.assertEqual(self.say("hello", says("Hi!")), "Hi!")
        self.assertEqual(self.ran, [])

    def test_it_stops_after_five_calls_and_says_so(self):
        same = ("find_stops", {"start": "2030-01-02 11:00"})
        self.assertEqual(self.say("where?", *[calls(same) for _ in range(5)]), agent.NOT_WORKED_OUT)
        self.assertEqual((len(self.sent), self.rows[-1]["content"]), (5, agent.NOT_WORKED_OUT))

    def test_an_empty_reply_is_not_an_answer(self):
        self.assertEqual(self.say("where?", says("  ")), agent.NOT_WORKED_OUT)

    def test_an_answer_written_twice_is_shown_once(self):
        answer = "On Saturday the 26th at 5 pm you were at a place I don't have a name for yet, stop 16."
        for text in (answer + answer, f"{answer}\n\n{answer}", answer * 3, answer * 4, answer):
            self.assertEqual(self.say("where?", says(text)), answer)
        self.assertEqual(self.rows[-1]["content"], answer)
        for text in ("no no", "Ha ha ha!", "You were at home. You were at home at 7 pm too."):       # not everything said twice
            self.assertEqual(self.say("where?", says(text)), text)

    def test_a_busy_model_loses_nothing(self):
        self.assertEqual(self.say("where?", model.ModelBusy("over the limit", 400)), agent.BUSY)
        self.assertEqual(self.kinds(), ["user", "reply"])

    def test_it_remembers_the_last_message(self):
        self.say("where was I at 11?", calls(("find_stops", {})), says("No name yet."))
        self.say("that was X", calls(("name_stop", {"stop": 3, "name": "X"})), says("Saved."))
        before = [part["content"] for part in self.sent[2][0]]
        self.assertIn("At 11:00: at home (stop 3).", before)
        self.now += timedelta(hours=2)
        self.say("hello again", says("Hi!"))
        self.assertEqual([part["role"] for part in self.sent[-1][0]], ["system", "user"])

    # the rolling summary
    def seen(self):
        return " ".join(str(part["content"]) for part in self.sent[-1][0])

    def test_a_short_chat_needs_no_summary(self):
        for number in range(5):
            self.say(f"hello {number}", says("Hi!"))
        self.assertEqual(self.folds, [])
        self.assertIn("hello 0", self.seen())

    def test_what_drops_out_is_folded_in_and_now_and_then_only(self):
        for number in range(30):
            self.say(f"story {number}. " + "x" * 900, says("Nice."))
            self.assertLess(len(self.seen()), len(agent.RULES) + 9000)           # it never grows past this
        self.assertIn("The user likes tea.", self.seen())
        self.assertIn("story 28.", self.seen())
        self.assertNotIn("story 5.", self.seen())
        self.assertLess(len(self.folds), 11)
        everything = " ".join(self.folds)                                         # nothing fell between the two
        self.assertTrue(all(f"story {number}." in everything or f"story {number}." in self.seen() for number in range(30)))
        self.assertTrue(all(everything.count(f"story {number}.") <= 1 for number in range(30)))

    def test_a_new_session_starts_with_a_summary_of_the_last_one(self):
        self.say("I love tea", says("Me too."))
        self.now += timedelta(hours=4)
        self.say("hello again", says("Hi!"))
        self.assertIn("User: I love tea\nAssistant: Me too.", self.folds[0])
        self.assertIn("The user likes tea.", self.seen())
        self.assertNotIn("I love tea", self.seen())
        self.say("and again", says("Hi!"))
        self.assertEqual(len(self.folds), 1)

    def test_the_next_summary_builds_on_the_last(self):
        for words in ("one", "two", "three"):
            self.say(words, says("Hi!"))
            self.now += timedelta(hours=4)
        self.assertIn("The memory so far:\nnothing yet", self.folds[0])
        self.assertIn("The memory so far:\nThe user likes tea.", self.folds[1])

    def test_a_summary_that_fails_is_tried_again_and_never_blocks_the_answer(self):
        self.say("I love tea", says("Me too."))
        self.now += timedelta(hours=4)
        self.summary = model.ModelBusy("down")
        self.assertEqual(self.say("hello", says("Hi!")), "Hi!")
        self.summary = "The user likes tea."
        self.say("hello again", says("Hi!"))
        self.assertTrue(all("I love tea" in fold for fold in self.folds) and len(self.folds) == 2)
        self.assertIn("The user likes tea.", self.seen())

    def test_a_waiting_rename_survives_a_full_window(self):
        for number in range(8):
            self.say("x" * 990, says("Nice."))
        self.say("rename A to B " + "x" * 5000, calls(("rename_place", {})), says("Yes or no?"))
        self.assertEqual(self.say("yes"), "Saved: A is now B.")

    # questions only I can answer
    def test_a_late_answer_to_its_own_question(self):
        session_log.save_question("me", "You were near Mill Road from 5:00 pm to 5:25 pm (stop 3). What was it?", self.now)
        self.now += timedelta(hours=9)
        self.say("a bakery called X", calls(("name_stop", {"stop": 3, "name": "X"})), says("Saved for 5 pm."))
        self.assertEqual([part["role"] for part in self.sent[0][0]], ["system", "assistant", "user"])
        self.assertIn("(stop 3)", self.sent[0][0][1]["content"])
        self.assertEqual(self.ran, [("name_stop", {"stop": 3, "name": "X"}, False)])

    def test_after_a_question_the_model_has_no_tools_left(self):
        self.say("rename A to B", calls(("rename_place", {})), says("Rename A to B? Yes or no?"))
        self.assertEqual([specs is None for _, specs in self.sent], [False, True])

    def test_a_second_call_beside_the_question_is_not_run(self):
        self.say("rename A to B", calls(("rename_place", {}), ("name_stop", {})), says("Rename?"))
        self.assertEqual([one[0] for one in self.ran], ["rename_place"])

    def test_my_yes_is_carried_out_by_code_without_the_model(self):
        self.say("rename A to B", calls(("rename_place", {})), says("Rename A to B? Yes or no?"))
        self.assertEqual(self.say("yes, go ahead"), "Saved: A is now B.")
        self.assertEqual(self.ran[-1], ("APPLY", CHANGE))
        self.say("yes", says("Yes to what?"))    # and it counts once
        self.assertEqual([one[0] for one in self.ran].count("APPLY"), 1)

    def test_anything_else_is_not_a_yes(self):
        for words in ("no", "yes, but call it C", "what would change?"):
            self.say("rename A to B", calls(("rename_place", {})), says("Rename A to B? Yes or no?"))
            self.say(words, says("Okay."))
            self.assertIn("the rename was not made", self.sent[-1][0][-1]["content"])
        self.assertNotIn("APPLY", [one[0] for one in self.ran])

    def test_a_yes_after_an_hour_is_too_late(self):
        self.say("rename A to B", calls(("rename_place", {})), says("Rename A to B? Yes or no?"))
        self.now += timedelta(hours=2)
        self.say("yes", says("Yes to what?"))
        self.assertNotIn("APPLY", [one[0] for one in self.ran])

    def test_the_tools_know_if_i_was_really_asked(self):
        self.answers["name_stop"] = f"Not saved yet. {ASK} is it the same place?"
        self.say("stop 3 was X", calls(("name_stop", {"place": "same"})), says("Is it the same place?"))
        self.answers["name_stop"] = "Saved."
        self.say("the same", calls(("name_stop", {"place": "same"})), calls(("name_stop", {"place": "same"})), says("Saved."))
        self.assertEqual([one[2] for one in self.ran], [False, True, False])      # asked: no, yes, and only once
        self.say("rename A to B", calls(("rename_place", {})), says("Yes or no?"))
        self.say("the far one", calls(("rename_place", {"stop": 4})), says("Yes or no?"))
        self.assertEqual(self.ran[-1][2], False)                                  # a yes/no question isn't "which one?"

    def test_a_tool_that_doesnt_exist(self):
        self.say("delete all", calls(("delete_all", {})), says("I can't."))
        self.assertIn("There is no tool called delete_all.", [row["content"] for row in self.rows])

    def test_the_calendar(self):
        text = agent.instructions(datetime(2030, 1, 1, 20, 0, tzinfo=timezone.utc))       # 01:30 on 2 January in India
        self.assertIn("It is now Wednesday 2030-01-02 01:30", text)
        self.assertIn("midnight last night was 2030-01-02 00:00", text)
        self.assertIn("Wednesday 2030-01-02 (today)\nTuesday 2030-01-01 (yesterday)\nMonday 2029-12-31", text)


if __name__ == "__main__":
    unittest.main()
