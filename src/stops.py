from datetime import datetime, timedelta
from typing import NamedTuple

from geo import distance_m

# Brick 1's one job: raw points in, stops out. It doesn't name places, and it can't tell a cafe from a traffic jam.


class Stop(NamedTuple):
    start: datetime
    end: datetime
    lat: float          # the pin: the average of the group's points
    lon: float
    points: int
    accuracy: float     # the average of its points, in metres


def middle(group):
    return sum(p.lat for p in group) / len(group), sum(p.lon for p in group) / len(group)


def find_stops(points, radius_m=50, min_minutes=3, version="B"):
    # Version A measures every point from the group's FIRST point.
    # Version B measures from the MIDDLE of the group, which moves a little as each point joins.
    stops = []
    i = 0
    while i < len(points):
        group = [points[i]]
        for point in points[i + 1:]:
            lat, lon = middle(group) if version == "B" else (group[0].lat, group[0].lon)
            if distance_m(lat, lon, point.lat, point.lon) > radius_m:
                break                       # too far: this group is finished
            group.append(point)

        if group[-1].time - group[0].time >= timedelta(minutes=min_minutes):
            accuracy = sum(p.accuracy for p in group) / len(group)
            stops.append(Stop(group[0].time, group[-1].time, *middle(group), len(group), accuracy))
            i += len(group)                 # a stop: carry on after it
        else:
            i += 1                          # just passing through: try again from the next point
    return stops
