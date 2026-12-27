import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import model

TALK = [{"role": "user", "content": "hello"}]


class Answer(io.BytesIO):
    def __init__(self, message, headers=None):
        super().__init__(json.dumps({"choices": [{"message": message}], "usage": {"total_tokens": 7}}).encode())
        self.headers = headers or {}


def refusal(code, text="", headers=None):
    return urllib.error.HTTPError(model.URL, code, "no", headers or {}, io.BytesIO(text.encode()))


def tool_call(arguments):
    return {"content": None, "reasoning": "hm", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "look", "arguments": arguments}}]}


class Model(unittest.TestCase):
    def setUp(self):
        self.sent, self.waits = [], []

    def ask(self, *answers, tools=None):
        waiting = list(answers)

        def urlopen(request, timeout):
            self.sent.append(request)
            answer = waiting.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch.object(model, "settings", lambda: {model.KEY: "made-up-key"}), patch.dict("os.environ", clear=True), \
                patch("urllib.request.urlopen", urlopen), patch("time.sleep", self.waits.append):
            return model.ask(TALK, tools)

    def test_text(self):
        reply = self.ask(Answer({"content": "hi"}, {"X-RateLimit-Remaining-Requests": "99"}))
        self.assertEqual((reply.text, reply.calls, reply.tokens), ("hi", [], 7))
        self.assertEqual(reply.limits, {"remaining-requests": "99"})
        self.assertNotIn("tools", json.loads(self.sent[0].data))

    def test_a_tool_call_is_reported_and_can_go_back_into_the_talk(self):
        reply = self.ask(Answer(tool_call('{"day": "today"}')), tools=[{"type": "function"}])
        self.assertEqual(reply.calls, [model.Call("c1", "look", {"day": "today"})])
        self.assertEqual(set(reply.message), {"role", "content", "tool_calls", "reasoning"})
        self.assertEqual(reply.reasoning, "hm")
        self.assertEqual(json.loads(self.sent[0].data)["tools"], [{"type": "function"}])

    def test_unreadable_arguments_dont_crash(self):
        for text in ('{"day": ', "[1]", '"today"'):
            self.assertIsNone(self.ask(Answer(tool_call(text))).calls[0].arguments)
        self.assertEqual(self.ask(Answer(tool_call(""))).calls[0].arguments, {})

    def test_over_the_limit_waits_as_long_as_it_is_told(self):
        self.assertEqual(self.ask(refusal(429, headers={"retry-after": "3"}), Answer({"content": "hi"})).text, "hi")
        self.assertEqual(self.waits, [3.0])

    def test_a_long_wait_is_not_worth_it(self):
        with self.assertRaises(model.ModelBusy):
            self.ask(refusal(429, headers={"retry-after": "400"}))
        self.assertEqual(self.waits, [])

    def test_trouble_is_tried_three_times(self):
        with self.assertRaises(model.ModelBusy):
            self.ask(refusal(503), TimeoutError("slow"), refusal(400, '{"error": {"code": "tool_use_failed"}}'))
        self.assertEqual(len(self.sent), 3)

    def test_a_wrong_key_is_not_tried_again_and_never_shown(self):
        with self.assertRaises(model.ModelError) as caught:
            self.ask(refusal(401, "invalid key"))
        self.assertEqual(len(self.sent), 1)
        self.assertNotIsInstance(caught.exception, model.ModelBusy)
        self.assertNotIn("made-up-key", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
