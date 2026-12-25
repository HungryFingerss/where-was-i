import random
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db
from db import to_time
from save_stops import as_row, update_stops
from stops import find_stops
from test_stops import at, walk

USER = "00000000-0000-0000-0000-000000000001"


def rows(points):
    return [as_row(USER, stop, points[-1].time) for stop in find_stops(points)]


class Tables:
    # Stands in for the database: understands only the few questions update_stops asks.
    def __init__(self):
        self.points, self.stops, self.read = [], {}, 0

    def read_all(self, table, query):
        rows = [{"time": p.time.isoformat(), "lat": p.lat, "lon": p.lon, "accuracy_m": p.accuracy, "provider": p.provider}
                for p in sorted(self.points)] if table == "points" else sorted(self.stops.values(), key=lambda r: r["start_time"])
        for column in ("time", "start_time"):
            if column in query:
                how, _, when = query[column].partition(".")
                when = datetime.fromisoformat(when)
                fits = {"lte": lambda t: t <= when, "gte": lambda t: t >= when, "gt": lambda t: t > when}[how]
                rows = [row for row in rows if fits(datetime.fromisoformat(row[column]))]
        self.read += len(rows) if table == "points" else 0
        return rows

    def add_or_update(self, _, rows):
        self.stops.update({row["id"]: {**self.stops.get(row["id"], {}), **row} for row in rows})


def in_batches(points, sizes):
    tables = Tables()
    with patch.object(db, "read_all", tables.read_all), patch.object(db, "add_or_update", tables.add_or_update):
        while points:
            size = next(sizes)
            batch, points = points[:size], points[size:]
            tables.points += batch
            update_stops(USER, min(point.time for point in batch))
    return tables


class SaveStops(unittest.TestCase):
    def test_a_stop_keeps_its_id_while_it_grows_and_closes(self):
        sitting = walk(0, 0, 21) + [at(15, 545), at(20, 550)]
        later = sitting + [at(35, 548)]
        left = later + walk(40, 700, 10)
        (one,), (two,), (three,) = rows(sitting), rows(later), rows(left)
        self.assertEqual(one["id"], two["id"])
        self.assertEqual(two["id"], three["id"])
        self.assertEqual([one["status"], two["status"], three["status"]], ["ongoing", "ongoing", "closed"])
        self.assertLess(one["end_time"], two["end_time"])

    def test_never_touches_the_name(self):
        self.assertNotIn("place_id", rows([at(0, 0), at(10, 5)])[0])

    def test_reads_trimmed_times(self):
        self.assertEqual(to_time("2030-01-01T08:00:00.5+00:00"), at(0, 0).time + timedelta(seconds=0.5))
        self.assertEqual(to_time("2030-01-01T08:00:00+00:00"), at(0, 0).time)

    def test_batch_by_batch_gives_the_same_stops_as_all_at_once(self):
        dice = random.Random(1)
        for _ in range(30):
            points, minute, metre = [], 0, 0
            for _ in range(6):                   # sit somewhere with a jumpy dot, sometimes go silent, then walk on
                for _ in range(dice.randrange(2, 12)):
                    minute += dice.uniform(0.3, 6)
                    points.append(at(minute, metre + dice.uniform(-28, 28)))
                    if dice.random() < 0.1:
                        minute += dice.uniform(30, 600)
                for _ in range(dice.randrange(4, 15)):
                    minute, metre = minute + 0.5, metre + 27
                    points.append(at(minute, metre))
            pieces = in_batches(points, iter(lambda: dice.randrange(1, 21), None)).stops
            whole = in_batches(points, iter([len(points)])).stops
            self.assertEqual(pieces, whole)


if __name__ == "__main__":
    unittest.main()
