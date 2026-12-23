import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from names import MOST, nearest

# Made-up places near latitude 10, longitude 20. Nothing here goes on the internet.

METRE = 1 / 111_195


def place(name, metres_north):
    return {"name": name, "kind": "cafe", "lat": 10 + metres_north * METRE, "lon": 20.0}


class Nearest(unittest.TestCase):
    def test_nearest_first_and_never_sure(self):
        found = nearest([place("far", 80), place("near", 10)], 10, 20)
        self.assertEqual([p["name"] for p in found], ["near", "far"])
        self.assertFalse(any(p["sure"] for p in found))

    def test_outside_the_circle_is_left_out(self):
        self.assertEqual(nearest([place("too far", 130)], 10, 20), [])

    def test_repeats_and_long_lists(self):
        self.assertEqual(len(nearest([place("same", 10)] * 3, 10, 20)), 1)
        self.assertEqual(len(nearest([place(f"p{n}", n) for n in range(30)], 10, 20)), MOST)

    def test_nothing_nearby(self):
        self.assertEqual(nearest([], 10, 20), [])


if __name__ == "__main__":
    unittest.main()
