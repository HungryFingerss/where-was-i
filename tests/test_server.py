import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import auth
import db
import server
from server import app

# No internet and no real database: a made-up key signs the tokens, and a dictionary stands in for the table.

ME, OTHER = str(uuid4()), str(uuid4())
OURS, FAKE = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
SITE = {"SUPABASE_URL": "https://example.test", "SUPABASE_SECRET_KEY": "x"}
NOW = datetime.now(timezone.utc)


def token(key=OURS, algorithm="ES256", **changes):
    said = {"sub": ME, "aud": "authenticated", "iss": "https://example.test/auth/v1", "exp": NOW + timedelta(hours=1)}
    return jwt.encode({**said, **changes}, key, algorithm=algorithm)


def point(**changes):
    return {"id": str(uuid4()), "time": NOW.isoformat(), "lat": 10.0, "lon": 20.0, "accuracy_m": 5, "speed": None,
            "provider": "gps", "battery": 50, **changes}


class Server(unittest.TestCase):
    def setUp(self):
        self.table = {}
        self.updated = []
        for target in (patch.object(auth, "settings", lambda: SITE), patch.object(db, "settings", lambda: SITE),
                       patch.object(auth, "public_key", lambda _: OURS.public_key()),
                       patch.object(db, "add_new", self.add_new), patch.object(db, "read_all", self.read_all),
                       patch.object(server, "update_stops", self.update_stops)):
            target.start()
            self.addCleanup(target.stop)
        self.phone = TestClient(app)

    def add_new(self, _, rows):
        new = [row for row in rows if row["id"] not in self.table]
        self.table.update({row["id"]: row for row in new})
        return [row["id"] for row in new]

    def read_all(self, _, query):
        asked = query["id"][4:-1].split(",")
        return [{"id": i} for i in asked if i in self.table and f"eq.{self.table[i]['user_id']}" == query["user_id"]]

    def update_stops(self, user_id, earliest):
        self.updated.append((user_id, earliest))

    def send(self, *points, shown=None):
        headers = {"Authorization": f"Bearer {shown or token()}"}
        return self.phone.post("/points", json={"points": list(points)}, headers=headers)

    def test_saves_points_under_the_user_in_the_token(self):
        one, two = point(), point()
        reply = self.send(one, two)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(set(reply.json()["saved"]), {one["id"], two["id"]})
        self.assertEqual({row["user_id"] for row in self.table.values()}, {ME})

    # the address book of phones
    def test_a_phone_is_saved_for_the_user_in_the_token(self):
        phone, told = str(uuid4()), []
        with patch.object(server.phones, "seen", lambda *what: told.append(what)), \
                patch.object(server.phones, "logged_out", lambda *what: told.append(what)):
            headers = {"Authorization": f"Bearer {token()}"}
            reply = self.phone.post("/phone", json={"id": phone, "google_id": "abcDEF-123_456"}, headers=headers)
            self.assertEqual((reply.status_code, reply.json()), (200, {"saved": True}))
            self.assertEqual(self.phone.post("/phone/off", json={"id": phone}, headers=headers).status_code, 200)
            self.assertEqual(told, [(ME, phone, "abcDEF-123_456"), (ME, phone)])
            # and never without a login, for someone else, or with an address that can't be one
            for path, body in (("/phone", {"id": phone, "google_id": "abcDEF-123_456"}), ("/phone/off", {"id": phone})):
                self.assertEqual(self.phone.post(path, json=body).status_code, 401)
                self.assertEqual(self.phone.post(path, json={**body, "user_id": OTHER}, headers=headers).status_code, 422)
            for bad in ("", "short", "with space in it", "a,b.c&d=e,f,g", "x" * 201):
                body = {"id": phone, "google_id": bad}
                self.assertEqual(self.phone.post("/phone", json=body, headers=headers).status_code, 422, bad)
            self.assertEqual(len(told), 2)

    def test_trouble_with_the_address_book_is_told_without_details(self):
        with patch.object(server.phones, "seen", side_effect=db.DatabaseError("secret details")):
            reply = self.phone.post("/phone", json={"id": str(uuid4()), "google_id": "abcDEF-123_456"},
                                    headers={"Authorization": f"Bearer {token()}"})
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn("secret", reply.text)

    # talking to the agent
    def ask(self, body, shown=None):
        return self.phone.post("/ask", json=body, headers={"Authorization": f"Bearer {shown or token()}"})

    def test_a_question_gets_the_agents_reply_for_the_user_in_the_token(self):
        with patch.object(server.agent, "answer", lambda user_id, text: f"{user_id == ME} {text}"):
            reply = self.ask({"text": "  where was I? "})
        self.assertEqual((reply.status_code, reply.json()), (200, {"reply": "True where was I?"}))

    def test_a_question_needs_a_ticket_and_words(self):
        with patch.object(server.agent, "answer", lambda *_: self.fail("the agent was asked")):
            self.assertEqual(self.phone.post("/ask", json={"text": "hi"}).status_code, 401)
            self.assertEqual(self.ask({"text": "hi"}, token(FAKE)).status_code, 401)
            for body in ({}, {"text": "   "}, {"text": "x" * 2001}, {"text": "hi", "user_id": OTHER}):
                self.assertEqual(self.ask(body).status_code, 422, body)

    def test_trouble_behind_the_agent_is_told_without_details(self):
        for error in (db.DatabaseError("secret details"), server.ModelError("secret details")):
            with patch.object(server.agent, "answer", side_effect=error):
                reply = self.ask({"text": "hi"})
            self.assertEqual(reply.status_code, 503)
            self.assertNotIn("secret", reply.text)

    def test_the_chat_so_far(self):
        asked = []

        def call(method, table, query, *_):
            asked.append(query)
            return [{"id": 9, "at": "2030-01-02T10:00:01+00:00", "kind": "reply", "content": "At home."},
                    {"id": 6, "at": "2030-01-02T10:00:00+00:00", "kind": "user", "content": "where?"}], {}

        with patch.object(db, "call", call):
            reply = self.phone.get("/chat", headers={"Authorization": f"Bearer {token()}"})
        self.assertEqual([(one["mine"], one["text"]) for one in reply.json()["messages"]], [(True, "where?"), (False, "At home.")])
        self.assertEqual((asked[0]["user_id"], asked[0]["kind"]), (f"eq.{ME}", "in.(user,reply,question)"))
        self.assertEqual(self.phone.get("/chat").status_code, 401)

    def test_a_retry_saves_nothing_twice_but_still_hears_got_it(self):
        one = point()
        first, again = self.send(one), self.send(one)
        self.assertEqual(first.json(), again.json())
        self.assertEqual(len(self.table), 1)

    def test_no_token_or_a_bad_one_is_turned_away(self):
        self.assertEqual(self.phone.post("/points", json={"points": [point()]}).status_code, 401)
        changed = token()[:-6] + "AAAAAA"
        bad = {"nonsense": "hello", "changed": changed, "signed by someone else": token(key=FAKE),
               "too old": token(exp=NOW - timedelta(hours=1)), "another project": token(iss="https://evil.test/auth/v1"),
               "not a logged-in user": token(aud="anon"), "no signature": token(key=None, algorithm="none"),
               "a weaker signature": token(key="x" * 32, algorithm="HS256")}
        for name, shown in bad.items():
            with self.subTest(name):
                self.assertEqual(self.send(point(), shown=shown).status_code, 401)
        self.assertEqual(self.table, {})

    def test_the_phone_cannot_say_who_it_is(self):
        self.assertEqual(self.send(point(user_id=OTHER)).status_code, 422)

    def test_points_that_make_no_sense_are_refused(self):
        bad = {"latitude": point(lat=95), "longitude": point(lon=200), "no time zone": point(time="2026-01-01T10:00:00"),
               "future": point(time=(NOW + timedelta(days=1)).isoformat()), "id": point(id="7"), "battery": point(battery=130)}
        for name, one in bad.items():
            with self.subTest(name):
                self.assertEqual(self.send(point(), one).status_code, 422)
        self.assertEqual(self.send().status_code, 422)
        self.assertEqual(self.send(*[point() for _ in range(101)]).status_code, 422)
        self.assertEqual(self.table, {})         # one bad point refuses the whole batch: nothing half-saved

    def test_someone_elses_point_is_never_confirmed(self):
        one = point()
        self.table[one["id"]] = {**one, "user_id": OTHER}
        self.assertEqual(self.send(one).json(), {"saved": []})

    def test_database_down_means_try_later(self):
        def down(*_):
            raise db.DatabaseError("secret details")
        with patch.object(db, "add_new", down):
            reply = self.send(point())
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn("secret", reply.text)

    def test_stops_are_updated_from_the_oldest_point(self):
        old = NOW - timedelta(hours=2)
        self.send(point(), point(time=old.isoformat()))
        self.assertEqual(self.updated, [(ME, old)])

    def test_points_are_confirmed_even_if_the_stops_fail(self):
        def broken(*_):
            raise db.DatabaseError("no")
        one = point()
        with patch.object(server, "update_stops", broken):
            self.assertEqual(self.send(one).json(), {"saved": [one["id"]]})

    def test_only_vercel_can_start_the_job(self):
        ran = []
        def job(shown=None):
            headers = {"Authorization": f"Bearer {shown}"} if shown else {}
            return self.phone.post("/jobs/nearby-places", headers=headers).status_code
        with patch.object(server, "run", lambda: ran.append(1) or {"asked": 0}):
            with patch.dict("os.environ", {"CRON_SECRET": "a-long-secret"}):
                self.assertEqual([job(), job("wrong"), job(token())], [401, 401, 401])      # my own login doesn't count
                self.assertEqual(ran, [])
                self.assertEqual(job("a-long-secret"), 200)
            with patch.dict("os.environ", clear=True):
                self.assertEqual([job(), job("a-long-secret")], [401, 401])
        self.assertEqual(ran, [1])


if __name__ == "__main__":
    unittest.main()
