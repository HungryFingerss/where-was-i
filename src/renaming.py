import db
import timeline
from naming import ASK, SAME_PLACE_M, distance, far, plain

# Its one job: correct a place's own name. Every visit there, past and future, gets the new one.
# Moving ONE visit to another place is a different job: naming.py.
#
# It touches many visits at once, so it always takes two steps (D33), and the model has no way around the second one:
#   1. prepare: checks everything, changes nothing, and says exactly what would change.
#   2. apply: called by our own code, only after I clearly said yes (yes.py). The model has no tool for it.


def read_visits(user_id, place_id):
    # The stop numbers of my visits to a place, oldest first.
    return [row["number"] for row in db.read_all("stops", {"select": "number", "user_id": f"eq.{user_id}",
                                                           "place_id": f"eq.{place_id}", "order": "number"})]


def visits(numbers):
    if not numbers:
        return "no visits"
    shown = ", ".join(str(number) for number in numbers[-5:])
    return (f"1 visit: stop {shown}" if len(numbers) == 1 else f"{len(numbers)} visits: stops {shown}" if len(numbers) <= 5
            else f"{len(numbers)} visits, the last ones stops {shown}")


def prepare(user_id, old, new, stop=None):
    # Returns (what to say, the change that waits for my yes, or None).
    # stop is my answer to "which one?": one of my visits to the place I mean. None = I haven't been asked.
    places = timeline.read_places(user_id)
    called = [place for place in places if plain(place["name"]) == plain(old)]
    if not called:
        names = sorted({place["name"] for place in places})
        return f"Not changed: there is no place called {old}. The places with a name: {', '.join(names[:30]) or 'none yet'}.", None
    numbers = {place["id"]: read_visits(user_id, place["id"]) for place in called}

    if stop is not None:
        called = [place for place in called if stop in numbers[place["id"]]]
        if not called:
            return f"Not changed: stop {stop} is not a visit to {old}.", None
    if len(called) > 1:
        home = next((place for place in places if place["private"]), None)
        lines = [f"- {distance(far(place, home)) + ' from home, ' if home else ''}{visits(numbers[place['id']])}" for place in called]
        return (f"Not changed yet. {ASK} there are {len(called)} places called {called[0]['name']}:\n" + "\n".join(lines)
                + "\nWhich one do they mean? Do not choose for them."), None

    place, new = called[0], " ".join(new.split())
    if place["name"] == new:
        return f"Nothing to change: it is already called {new}.", None
    twin = next((other for other in places if other["id"] != place["id"] and plain(other["name"]) == plain(new)
                 and far(other, place) <= SAME_PLACE_M), None)
    if twin:
        return (f"Not changed: there is already a place called {twin['name']}, {distance(far(twin, place))} away, so there would "
                f"be two of them side by side. If it is the same place, name each visit {twin['name']} instead "
                f"({visits(numbers[place['id']])})."), None
    return (f"Not changed yet. {ASK} rename the place {place['name']} to {new}? This changes every visit there "
            f"({visits(numbers[place['id']])}). Yes or no?"), {"place": place["id"], "old": place["name"], "new": new}


def apply(user_id, change):
    # The world may have moved on while I was thinking, so look again before writing.
    place = next((one for one in timeline.read_places(user_id) if one["id"] == change["place"]), None)
    if not place or place["name"] != change["old"]:
        return f"Not changed: {change['old']} was changed in the meantime. Ask for it again."
    db.change("places", place["id"], {"name": change["new"]})
    return (f"Saved: the place {change['old']} is now called {change['new']}, for all its visits "
            f"({visits(read_visits(user_id, place['id']))}).")
