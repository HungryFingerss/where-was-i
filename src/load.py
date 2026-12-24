import sys
import uuid

from db import add_new, count, settings
from points import load_points

# Put raw points into the database. Running it twice adds nothing.
#   python src/load.py data/raw/20261222.csv data/raw/20261223.csv


def point_id(user_id, point):
    # GPSLogger gives its points no ID, so make one from the reading itself: the same reading always gets the same ID.
    return str(uuid.uuid5(uuid.UUID(user_id), f"{point.time.isoformat()}|{point.lat}|{point.lon}|{point.provider}"))


def as_row(user_id, point):
    return {"id": point_id(user_id, point), "user_id": user_id, "time": point.time.isoformat(),
            "lat": point.lat, "lon": point.lon, "accuracy_m": point.accuracy, "speed": point.speed,
            "provider": point.provider, "battery": point.battery}


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python src/load.py <csv> [more csv files]")
    user_id = settings()["my_user_id"]
    for path in sys.argv[1:]:
        points = load_points(path)
        new = add_new("points", [as_row(user_id, point) for point in points])      # one request: all saved, or none
        print(f"{path}: {len(points)} points, {len(new)} new")
    print(f"in the database now: {count('points', user_id)} points")


if __name__ == "__main__":
    main()
