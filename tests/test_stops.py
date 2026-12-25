import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from geo import distance_m
from points import Point
from stops import find_stops, HEARTBEATS_SINCE

# Made-up points only, near latitude 10, longitude 20. Run: python -m unittest discover tests

START = datetime(2030, 1, 1, 8, 0, tzinfo=timezone.utc)
METRE = 1 / 111_195      # one metre north, in degrees of latitude


def at(minute, metres_north):
    return Point(START + timedelta(minutes=minute), 10 + metres_north * METRE, 20.0, 5.0, "gps")


def walk(first_minute, first_metre, count):      # 27 m every half minute
    return [at(first_minute + n / 2, first_metre + 27 * n) for n in range(count)]


class FindStops(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(distance_m(10, 20, 11, 20), 111_195, delta=1)

    def test_walking_is_not_a_stop(self):
        self.assertEqual(find_stops(walk(0, 0, 40)), [])

    def test_silent_gap_is_a_stop(self):
        # Walk 540 m, nothing for 20 minutes, walk on. No point was recorded inside the stop.
        points = walk(0, 0, 21) + walk(30, 567, 20)
        stops = find_stops(points)
        self.assertEqual(len(stops), 1)
        self.assertLessEqual(stops[0].start, START + timedelta(minutes=10))
        self.assertGreaterEqual(stops[0].end, START + timedelta(minutes=30))

    def test_jitter_stays_one_stop(self):
        # Sitting still for an hour while the dot jumps 30 m either side.
        points = [at(3 * n, 0 if n == 0 else 30 * (-1) ** n) for n in range(20)]
        self.assertEqual(len(find_stops(points)), 1)

    def test_a_splits_what_b_keeps_whole(self):
        # The first point is off to one side: later points are up to 60 m from it, but close to the middle.
        points = [at(0, 0), at(2, 30), at(4, 45), at(6, 60), at(8, 30), at(10, 60), at(12, 30)]
        self.assertEqual(len(find_stops(points, version="B")), 1)
        self.assertGreater(len(find_stops(points, version="A")), 1)

    def test_too_short_is_not_a_stop(self):
        self.assertEqual(find_stops([at(0, 0), at(1, 10), at(2, 5), at(2.5, 200)]), [])

    # At home, with a heartbeat every 15 minutes, from one minute to another.
    def still(self, first, last):
        return [at(minute, 0) for minute in range(first, last + 1, 15)]

    def minutes(self, stop):
        return [(moment - START).total_seconds() / 60 for moment in (stop.start, stop.end)]

    def test_a_long_stay_with_heartbeats_is_one_stop(self):
        stops = find_stops(self.still(0, 600))
        self.assertEqual([self.minutes(stop) for stop in stops], [[0, 600]])

    def test_a_dead_battery_leaves_a_gap(self):
        # Home, nothing for 11 hours, home again: two stops, and nothing claimed in between.
        stops = find_stops(self.still(0, 60) + self.still(720, 780))
        self.assertEqual([self.minutes(stop) for stop in stops], [[0, 60], [720, 780]])

    def test_45_minutes_is_still_one_stop_and_more_is_not(self):
        self.assertEqual(len(find_stops([at(0, 0), at(5, 0), at(50, 0), at(55, 0)])), 1)
        self.assertEqual(len(find_stops([at(0, 0), at(5, 0), at(50.1, 0), at(55, 0)])), 2)

    def test_two_lonely_points_far_apart_in_time_are_not_a_stop(self):
        self.assertEqual(find_stops([at(0, 0), at(300, 0)]), [])

    def test_before_the_heartbeat_a_silence_still_means_i_stayed(self):
        early = HEARTBEATS_SINCE - timedelta(days=2)
        points = [Point(early + timedelta(hours=hour), 10, 20.0, 5.0, "gps") for hour in (0, 3, 13)]
        self.assertEqual(len(find_stops(points)), 1)

    def test_no_points(self):
        self.assertEqual(find_stops([]), [])


if __name__ == "__main__":
    unittest.main()
