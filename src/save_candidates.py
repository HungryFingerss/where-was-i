import sys
import time
import uuid
from datetime import datetime, timezone

import db
from geo import distance_m
from names import SAME_SPOT_M, TooSlow, ask_all, nearest

# The 15-minute job: for each finished stop the map hasn't been asked about, save the places nearby.
#   python src/save_candidates.py
# Running it again, or twice at once, does no harm. A stop near a private place (home) is never sent to the map.

SOURCE = "openstreetmap"

# Two circles around a private place, with one job each (D25):
HOME_M = 50                                      # inside: I was AT that place
PRIVATE_M = 100                                  # inside: never sent to the map. From 50 to 100 m it's a real stop, but
                                                 # it would give away where home is, so its name has to come from me

ONE_RUN = 280                                    # seconds; Vercel ends a run at 300
ONE_LOOKUP = 200                                 # leave this much time, or let the next run do it


def close(one, other, metres):
    return distance_m(one["lat"], one["lon"], other["lat"], other["lon"]) <= metres


def at_private_place(stop, private):
    # The nearest private place, if I was at it. None = I was somewhere else.
    near = [place for place in private if close(place, stop, HOME_M)]
    return min(near, key=lambda place: distance_m(place["lat"], place["lon"], stop["lat"], stop["lon"]), default=None)


def as_row(stop_id, place):
    return {"id": str(uuid.uuid5(uuid.UUID(stop_id), f"{SOURCE}|{place['source_id']}")), "stop_id": stop_id,
            "name": place["name"], "distance_m": place["metres"], "lat": place["lat"], "lon": place["lon"],
            "source": SOURCE, "source_id": place["source_id"]}


def asked_before(stop, private):
    # What the map said about an earlier stop of mine at the same spot. None = never asked.
    earlier = db.read_all("stops", {"select": "id,lat,lon", "user_id": f"eq.{stop['user_id']}",
                                    "looked_up_at": "not.is.null", "order": "start_time"})
    for other in earlier:
        if close(other, stop, SAME_SPOT_M) and not any(close(place, other, PRIVATE_M) for place in private):
            return db.read_all("candidates", {"select": "name,lat,lon,source_id", "stop_id": f"eq.{other['id']}",
                                              "lat": "not.is.null", "order": "id"})
    return None


def run():
    started = time.monotonic()
    done = {"home": 0, "private": 0, "reused": 0, "asked": 0, "left": 0}
    waiting = db.read_all("stops", {"select": "id,user_id,lat,lon,place_id", "status": "eq.closed", "looked_up_at": "is.null",
                                    "order": "start_time"})
    private = db.read_all("places", {"select": "id,user_id,lat,lon", "private": "is.true", "order": "id"})
    for number, stop in enumerate(waiting):
        mine = [place for place in private if place["user_id"] == stop["user_id"]]
        if not mine:                             # no home saved yet, so any stop could be home: send nothing
            done["left"] += 1
            continue
        found = {}
        at = at_private_place(stop, mine)
        if at:
            places, how = [], "home"
            if not stop["place_id"]:             # a name I gave always wins
                found = {"place_id": at["id"]}
        elif any(close(place, stop, PRIVATE_M) for place in mine):
            places, how = [], "private"
        else:
            places, how = asked_before(stop, mine), "reused"
        if places is None:
            if started + ONE_RUN - time.monotonic() < ONE_LOOKUP:
                done["left"] += len(waiting) - number
                break
            try:
                places, how = ask_all(stop["lat"], stop["lon"], started + ONE_RUN), "asked"
            except (TooSlow, OSError) as error:  # the map is slow or away: this stop stays waiting for the next run
                print(f"the map didn't answer: {str(error) or 'too slow'}")
                done["left"] += len(waiting) - number
                break
        candidates = nearest(places, stop["lat"], stop["lon"])
        if candidates:
            db.add_new("candidates", [as_row(stop["id"], place) for place in candidates])
        db.change("stops", stop["id"], {**found, "looked_up_at": datetime.now(timezone.utc).isoformat()})     # last, on purpose
        done[how] += 1
    return done


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run())
