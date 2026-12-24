import uuid

import db
from db import settings, to_time
from points import Point
from stops import find_stops

# Build the stops from the points in the database, and save them. Running it again changes nothing.
# The server calls update_stops after each batch. To rebuild everything by hand: python src/save_stops.py


def stop_id(user_id, stop):
    # Made from when the stop began. While I'm still there its end keeps moving, but its beginning doesn't, so the same
    # stop keeps the same ID, and the name I give it.
    return str(uuid.uuid5(uuid.UUID(user_id), f"stop|{stop.start.isoformat()}"))


def as_row(user_id, stop, last_time):
    # No place_id here on purpose: a name I gave must never be wiped by a rebuild.
    return {"id": stop_id(user_id, stop), "user_id": user_id,
            "start_time": stop.start.isoformat(), "end_time": stop.end.isoformat(),
            "lat": stop.lat, "lon": stop.lon, "point_count": stop.points, "accuracy_m": round(stop.accuracy, 1),
            "status": "ongoing" if stop.end == last_time else "closed"}


def where_to_start(user_id, earliest):
    # A finished stop never changes, so there is no need to go back further than the last one before the new points.
    # Returns the filter for the points to read.
    before = db.read_all("stops", {"select": "id,start_time,end_time,status", "user_id": f"eq.{user_id}",
                                   "start_time": f"lte.{earliest.isoformat()}", "order": "start_time"})
    if not before:
        return {}
    last = before[-1]
    if last["status"] == "closed" and to_time(last["end_time"]) < earliest:
        return {"time": f"gt.{last['end_time']}"}        # carry on after it
    return {"time": f"gte.{last['start_time']}"}         # I may still be there: build this one again


def update_stops(user_id, earliest=None):
    # earliest = the time of the oldest new point. Without it, everything is rebuilt.
    since = where_to_start(user_id, earliest) if earliest else {}
    rows = db.read_all("points", {"select": "time,lat,lon,accuracy_m,provider", "user_id": f"eq.{user_id}", **since,
                                  "order": "time,id"})
    points = [Point(to_time(row["time"]), row["lat"], row["lon"], row["accuracy_m"] or 0, row["provider"]) for row in rows]
    stops = [as_row(user_id, stop, points[-1].time) for stop in find_stops(points)]
    if stops:
        db.add_or_update("stops", stops)

    # A point that arrives late can change where a stop begins, and leave its old row behind. Say so, never delete.
    if points:
        saved = db.read_all("stops", {"select": "id", "user_id": f"eq.{user_id}",
                                      "start_time": f"gte.{points[0].time.isoformat()}", "order": "id"})
        old = {row["id"] for row in saved} - {stop["id"] for stop in stops}
        if old:
            print(f"{len(old)} saved stops no longer match the points: look at them")
    return len(points), len(stops)


def main():
    user_id = settings()["my_user_id"]
    points, stops = update_stops(user_id)
    print(f"{points} points -> {stops} stops; in the database now: {db.count('stops', user_id)}")


if __name__ == "__main__":
    main()
