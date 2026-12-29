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
            "status": status, "looked_up_at": None, "start_time": f"2030-01-02T10:{number:02}:00+00:00", "end_time": "2030-01-02T10:09:00+00:00", "place_id": None, "street": None}


class Job(unittest.TestCase):
    def setUp(self):
        self.stops, self.candidates, self.sent = [], {}, []
        self.places = [{"id": "far", "user_id": user, "lat": 50.0, "lon": 20.0} for user in (ME, OTHER)]      # homes
        for target in (patch.object(db, "read_all", self.read_all), patch.object(db, "add_new", self.add_new),
                       patch.object(db, "change", self.change), patch.object(save_candidates, "ask_all", self.ask_all),
                       patch.object(save_candidates, "ask_street", lambda *_: "Mill Road, Green Park")):
            target.start()
            self.addCleanup(target.stop)

    def read_all(self, table, query):
        if table == "places":
            return self.places
        if table == "candidates":
            return [row for row in self.candidates.values() if f"eq.{row['stop_id']}" == query["stop_id"]]
        if query["looked_up_at"] == "is.null":
            return [row for row in self.stops if row["looked_up_at"] is None]
        return [row for row in self.stops if row["looked_up_at"] and row["street"] is not None and f"eq.{row['user_id']}" == query["user_id"]]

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
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 90), stop(3, 500)]
        self.assertEqual(save_candidates.run(), {"home": 1, "private": 1, "reused": 0, "asked": 1, "left": 0})
        self.assertEqual(self.sent, [500])

    def test_next_door_is_not_home(self):
        # Home, 28 m of GPS drift at home, a place 66 m away, and a place outside both circles.
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 28), stop(3, 66), stop(4, 500)]
        save_candidates.run()
        self.assertEqual([row["place_id"] for row in self.stops], ["my home", "my home", None, None])
        self.assertTrue(all(row["looked_up_at"] for row in self.stops))
        self.assertEqual(self.sent, [500])

    def test_a_name_i_gave_is_never_replaced_by_home(self):
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [{**stop(1, 40), "place_id": "the shop downstairs"}]
        save_candidates.run()
        self.assertEqual(self.stops[0]["place_id"], "the shop downstairs")

    def test_someone_elses_home_is_not_mine(self):
        self.places += [{"id": "their home", "user_id": OTHER, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 0)]
        save_candidates.run()
        self.assertIsNone(self.stops[0]["place_id"])

    def test_nothing_is_sent_until_home_is_known(self):
        self.places = [{"id": "far", "user_id": OTHER, "lat": 50.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 500, user=OTHER)]
        self.assertEqual(save_candidates.run(), {"home": 0, "private": 0, "reused": 0, "asked": 1, "left": 1})
        self.assertEqual(self.sent, [500])

    def test_a_stop_just_outside_the_private_circle_still_gets_asked_about(self):
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 95), stop(2, 105)]     # 10 m apart: the first was never asked, so there's nothing to reuse
        self.assertEqual(save_candidates.run(), {"home": 0, "private": 1, "reused": 0, "asked": 1, "left": 0})

    def test_the_same_spot_reuses_the_answer_with_its_own_distances(self):
        self.stops = [stop(1, 0), stop(2, 10)]
        self.assertEqual(save_candidates.run(), {"home": 0, "private": 0, "reused": 1, "asked": 1, "left": 0})
        self.assertEqual(sorted(row["distance_m"] for row in self.candidates.values()), [20, 30])

    def test_the_street_is_saved_and_reused_but_never_asked_near_home(self):
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        self.stops = [stop(1, 0), stop(2, 90), stop(3, 500), stop(4, 510)]
        save_candidates.run()
        self.assertEqual([row["street"] for row in self.stops], [None, None, "Mill Road, Green Park", "Mill Road, Green Park"])
        self.assertEqual(self.sent, [500])

    def test_a_spot_without_a_street_is_still_reused(self):
        self.stops = [stop(1, 0), stop(2, 10)]
        with patch.object(save_candidates, "ask_street", lambda *_: ""):
            self.assertEqual(save_candidates.run()["reused"], 1)

    def test_an_old_stop_from_before_streets_is_not_reused(self):
        self.stops = [{**stop(1, 0), "looked_up_at": "long ago"}, stop(2, 10)]
        self.assertEqual(save_candidates.run()["asked"], 1)

    def test_nothing_is_shared_between_users(self):
        self.stops = [stop(1, 0), stop(2, 5, user=OTHER)]
        self.assertEqual(save_candidates.run()["asked"], 2)

    def test_i_am_still_there(self):
        self.stops = [stop(1, 0, status="ongoing")]
        self.assertEqual(sum(save_candidates.run().values()), 0)

    def test_still_there_for_a_while_is_looked_up_too_but_never_close_to_home(self):
        self.places = [{"id": "my home", "user_id": ME, "lat": 10.0, "lon": 20.0}]
        there = lambda number, metres, minutes: {**stop(number, metres, status="ongoing"), "start_time": "2030-01-02T10:00:00+00:00",
                                                 "end_time": f"2030-01-02T10:{minutes}:00+00:00"}
        self.stops = [there(1, 500, 10), there(2, 900, 18), there(3, 10, 40), there(4, 80, 40)]
        save_candidates.run()
        self.assertEqual(self.sent, [900])
        self.assertEqual([bool(row["looked_up_at"]) for row in self.stops], [False, True, False, False])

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
        clock = iter([0, 0, 160, 160, 160])
        with patch.object(save_candidates.time, "monotonic", lambda: next(clock)):
            self.assertEqual(save_candidates.run(), {"home": 0, "private": 0, "reused": 0, "asked": 1, "left": 1})


if __name__ == "__main__":
    unittest.main()
