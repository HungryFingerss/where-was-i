import uuid

import db
import timeline
from geo import distance_m

# Its one job: give one visit a name. The visit then points to a place: one I named before, or a new one.
# Only that visit changes. The database remembers what it was before (sql/004_name_changes.sql).

ASK = "ASK THE USER:"                            # the loop looks for this: it stops there, and waits for my answer
SAME_PLACE_M = 100                               # the same name this close is the same place. Further away: ask me (D30)
SAME_SPOT_M = 50                                 # visits this close may have been to the same place, but GPS can't be sure


def read_stop(user_id, number):
    rows = db.read_all("stops", {"select": "*", "user_id": f"eq.{user_id}", "number": f"eq.{number}", "order": "id"})
    return timeline.with_times(rows[0]) if rows else None


def read_nameless(user_id):
    return [timeline.with_times(row) for row in db.read_all("stops", {
        "select": "id,number,lat,lon,start_time,end_time", "user_id": f"eq.{user_id}", "place_id": "is.null",
        "order": "number"})]


def plain(name):
    return " ".join(name.split()).casefold()


def far(one, other):
    return distance_m(one["lat"], one["lon"], other["lat"], other["lon"])


def distance(number):
    return f"{number / 1000:.1f} km" if number >= 1000 else timeline.metres(number)


def name_stop(user_id, number, name, place=None):
    # place is my answer to the question below: "same" or "another". None = I haven't been asked.
    stop = read_stop(user_id, number)
    if not stop:
        return f"Not saved: there is no stop {number}."
    places = timeline.read_places(user_id)
    alike = sorted((one for one in places if plain(one["name"]) == plain(name)), key=lambda one: far(one, stop))
    nearest = alike[0] if alike else None

    if nearest and not place and far(nearest, stop) > SAME_PLACE_M:
        return (f"Not saved yet. {ASK} there is already a place called {nearest['name']}, "
                f"{distance(far(nearest, stop))} away from stop {number}. Is it the same place, or another one with the "
                f"same name? Do not choose for them.")

    if nearest and place != "another":
        target, words = nearest, f"{nearest['name']}, a place you named before"
    else:
        target = {"id": str(uuid.uuid4()), "user_id": user_id, "name": " ".join(name.split()), "lat": stop["lat"],
                  "lon": stop["lon"]}
        words = f"{target['name']}, a new place"
    visit = f"stop {number} ({timeline.from_to(stop['start'], stop['end'])})"
    if target["id"] == stop["place_id"]:
        return f"Nothing to change: {visit} is already {target['name']}."

    before = next((one["name"] for one in places if one["id"] == stop["place_id"]), None)
    if target is not nearest:
        db.add_new("places", [target])
    db.change("stops", stop["id"], {"place_id": target["id"]})
    said = [f"Saved: {visit} is now {words}." + (f" It was {before} before." if before else ""), "Only this visit changed."]
    others = [f"stop {one['number']} ({timeline.from_to(one['start'], one['end'])})" for one in read_nameless(user_id) if one["id"] != stop["id"] and far(one, stop) <= SAME_SPOT_M]
    if others and not target.get("private"):
        said.append(f"Also without a name, and at about the same spot: {', '.join(others[-3:])}. It may be the same place or "
                    f"one next door, so do not name it unless the user says so.")
    return " ".join(said)
