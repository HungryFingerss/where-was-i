import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
import renaming
import timeline
import tools
from yes import clear_yes

# Made-up places near latitude 10, longitude 20: two called Blue Door, 5 km apart.
METRE = 1 / 111_195


def place(id, name, metres, private=False):
    return {"id": id, "name": name, "lat": 10 + metres * METRE, "lon": 20.0, "private": private}


class RenamePlace(unittest.TestCase):
    def setUp(self):
        self.places = [place("home", "home", 0, True), place("near", "Blue Door", 360), place("far", "Blue Door", 5360),
                       place("tree", "Tall Tre", 900), place("shop", "Red Shop", 930)]
        self.visits = {"near": [2, 5, 8, 10, 12, 14, 20], "far": [40], "tree": [4, 6], "shop": [7], "home": [1]}
        for where, name, fake in [
            (renaming, "read_visits", lambda _, place_id: self.visits.get(place_id, [])),
            (timeline, "read_places", lambda _: [dict(one) for one in self.places]), (db, "change", self.change),
        ]:
            fake = patch.object(where, name, fake)
            fake.start()
            self.addCleanup(fake.stop)

    def change(self, table, row_id, values):
        self.assertEqual((table, set(values)), ("places", {"name"}))
        next(one for one in self.places if one["id"] == row_id).update(values)

    def rename(self, old, new, asked=False, **other):
        text, self.waiting = tools.rename_place("me", {"old_name": old, "new_name": new, **other}, asked)
        return text

    def say_yes(self):
        return renaming.apply("me", self.waiting)

    def names(self):
        return {one["id"]: one["name"] for one in self.places}

    def test_it_never_changes_anything_before_a_yes(self):
        before = self.names()
        self.assertEqual(self.rename("tall tre", " Tall  Tree "),
                         "Not changed yet. ASK THE USER: rename the place Tall Tre to Tall Tree? This changes every visit "
                         "there (2 visits: stops 4, 6). Yes or no?")
        self.assertEqual(self.names(), before)
        self.assertEqual(self.say_yes(),
                         "Saved: the place Tall Tre is now called Tall Tree, for all its visits (2 visits: stops 4, 6).")
        self.assertEqual(self.names()["tree"], "Tall Tree")

    def test_two_with_that_name_asks_and_changes_nothing(self):
        before = self.names()
        answer = self.rename("Blue Door", "The Blue Door")
        self.assertIn("ASK THE USER: there are 2 places called Blue Door:\n"
                      "- 360 m from home, 7 visits, the last ones stops 8, 10, 12, 14, 20\n"
                      "- 5.4 km from home, 1 visit: stop 40\n", answer)
        self.assertEqual((self.names(), self.waiting), (before, None))

    def test_my_answer_decides_and_still_needs_a_yes(self):
        before = self.names()
        self.assertIn("(1 visit: stop 40). Yes or no?", self.rename("Blue Door", "The Blue Door", asked=True, stop=40))
        self.assertEqual(self.names(), before)
        self.assertIn("Saved", self.say_yes())
        self.assertEqual((self.names()["near"], self.names()["far"]), ("Blue Door", "The Blue Door"))

    def test_the_model_cant_answer_for_me(self):
        before = self.names()
        self.assertIn("there are 2 places", self.rename("Blue Door", "The Blue Door", stop=10))
        self.assertEqual((self.names(), self.waiting), (before, None))
        for extra in ({"confirmed": True}, {"yes": "yes"}):          # it can't make up a way to confirm either
            self.assertIn("rename_place takes", self.rename("Red Shop", "X", asked=True, **extra))
        self.assertEqual(self.names(), before)

    def test_a_yes_to_something_that_changed_meanwhile(self):
        self.rename("Red Shop", "Green Shop")
        self.places[-1]["name"] = "Yellow Shop"
        self.assertIn("was changed in the meantime", self.say_yes())
        self.assertEqual(self.names()["shop"], "Yellow Shop")

    def test_what_counts_as_a_yes(self):
        for text in ("Yes", "yeah, go ahead.", "Yes please", "ok do it", "Yes, that's right!", "sure, rename them all"):
            self.assertTrue(clear_yes(text), text)
        for text in ("", "no", "yes?", "yes, but call it Tall Tree", "yes and also stop 4", "don't do it", "not now", "wait",
                     "that is right", "yes the far one", "ok what does it change", "I said yes to the other one"):
            self.assertFalse(clear_yes(text), text)

    def test_an_answer_that_fits_neither(self):
        self.assertIn("stop 7 is not a visit to Blue Door", self.rename("Blue Door", "X", asked=True, stop=7))

    def test_a_name_nobody_has(self):
        self.assertIn("there is no place called Green Hat. The places with a name: Blue Door, Red Shop, Tall Tre, home",
                      self.rename("Green Hat", "X"))

    def test_never_two_of_the_same_side_by_side(self):
        answer = self.rename("Tall Tre", "red shop")
        self.assertIn("already a place called Red Shop, 30 m away", answer)
        self.assertIn("name each visit Red Shop instead (2 visits: stops 4, 6)", answer)
        self.assertEqual(self.names()["tree"], "Tall Tre")

    def test_a_change_of_capitals_only(self):
        self.rename("red shop", "RED Shop")
        self.assertIn("Saved", self.say_yes())
        self.assertIn("Nothing to change", self.rename("red shop", "RED Shop"))

    def test_what_the_model_can_get_wrong(self):
        before = self.names()
        for arguments in (None, {}, {"old_name": "Red Shop"}, {"old_name": "Red Shop", "new_name": " "},
                          {"old_name": "Red Shop", "new_name": 5}, {"old_name": "Red Shop", "new_name": "A", "stop": "all"},
                          {"old_name": "Red Shop", "new_name": "A", "every": True}):
            text, waiting = tools.rename_place("me", arguments, asked=True)
            self.assertTrue(text.startswith("Not changed: ") and waiting is None, arguments)
        self.assertEqual(self.names(), before)


if __name__ == "__main__":
    unittest.main()
