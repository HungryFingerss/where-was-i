import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import db
from geo import distance_m
from names import SAME_SPOT_M, TooSlow, ask_all, ask_street, nearest

# The 15-minute job: for each stop the map hasn't been asked about, once it is over or I've been there for a while, save
# the street and the places nearby.
#   python src/save_candidates.py
# Running it again, or twice at once, does no harm. A stop near a private place (home) is never sent to the map.

SOURCE = "openstreetmap"

# Two circles around a private place, with one job each (D25):
HOME_M = 50                                      # inside: I was AT that place
PRIVATE_M = 100                                  # inside: never sent to the map. From 50 to 100 m it's a real stop, but
                                                 # it would give away where home is, so its name has to come from me

ONE_RUN = 280                                    # seconds; Vercel ends a run at 300
ONE_LOOKUP = 130                                 # one takes about 95. Less time left: let the next run do it

LONG_ENOUGH = timedelta(minutes=17)              # still there after two heartbeats: worth asking about


def close(one, other, metres):
    return distance_m(one["lat"], one["lon"], other["lat"], other["lon"]) <= metres


def at_private_place(stop, private):
    # The nearest private place, if I was at it. None = I was somewhere else.
    near = [place for place in private if close(place, stop, HOME_M)]
    return min(near, key=lambda place: distance_m(place["lat"], place["lon"], stop["lat"], stop["lon"]), default=None)


def long_enough(stop):
    return db.to_time(stop["end_time"]) - db.to_time(stop["start_time"]) >= LONG_ENOUGH


def as_row(stop_id, place):
    return {"id": str(uuid.uuid5(uuid.UUID(stop_id), f"{SOURCE}|{place['source_id']}")), "stop_id": stop_id,
            "name": place["name"], "distance_m": place["metres"], "lat": place["lat"], "lon": place["lon"],
            "source": SOURCE, "source_id": place["source_id"]}


def asked_before(stop, private):
    # What the map said about an earlier stop of mine at the same spot: (places, street). None = never asked.
    # A stop without a street is from before I asked for streets (D40), so it doesn't count.
    earlier = db.read_all("stops", {"select": "id,lat,lon,street", "user_id": f"eq.{stop['user_id']}",
                                    "looked_up_at": "not.is.null", "street": "not.is.null", "order": "start_time"})
    for other in earlier:
        if close(other, stop, SAME_SPOT_M) and not any(close(place, other, PRIVATE_M) for place in private):
            places = db.read_all("candidates", {"select": "name,lat,lon,source_id", "stop_id": f"eq.{other['id']}",
                                                "lat": "not.is.null", "order": "id"})
            return places, other["street"]
    return None


def run():
    started = time.monotonic()
    done = {"home": 0, "private": 0, "reused": 0, "asked": 0, "left": 0}
    waiting = db.read_all("stops", {"select": "id,user_id,lat,lon,place_id,status,start_time,end_time",
                                    "looked_up_at": "is.null", "order": "start_time"})
    waiting = [stop for stop in waiting if stop["status"] == "closed" or long_enough(stop)]
    private = db.read_all("places", {"select": "id,user_id,lat,lon", "private": "is.true", "order": "id"})
    for number, stop in enumerate(waiting):
        mine = [place for place in private if place["user_id"] == stop["user_id"]]
        if not mine:                             # no home saved yet, so any stop could be home: send nothing
            done["left"] += 1
            continue
        if stop["status"] != "closed" and any(close(place, stop, PRIVATE_M) for place in mine):
            continue                             # at home or close to it: nothing to look up, and it isn't over yet
        found = {}
        at = at_private_place(stop, mine)
        if at:
            answer, how = ([], None), "home"
            if not stop["place_id"]:             # a name I gave always wins
                found = {"place_id": at["id"]}
        elif any(close(place, stop, PRIVATE_M) for place in mine):
            answer, how = ([], None), "private"
        else:
            answer, how = asked_before(stop, mine), "reused"
        if answer is None:
            if started + ONE_RUN - time.monotonic() < ONE_LOOKUP:
                done["left"] += len(waiting) - number
                break
            try:
                street = ask_street(stop["lat"], stop["lon"])
                answer, how = (ask_all(stop["lat"], stop["lon"], started + ONE_RUN), street), "asked"
            except (TooSlow, OSError) as error:  # the map is slow or away: this stop stays waiting for the next run
                print(f"the map didn't answer: {str(error) or 'too slow'}")
                done["left"] += len(waiting) - number
                break
        places, street = answer
        if street is not None:                   # "" = asked, and the map knows no street here
            found["street"] = street
        candidates = nearest(places, stop["lat"], stop["lon"])
        if candidates:
            db.add_new("candidates", [as_row(stop["id"], place) for place in candidates])
        db.change("stops", stop["id"], {**found, "looked_up_at": datetime.now(timezone.utc).isoformat()})     # last, on purpose
        done[how] += 1
    return done


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run())
