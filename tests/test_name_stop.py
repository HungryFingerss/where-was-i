import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
import naming
import timeline
import tools

# Made-up places near latitude 10, longitude 20.
METRE = 1 / 111_195
MORNING = datetime(2030, 1, 2, 10, 0, tzinfo=timeline.IST)


def spot(metres):
    return {"lat": 10 + metres * METRE, "lon": 20.0}


class NameStop(unittest.TestCase):
    def setUp(self):
        self.places = [{"id": "home", "name": "home", "private": True, **spot(0)},
                       {"id": "door", "name": "Blue Door", "private": False, **spot(500)}]
        self.stops = {number: {"id": f"s{number}", "number": number, "place_id": place, "start": MORNING,
                               "end": MORNING + timedelta(hours=1), **spot(metres)}
                      for number, place, metres in [(1, None, 510), (2, "door", 500), (3, None, 5500), (4, None, 900),
                                                    (5, None, 930)]}
        for where, name, fake in [
            (naming, "read_stop", lambda _, number: self.stops.get(number)),
            (naming, "read_nameless", lambda _: [stop for stop in self.stops.values() if not stop["place_id"]]),
            (timeline, "read_places", lambda _: list(self.places)),
            (db, "add_new", lambda table, rows: self.places.extend({"private": False, **row} for row in rows)),
            (db, "change", self.change),
        ]:
            fake = patch.object(where, name, fake)
            fake.start()
            self.addCleanup(fake.stop)

    def change(self, table, row_id, values):
        self.assertEqual((table, set(values)), ("stops", {"place_id"}))
        next(stop for stop in self.stops.values() if stop["id"] == row_id).update(values)

    def name(self, stop, name, asked=True, **other):
        return tools.name_stop("me", {"stop": stop, "name": name, **other}, asked)

    def linked(self):
        return {number: stop["place_id"] for number, stop in self.stops.items()}

    def test_a_new_name_makes_a_place_where_the_stop_was(self):
        answer = self.name(4, "  Tall   Tree ")
        place = self.places[-1]
        self.assertEqual((place["name"], place["lat"], self.stops[4]["place_id"]), ("Tall Tree", self.stops[4]["lat"], place["id"]))
        self.assertIn("Saved: stop 4 (Wed 02 Jan 2030, 10:00 to 11:00) is now Tall Tree, a new place.", answer)
        self.assertIn("at about the same spot: stop 5 (Wed 02 Jan 2030, 10:00 to 11:00).", answer)
        self.assertIsNone(self.stops[5]["place_id"])

    def test_a_name_i_know_close_by_is_the_same_place(self):
        self.assertIn("is now Blue Door, a place you named before.", self.name(1, "blue door"))
        self.assertEqual((self.stops[1]["place_id"], len(self.places)), ("door", 2))

    def test_the_same_name_far_away_asks_and_saves_nothing(self):
        before = self.linked()
        answer = self.name(3, "Blue Door")
        self.assertIn("Not saved yet. ASK THE USER: there is already a place called Blue Door, 5.0 km away from stop 3", answer)
        self.assertEqual((self.linked(), len(self.places)), (before, 2))

    def test_my_answer_decides(self):
        self.name(3, "Blue Door", place="same")
        self.assertEqual((self.stops[3]["place_id"], len(self.places)), ("door", 2))
        self.name(3, "Blue Door", place="another")
        self.assertEqual(([place["name"] for place in self.places].count("Blue Door"), self.stops[2]["place_id"]), (2, "door"))
        self.assertNotEqual(self.stops[3]["place_id"], "door")

    def test_the_model_cant_answer_for_me(self):
        before = self.linked()
        for place in ("same", "another"):
            self.assertIn("ASK THE USER", self.name(3, "Blue Door", asked=False, place=place))
        self.assertEqual((self.linked(), len(self.places)), (before, 2))

    def test_after_two_with_one_name_the_close_one_is_taken(self):
        self.name(3, "Blue Door", place="another")
        self.assertIn("a place you named before", self.name(1, "Blue Door"))
        self.assertEqual(self.stops[1]["place_id"], "door")

    def test_correcting_one_visit_leaves_the_others(self):
        self.name(1, "Blue Door")
        answer = self.name(1, "Red Shop")
        self.assertIn("It was Blue Door before. Only this visit changed.", answer)
        self.assertEqual(self.stops[2]["place_id"], "door")

    def test_saying_it_twice_changes_nothing(self):
        self.name(4, "Tall Tree")
        self.assertIn("Nothing to change", self.name(4, "tall tree"))
        self.assertEqual(len(self.places), 3)

    def test_what_the_model_can_get_wrong(self):
        before = self.linked()
        for arguments, why in [(None, "takes stop"), ({"stop": 1}, "name must be"), ({"stop": 1, "name": "  "}, "name must be"),
                               ({"stop": 1, "name": "x" * 81}, "name must be"), ({"stop": "the last", "name": "A"}, "stop must be"),
                               ({"stop": True, "name": "A"}, "stop must be"), ({"stop": -1, "name": "A"}, "stop must be"),
                               ({"stop": 99, "name": "A"}, "there is no stop 99"), ({"stop": 1, "name": "A", "place": "yes"}, "same or"),
                               ({"stop": 1, "name": "A", "all": True}, "takes stop")]:
            answer = tools.name_stop("me", arguments, asked=True)
            self.assertTrue(answer.startswith("Not saved: ") and why in answer, answer)
        self.assertEqual((self.linked(), len(self.places)), (before, 2))
        self.assertIn("Saved", self.name("4", "A"))


if __name__ == "__main__":
    unittest.main()
