import argparse
from datetime import timedelta, timezone

from geo import distance_m
from points import load_points
from stops import find_stops

# Print where you stayed.
#   python src/show_stops.py data/raw/20261222.csv
#   python src/show_stops.py data/raw/20261222.csv --compare      (version A against B, at five sizes of circle)
# It prints distances from the first point, never coordinates, so the output is safe to share.

IST = timezone(timedelta(hours=5, minutes=30))


def show(points, stops):
    print(f"{len(points)} points -> {len(stops)} stops\n")
    print("from          to            minutes  points  metres from the first point")
    for stop in stops:
        minutes = round((stop.end - stop.start).total_seconds() / 60)
        away = round(distance_m(points[0].lat, points[0].lon, stop.lat, stop.lon))
        print(f"{stop.start.astimezone(IST):%d %b %H:%M}  {stop.end.astimezone(IST):%d %b %H:%M}"
              f"  {minutes:7}  {stop.points:6}  {away:6}")


def compare(points):
    print("circle   stops with A   stops with B")
    for radius in (25, 30, 40, 50, 75):
        a, b = (len(find_stops(points, radius, version=version)) for version in "AB")
        print(f"{radius:4} m   {a:12}   {b:12}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", nargs="+", help="one or more days")
    parser.add_argument("--version", choices="AB", default="B")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()

    points = sorted(point for path in args.csv for point in load_points(path))
    if args.compare:
        compare(points)
    else:
        show(points, find_stops(points, version=args.version))


if __name__ == "__main__":
    main()
