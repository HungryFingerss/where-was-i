import csv
from datetime import datetime
from typing import NamedTuple


class Point(NamedTuple):
    time: datetime      # always UTC inside the code; IST only when printing
    lat: float
    lon: float
    accuracy: float     # metres: how unsure the phone was
    provider: str       # "gps", "network" or "fused"
    speed: float | None = None      # metres per second; network readings have none
    battery: int | None = None


def number(text, kind):
    return kind(text) if text else None


def load_points(path):
    # One GPSLogger CSV -> a list of points, oldest first. Only reads: the raw file is never changed.
    points = []
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            points.append(Point(
                time=datetime.fromisoformat(row["time"].replace("Z", "+00:00")),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                accuracy=float(row["accuracy"]),
                provider=row["provider"],
                speed=number(row["speed"], float),
                battery=number(row["battery"], int),
            ))
    return sorted(points, key=lambda point: point.time)
