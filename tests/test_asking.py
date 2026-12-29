import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import asking
from timeline import IST

# Made-up stops near latitude 10, longitude 20. No internet, no real database, no real phone.

METRE = 1 / 111_195
NOW = datetime(2030, 1, 2, 18, 0, tzinfo=IST).astimezone(timezone.utc)
HOME = {"id": "home", "name": "home", "lat": 10.0, "lon": 20.0, "private": True}
CAFE = {"id": "cafe", "name": "Blue Door", "lat": 10 + 900 * METRE, "lon": 20.0, "private": False}


def stop(number, metres, began, minutes, status="closed", user="me", looked="yes", street="Mill Road, Green Park"):
    start = NOW - timedelta(minutes=began)
    return {"id": f"s{number}", "number": number, "user_id": user, "lat": 10 + metres * METRE, "lon": 20.0, "status": status,
            "start_time": start.isoformat(), "end_time": (start + timedelta(minutes=minutes)).isoformat(),
            "place_id": None, "asked_at": None, "noticed_at": None, "looked_up_at": looked, "street": street}


class Asking(unittest.TestCase):
    def setUp(self):
        self.stops, self.places, self.chat, self.pushed, self.busy = [], [HOME, CAFE], [], [], False
        self.guesses = {"s1": [{"name": name} for name in ("Tall Tree", "Red Shop", "Gym", "Bank")]}
        self.street_asked = 0
        for where, name, fake in (
                (asking.db, "read_all", self.read_all), (asking.db, "call", self.claim), (asking.db, "change", self.change),
                (asking.timeline, "read_places", lambda user: self.places if user == "me" else []),
                (asking.timeline, "read_guesses", lambda stop_id: self.guesses.get(stop_id, [])),
                (asking.session_log, "in_the_middle", lambda *_: self.busy),
                (asking.session_log, "save_question", self.save), (asking.push, "send", self.send),
                (asking, "ask_street", self.street)):
            fake = patch.object(where, name, fake)
            fake.start()
            self.addCleanup(fake.stop)

    def read_all(self, _, query):
        return [dict(one) for one in self.stops if not one["place_id"] and not one["asked_at"]
                and datetime.fromisoformat(one["end_time"]) >= datetime.fromisoformat(query["end_time"][4:])]

    def change(self, _, stop_id, values):
        next(one for one in self.stops if one["id"] == stop_id).update(values)

    def claim(self, method, table, query, values, prefer):
        one = next(one for one in self.stops if f"eq.{one['id']}" == query["id"])
        if one["asked_at"]:
            return [], {}
        one.update(values)
        return [{"id": one["id"]}], {}

    def save(self, user, text, now):
        self.chat.append(text)
        return len(self.chat)

    def send(self, user, **data):
        self.pushed.append(data)
        return {"sent": 1, "dead": 0, "later": 0}

    def street(self, *_):
        self.street_asked += 1
        return "Hill Road"

    def test_i_left_a_place(self):
        self.stops = [stop(1, 500, 60, 25)]
        self.assertEqual(asking.run(NOW)["asked"], 1)
        self.assertEqual(self.chat, ["You were near Mill Road, Green Park from 5:00 pm to 5:25 pm (stop 1). What was it, and how "
                                     "was it? The map's guesses are Tall Tree, Red Shop and Gym."])
        self.assertEqual(self.pushed, [{"which": "stop 1", "stop": 1, "message": 1}])      # no street, no names

    def test_only_once(self):
        self.stops = [stop(1, 500, 60, 25)]
        asking.run(NOW)
        self.assertEqual(asking.run(NOW)["asked"], 0)

    def test_still_there_only_after_two_heartbeats(self):
        self.stops = [stop(1, 500, 12, 10, "ongoing")]
        self.assertEqual(asking.run(NOW)["asked"], 0)
        self.stops = [stop(1, 500, 20, 18, "ongoing")]
        asking.run(NOW)
        self.assertIn("since 5:40 pm (stop 1). What is this place?", self.chat[0])

    def test_never_home_never_a_named_place(self):
        named = {**stop(3, 500, 60, 25), "place_id": "x"}
        self.stops = [stop(1, 20, 90, 25), stop(2, 880, 60, 25), named]
        self.assertEqual(asking.run(NOW)["asked"], 0)

    def test_close_to_home_never_touches_the_map(self):
        self.stops = [stop(1, 70, 60, 25, looked=None, street=None)]
        asking.run(NOW)
        self.assertIn("You were close to home from", self.chat[0])
        self.assertEqual((self.street_asked, "guess" in self.chat[0]), (0, False))

    def test_the_map_gets_one_more_run_then_i_am_asked_anyway(self):
        self.stops = [stop(1, 500, 60, 25, looked=None, street=None)]
        self.guesses = {}
        self.assertEqual((asking.run(NOW)["waiting"], self.chat), (1, []))
        asking.run(NOW + timedelta(minutes=15))
        self.assertIn("near Hill Road", self.chat[0])
        self.assertEqual(self.street_asked, 1)

    def test_a_map_that_is_away_still_leaves_a_question(self):
        self.stops = [{**stop(1, 500, 60, 25, looked=None, street=None), "noticed_at": "before"}]
        self.guesses = {}
        with patch.object(asking, "ask_street", side_effect=OSError):
            asking.run(NOW)
        self.assertIn("at a place I don't know from 5:00 pm to 5:25 pm (stop 1)", self.chat[0])

    def test_four_stops_are_four_questions_each_with_its_number(self):
        self.stops = [stop(n, 400 + 100 * n, 100 - 20 * n, 8) for n in (1, 2, 3)] + [stop(4, 2000, 15, 8)]
        asking.run(NOW)
        self.assertEqual([f"(stop {n})" in text for n, text in enumerate(self.chat, 1)], [True] * 4)
        self.assertEqual(len({one["which"] for one in self.pushed}), 4)

    def test_not_while_we_are_talking(self):
        self.stops, self.busy = [stop(1, 500, 60, 25)], True
        self.assertEqual((asking.run(NOW)["busy"], self.chat, self.stops[0]["asked_at"]), (1, [], None))

    def test_not_about_long_ago(self):
        self.stops = [stop(1, 500, 60 * 9, 25)]
        self.assertEqual(asking.run(NOW)["asked"], 0)

    def test_nobody_is_asked_before_their_home_is_known(self):
        self.stops = [stop(1, 500, 60, 25, user="someone new")]
        self.assertEqual(asking.run(NOW)["asked"], 0)

    def test_two_runs_at_once_ask_once(self):
        self.stops = [stop(1, 500, 60, 25)]
        with patch.object(asking.db, "read_all", lambda *_: [stop(1, 500, 60, 25)]):       # both read it before either marked it
            asking.run(NOW), asking.run(NOW)
        self.assertEqual(len(self.chat), 1)

    def test_without_a_notification_the_question_is_still_in_the_chat(self):
        self.stops = [stop(1, 500, 60, 25)]
        with patch.object(asking.push, "send", side_effect=asking.push.PushError("no key")):
            self.assertEqual(asking.run(NOW), {"asked": 1, "waiting": 0, "busy": 0, "pushed": 0})
        self.assertEqual(len(self.chat), 1)

    def test_yesterday_and_before(self):
        late = NOW.astimezone(IST).replace(hour=1).astimezone(timezone.utc)
        self.assertEqual(asking.when(late - timedelta(hours=2), late), "11:00 pm yesterday")


if __name__ == "__main__":
    unittest.main()
