import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import timeline
import tools

# One made-up day, near latitude 10, longitude 20. Home until 09:00, a walk, an unnamed place 10:00 to 11:00 that the map has
# guesses for, a dead battery from 11:10 to 15:00, home from 15:10. It is now 18:20 and the last point came at 18:10.

METRE = 1 / 111_195


def t(clock, day=2):
    return datetime.fromisoformat(f"2030-01-0{day} {clock}").replace(tzinfo=timeline.IST)


def every(minutes, first, last):
    moments = []
    while first <= last:
        moments.append(first)
        first += timedelta(minutes=minutes)
    return moments


HOME = {"id": "home", "name": "home", "lat": 10.0, "lon": 20.0, "private": True}
CAFE = {"id": "cafe", "name": "Blue Door", "lat": 10 + 520 * METRE, "lon": 20.0, "private": False}


def stop(number, start, end, metres, place=None, looked="yes"):
    return {"id": f"s{number}", "number": number, "start": start, "end": end, "lat": 10 + metres * METRE, "lon": 20.0,
            "accuracy_m": 9.4, "place_id": place, "looked_up_at": looked, "status": "closed"}


class Day(unittest.TestCase):
    def setUp(self):
        self.places = [HOME]
        self.guesses = {"s2": [{"name": "Tall Tree", "distance_m": 12.0}, {"name": "Red Shop", "distance_m": 64.0}]}
        self.stops = [stop(1, t("20:00", 1), t("09:00"), 3, "home"), stop(2, t("10:00"), t("11:00"), 500),
                      {**stop(3, t("15:10"), t("18:10"), 2, None, None), "status": "ongoing"}]
        self.moments = (every(15, t("20:00", 1), t("09:00")) + every(1, t("09:01"), t("09:59")) + every(15, t("10:00"), t("11:00"))
                        + every(1, t("11:01"), t("11:10")) + every(1, t("15:00"), t("15:09")) + every(15, t("15:10"), t("18:10")))
        self.now = t("18:20")
        for name, fake in {
            "read_stops": lambda _, a, b: [s for s in self.stops if s["start"] <= b and s["end"] >= a],
            "one_stop": lambda _, when, side: next(iter(
                [s for s in reversed(self.stops) if s["end"] < when] if side == "before"
                else [s for s in self.stops if s["start"] > when]), None),
            "read_moments": lambda _, a, b: ([m for m in self.moments if m < a][-1:] + [m for m in self.moments if a <= m <= b]
                                             + [m for m in self.moments if m > b][:1]),
            "last_moment": lambda _: self.moments[-1], "read_places": lambda _: self.places,
            "read_guesses": lambda stop_id: self.guesses.get(stop_id, []),
        }.items():
            fake = patch.object(timeline, name, fake)
            fake.start()
            self.addCleanup(fake.stop)

    def ask(self, start=None, end=None, **other):
        return tools.find_stops("me", {"start": start, **({"end": end} if end else {}), **other}, self.now)

    # one moment
    def test_at_home_in_the_night(self):
        answer = self.ask("2030-01-02 02:00")
        self.assertIn("At Wed 02 Jan 2030, 02:00: at home (stop 1).", answer)
        self.assertIn("from Tue 01 Jan 2030, 20:00 to Wed 02 Jan 2030, 09:00 (13 h 0 min)", answer)

    def test_a_place_without_a_name_says_so_and_gives_the_guesses(self):
        answer = self.ask("2030-01-02 10:30")
        self.assertIn("a place with no name yet (stop 2), about 500 m from home, GPS accurate to about 9 m", answer)
        self.assertIn("Only guesses from the map, nearest first: Tall Tree (12 m away); Red Shop (60 m away)", answer)

    def test_the_street_comes_before_the_distance(self):
        self.stops[1].update(street="Mill Road, Green Park", lat=10 + 1283 * METRE)
        self.guesses = {}
        self.assertIn("(stop 2), near Mill Road, Green Park, about 1.3 km from home, GPS accurate to about 9 m. "
                      "The map has no guess for what it is", self.ask("2030-01-02 10:30"))

    def test_a_place_i_named_before_is_a_guess_too(self):
        self.places = [HOME, CAFE]
        self.assertIn("Tall Tree (12 m away); Blue Door, which you named before (20 m away)", self.ask("2030-01-02 10:30"))

    def test_moving_gives_the_stops_on_both_sides(self):
        answer = self.ask("2030-01-02 09:30")
        self.assertIn("09:30: moving, not at a stop.", answer)
        self.assertIn("The stop before: Tue 01 Jan 2030, 20:00 to Wed 02 Jan 2030, 09:00, at home", answer)
        self.assertIn("The next stop: Wed 02 Jan 2030, 10:00 to 11:00, at a place with no name yet", answer)

    def test_a_dead_battery_is_not_known(self):
        self.assertIn("nothing was recorded from Wed 02 Jan 2030, 11:10 to 15:00, so it is not known where you were",
                      self.ask("2030-01-02 13:00"))

    def test_before_the_first_point_and_after_the_last(self):
        self.assertIn("Recording began later", self.ask("2029-12-01 13:00"))
        answer = self.ask("2030-01-02 18:15")
        self.assertIn("not known yet, no data has arrived for this time", answer)
        self.assertIn("The newest data is from Wed 02 Jan 2030, 18:10, 10 min ago.", answer)

    def test_the_stop_i_am_still_at_knows_it_is_home(self):
        for clock in ("17:00", "18:15"):         # during it, and just after the newest point
            answer = self.ask(f"2030-01-02 {clock}")
            self.assertIn("at home (stop 3)", answer)
            self.assertIn("You had not left when the last point came.", answer)

    # a stretch of time
    def test_a_whole_day_leaves_nothing_out(self):
        answer = self.ask("2030-01-02 00:00", "2030-01-02 23:59")
        what = [line.split("): ", 1)[1].split(" (stop")[0] for line in answer.splitlines() if line.startswith("- ")]
        self.assertEqual(what, ["at home", "moving.", "at a place with no name yet", "moving.",
                                "nothing was recorded, so it is not known where you were.", "moving.", "at home",
                                "no data has arrived for this time yet."])
        self.assertIn("00:00 to 09:00 (9 h 0 min): at home (stop 1). The whole stop: Tue 01 Jan 2030, 20:00", answer)
        self.assertIn("11:10 to 15:00 (3 h 50 min): nothing was recorded", answer)

    def test_a_date_without_a_time_is_the_whole_day(self):
        whole = self.ask("2030-01-02 00:00", "2030-01-03 00:00")
        self.assertEqual(self.ask("2030-01-02"), whole)
        self.assertEqual(self.ask("2030-01-02", "2030-01-02"), whole)
        two = self.ask("2030-01-01", "2030-01-02")
        self.assertTrue(two.startswith("Tue 01 Jan 2030, 00:00 to Wed 02 Jan 2030, 18:20"), two)

    def test_the_pieces_touch_and_fill_the_time(self):
        start, end = t("00:00"), t("18:20")
        cut = timeline.pieces(timeline.read_stops("me", start, end), timeline.read_moments("me", start, end), start, end)
        self.assertEqual((cut[0][1], cut[-1][2]), (start, end))
        self.assertTrue(all(one[2] == two[1] for one, two in zip(cut, cut[1:])))

    def test_too_much_to_list_says_so(self):
        self.stops = [stop(n, t("00:00") + timedelta(minutes=10 * n), t("00:05") + timedelta(minutes=10 * n), 500)
                      for n in range(60)]
        self.moments = every(1, t("00:00"), t("10:00"))
        self.assertIn("60 stops, too many to list", self.ask("2030-01-02 00:00", "2030-01-02 12:00"))

    # what the model can get wrong
    def test_bad_arguments_get_an_answer_in_words(self):
        for start, end, why in [("yesterday", None, "must be a real date"), ("2030-02-30 10:00", None, "must be a real date"),
                                (None, None, "takes start"),
                                ("2030-01-03 10:00", None, "hasn't happened yet"),
                                ("2030-01-02 10:00", "2030-01-02 09:00", "end is before start"),
                                ("2029-10-01 10:00", "2030-01-02 09:00", "more than 31 days")]:
            answer = self.ask(start, end)
            self.assertTrue(answer.startswith("Not looked up: ") and why in answer, answer)
        self.assertIn("takes start", self.ask("2030-01-02 10:00", place="home"))
        self.assertIn("takes start", tools.find_stops("me", None, self.now))

    def test_indian_time_whatever_the_server_runs_on(self):
        self.assertEqual(tools.to_moment("start", "2030-01-02 04:00"), t("04:00"))
        self.assertEqual(tools.to_moment("start", "2030-01-01T22:30:00+00:00"), t("04:00"))

    def test_no_coordinates_ever(self):
        everything = self.ask("2030-01-02 00:00", "2030-01-02 23:59") + self.ask("2030-01-02 10:30")
        self.assertNotRegex(everything, r"\d+\.\d{3,}")


if __name__ == "__main__":
    unittest.main()
