import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import names
from names import MOST, nearest

# Made-up places near latitude 10, longitude 20. Nothing here goes on the internet.

METRE = 1 / 111_195


def place(name, metres_north):
    return {"name": name, "kind": "cafe", "lat": 10 + metres_north * METRE, "lon": 20.0, "source_id": f"node/{name}"}


class Nearest(unittest.TestCase):
    def test_nearest_first(self):
        found = nearest([place("far", 80), place("near", 10)], 10, 20)
        self.assertEqual([p["name"] for p in found], ["near", "far"])

    def test_outside_the_circle_is_left_out(self):
        self.assertEqual(nearest([place("too far", 130)], 10, 20), [])

    def test_repeats_and_long_lists(self):
        self.assertEqual(len(nearest([place("same", 10)] * 3, 10, 20)), 1)
        self.assertEqual(len(nearest([place(f"p{n}", n) for n in range(30)], 10, 20)), MOST)

    def test_nothing_nearby(self):
        self.assertEqual(nearest([], 10, 20), [])

    def test_one_playground_is_enough(self):
        found = nearest([{**place(f"p{n}", n), "name": "a playground"} for n in (40, 20, 60)], 10, 20)
        self.assertEqual([(p["name"], p["metres"]) for p in found], [("a playground", 20)])

    def test_the_same_park_by_its_pin_and_by_being_inside(self):
        park = place("Big Park", 60)
        found = nearest([park, {**park, "lat": 10.0}], 10, 20)
        self.assertEqual([(p["name"], p["metres"]) for p in found], [("Big Park", 0)])


class Inside(unittest.TestCase):
    SQUARE = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]         # the map writes longitude first
    HOLE = [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]]

    def test_in_out_and_in_a_hole(self):
        park = {"type": "Polygon", "coordinates": [self.SQUARE, self.HOLE]}
        self.assertEqual([names.inside(lat, lon, park) for lat, lon in ((3, 3), (3, 5), (5, 3), (1.5, 1.5))],
                         [True, False, False, False])

    def test_a_park_in_two_pieces(self):
        park = {"type": "MultiPolygon", "coordinates": [[self.HOLE], [[[x + 9, y] for x, y in self.HOLE]]]}
        self.assertEqual([names.inside(1.5, lon, park) for lon in (1.5, 10.5, 5)], [True, True, False])

    def test_only_a_pin_has_no_inside(self):
        self.assertFalse(names.inside(1, 1, {"type": "Point", "coordinates": [1, 1]}) or names.inside(1, 1, None))


class Asking(unittest.TestCase):
    def ask(self, answer, what, *arguments):
        with patch.object(names, "get", lambda *_, **__: answer):
            return what(10, 20, *arguments)

    def test_no_name_is_kept_only_where_the_kind_says_enough(self):
        rows = [{"name": "", "type": kind, "lat": "10", "lon": "20", "osm_type": "way", "osm_id": kind}
                for kind in ("playground", "restaurant")]
        self.assertEqual([p["name"] for p in self.ask(rows, names.ask_osm, "leisure=playground")], ["a playground"])

    def test_a_big_park_counts_only_if_i_was_inside_its_outline(self):
        def park(number, west, east):
            return {"osm_type": "way", "osm_id": number, "geojson": {"type": "Polygon", "coordinates": [
                [[west, 9], [east, 9], [east, 11], [west, 11], [west, 9]]]}}
        parks = [{"name": name, "source_id": f"way/{number}", "lat": 10.01, "lon": 20.0} for number, name in ((1, "Mine"), (2, "Next"))]
        found = self.ask([park(1, 19, 21), park(2, 21, 23)], names.ask_inside, parks)
        self.assertEqual([(p["name"], p["lat"]) for p in found], [("Mine", 10)])
        self.assertEqual(self.ask(None, names.ask_inside, []), [])

    def test_the_street(self):
        for address, said in (({"road": "Mill Road", "neighbourhood": "Green Park", "suburb": "South"}, "Mill Road, Green Park"),
                              ({"road": "\u0caa\u0cbe\u0ca6", "suburb": "South"}, "South"), ({}, "")):
            self.assertEqual(self.ask({"address": address}, names.ask_street), said)
        self.assertEqual(self.ask({"error": "Unable to geocode"}, names.ask_street), "")


if __name__ == "__main__":
    unittest.main()
