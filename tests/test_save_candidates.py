import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
import save_candidates
from names import TooSlow

# Made-up spots near latitude 10, longitude 20. Nothing goes on the internet: a fake map counts what it is asked.

ME, OTHER = "00000000-0000-0000-0000-00000000000a", "00000000-0000-0000-0000-00000000000b"
METRE = 1 / 111_195


def stop(number, metres, user=ME, status="closed"):
    return {"id": f"00000000-0000-0000-0000-{number:012}", "user_id": user, "lat": 10 + metres * METRE, "lon": 20.0,
            "status": status, "looked_up_at": None, "start_time": number}


class Job(unittest.TestCase):
    def setUp(self):
        self.stops, self.candidates, self.sent = [], {}, []
        self.places = [{"user_id": user, "lat": 50.0, "lon": 20.0} for user in (ME, OTHER)]      # homes, far away
        for target in (patch.object(db, "read_all", self.read_all), patch.object(db, "add_new", self.add_new),
                       patch.object(db, "change", self.change), patch.object(save_candidates, "ask_all", self.ask_all)):
            target.start()
            self.addCleanup(target.stop)

    def read_all(self, table, query):
        if table == "places":
            return self.places
        if table == "candidates":
            return [row for row in self.candidates.values() if f"eq.{row['stop_id']}" == query["stop_id"]]
        if query["looked_up_at"] == "is.null":
            return [row for row in self.stops if row["status"] == "closed" and row["looked_up_at"] is None]
        return [row for row in self.stops if row["looked_up_at"] and f"eq.{row['user_id']}" == query["user_id"]]

    def add_new(self, _, rows):
        self.candidates.update({row["id"]: row for row in rows if row["id"] not in self.candidates})

    def change(self, _, row_id, values):
        next(row for row in self.stops if row["id"] == row_id).update(values)

    def ask_all(self, lat, lon, _):
        self.sent.append(round((lat - 10) / METRE))
        return [{"name": "a cafe", "source_id": "node/1", "lat": lat + 30 * METRE, "lon": lon}]

    def test_asks_once_and_never_again(self):
        self.stops = [stop(1, 0)]
        self.assertEqual(save_candidates.run()["asked"], 1)
        self.assertEqual(sum(save_candidates.run().values()), 0)
        self.assertEqual((self.sent, len(self.candidates)), ([0], 1))

    def test_home_is_never_sent(self):
        self.places = [{"user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 90), stop(3, 500)]
        self.assertEqual(save_candidates.run(), {"private": 2, "reused": 0, "asked": 1, "left": 0})
        self.assertEqual(self.sent, [500])

    def test_nothing_is_sent_until_home_is_known(self):
        self.places = [{"user_id": OTHER, "lat": 50.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 500, user=OTHER)]
        self.assertEqual(save_candidates.run(), {"private": 0, "reused": 0, "asked": 1, "left": 1})
        self.assertEqual(self.sent, [500])

    def test_a_stop_just_outside_the_private_circle_still_gets_asked_about(self):
        self.places = [{"user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 95), stop(2, 105)]     # 10 m apart: the first was never asked, so there's nothing to reuse
        self.assertEqual(save_candidates.run(), {"private": 1, "reused": 0, "asked": 1, "left": 0})

    def test_the_same_spot_reuses_the_answer_with_its_own_distances(self):
        self.stops = [stop(1, 0), stop(2, 10)]
        self.assertEqual(save_candidates.run(), {"private": 0, "reused": 1, "asked": 1, "left": 0})
        self.assertEqual(sorted(row["distance_m"] for row in self.candidates.values()), [20, 30])

    def test_nothing_is_shared_between_users(self):
        self.stops = [stop(1, 0), stop(2, 5, user=OTHER)]
        self.assertEqual(save_candidates.run()["asked"], 2)

    def test_i_am_still_there(self):
        self.stops = [stop(1, 0, status="ongoing")]
        self.assertEqual(sum(save_candidates.run().values()), 0)

    def test_nothing_nearby_is_an_answer_too(self):
        self.stops = [stop(1, 0)]
        with patch.object(save_candidates, "ask_all", lambda *_: []):
            save_candidates.run()
        self.assertIsNotNone(self.stops[0]["looked_up_at"])

    def test_a_slow_map_means_try_next_time(self):
        def slow(*_):
            raise TooSlow
        self.stops = [stop(1, 0), stop(2, 500)]
        with patch.object(save_candidates, "ask_all", slow):
            self.assertEqual(save_candidates.run()["left"], 2)
        self.assertEqual(save_candidates.run()["asked"], 2)

    def test_no_new_lookup_when_time_is_short(self):
        self.stops = [stop(1, 0), stop(2, 500)]
        clock = iter([0, 0, 100, 100, 100])
        with patch.object(save_candidates.time, "monotonic", lambda: next(clock)):
            self.assertEqual(save_candidates.run(), {"private": 0, "reused": 0, "asked": 1, "left": 1})


if __name__ == "__main__":
    unittest.main()
