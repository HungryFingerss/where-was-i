import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import push

# No internet: a made-up key, and a pretend Google that writes down what it is asked.

SECRET = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = SECRET.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
KEY = json.dumps({"type": "service_account", "project_id": "made-up", "client_email": "server@made-up.test", "private_key": PEM})


def no(code, reason):
    return code, {"error": {"code": code, "status": "X", "details": [{"@type": "x"}, {"errorCode": reason}]}}


class Push(unittest.TestCase):
    def setUp(self):
        self.asked, self.passes, self.answers, self.dead = [], 0, {}, []
        self.phones = [{"id": "p1", "google_id": "address-1"}]
        push._pass.update(text=None, ends=0)
        self.clock = 1_900_000_000
        for target in (patch.object(push, "post", self.google), patch.dict(push.os.environ, {push.KEY: KEY}),
                       patch.object(push.phones, "living", lambda user: self.phones if user == "me" else []),
                       patch.object(push.phones, "gone", lambda *what: self.dead.append(what)),
                       patch.object(push.time, "time", lambda: self.clock)):
            target.start()
            self.addCleanup(target.stop)

    def google(self, url, body, headers):
        if url == push.PASSES:
            self.passes += 1
            self.note = urllib.parse.parse_qs(body.decode())["assertion"][0]
            return 200, {"access_token": f"pass-{self.passes}", "expires_in": 3599}
        message = json.loads(body)["message"]
        self.asked.append((url, headers["Authorization"], message))
        return self.answers.get(message["fid"], (200, {"name": "x"}))

    def send(self):
        return push.send("me", 31, "Where Was I", "What was this place?")

    def test_the_letter(self):
        self.assertEqual(self.send(), {"sent": 1, "dead": 0, "later": 0})
        url, shown, message = self.asked[0]
        self.assertEqual((url, shown), ("https://fcm.googleapis.com/v1/projects/made-up/messages:send", "Bearer pass-1"))
        self.assertEqual(message["fid"], "address-1")
        self.assertEqual(message["data"], {"which": "31", "title": "Where Was I", "text": "What was this place?"})
        self.assertEqual(message["android"]["priority"], "HIGH")
        self.assertNotIn("notification", message)          # then Android would draw it without asking the app

    def test_the_note_is_signed_by_us_and_only_asks_for_sending(self):
        self.send()
        said = jwt.decode(self.note, SECRET.public_key(), algorithms=["RS256"], audience=push.PASSES,
                          options={"verify_exp": False, "verify_iat": False})
        self.assertEqual((said["iss"], said["scope"], said["exp"] - said["iat"]), ("server@made-up.test", push.MAY, 3600))
        self.assertNotIn("PRIVATE KEY", self.note)

    def test_one_pass_is_used_until_it_is_almost_over(self):
        self.send(), self.send()
        self.assertEqual(self.passes, 1)
        self.clock += 3400
        self.send()
        self.assertEqual(self.passes, 2)

    def test_a_dead_address_is_marked_and_the_other_phone_still_gets_it(self):
        self.phones = [{"id": "p1", "google_id": "old"}, {"id": "p2", "google_id": "new"}]
        self.answers = {"old": no(404, "UNREGISTERED")}
        self.assertEqual(self.send(), {"sent": 1, "dead": 1, "later": 0})
        self.assertEqual(self.dead, [("p1", "old")])

    def test_busy_is_not_dead(self):
        for code, reason in ((429, "QUOTA_EXCEEDED"), (503, "UNAVAILABLE"), (500, "INTERNAL")):
            self.answers = {"address-1": no(code, reason)}
            self.assertEqual(self.send()["later"], 1)
        self.assertEqual(self.dead, [])

    def test_a_404_for_another_reason_kills_nobody(self):
        self.answers = {"address-1": (404, {})}            # a wrong project name, for example
        with self.assertRaises(push.PushError):
            self.send()
        self.assertEqual(self.dead, [])

    def test_a_refused_pass_is_replaced_next_time(self):
        self.answers = {"address-1": no(401, "THIRD_PARTY_AUTH_ERROR")}
        self.send()
        self.answers = {}
        self.send()
        self.assertEqual(self.asked[-1][1], "Bearer pass-2")

    def test_nobody_else_gets_it(self):
        self.assertEqual(push.send("someone else", 1, "a", "b"), {"sent": 0, "dead": 0, "later": 0})

    def test_a_broken_key_never_shows_itself(self):
        for bad in ("not json", "{}", KEY.replace("BEGIN PRIVATE", "BEGIN BROKEN")):
            with patch.dict(push.os.environ, {push.KEY: bad}), self.assertRaises(push.PushError) as caught:
                self.send()
            self.assertNotIn("PRIVATE KEY-----", str(caught.exception))
            self.assertNotIn("not json", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
