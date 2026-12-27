from datetime import datetime, timedelta, timezone

import db
from geo import distance_m
from save_candidates import at_private_place
from stops import SILENCE

# Its one job: turn a time, or a stretch of time, into plain sentences about where I was. Every sentence comes from the
# data: a place with its name, a place without one, moving, or "nothing was recorded". The model only has to pass it on,
# so whatever is unsure is said here, in words, and not left for it to guess.

IST = timezone(timedelta(hours=5, minutes=30))
NEAR_M = 100                                     # how far away a place can be and still be a guess
MOST = 40                                        # lines in one answer


# ---- reading ----

def read_stops(user_id, start, end):
    # The stops that touch this time, oldest first.
    return [with_times(row) for row in db.read_all("stops", {
        "select": "*", "user_id": f"eq.{user_id}", "start_time": f"lte.{end.isoformat()}",
        "end_time": f"gte.{start.isoformat()}", "order": "start_time"})]


def one_stop(user_id, when, side):
    # The last stop that ended before this moment, or the first that began after it.
    column, how, order = ("end_time", "lt", "end_time.desc") if side == "before" else ("start_time", "gt", "start_time")
    rows, _ = db.call("GET", "stops", {"select": "*", "user_id": f"eq.{user_id}", column: f"{how}.{when.isoformat()}",
                                       "order": order, "limit": 1})
    return with_times(rows[0]) if rows else None


def with_times(row):
    return {**row, "start": db.to_time(row["start_time"]), "end": db.to_time(row["end_time"])}


def read_moments(user_id, start, end):
    # When points were recorded in this time, with the last one before it and the first one after it.
    def edge(how, order):
        rows, _ = db.call("GET", "points", {"select": "time", "user_id": f"eq.{user_id}", "time": how, "order": order,
                                            "limit": 1})
        return [row["time"] for row in rows]

    inside = db.read_all("points", {"select": "time", "user_id": f"eq.{user_id}", "order": "time,id",
                                    "and": f"(time.gte.{start.isoformat()},time.lte.{end.isoformat()})"})
    return [db.to_time(time) for time in (edge(f"lt.{start.isoformat()}", "time.desc") + [row["time"] for row in inside]
                                          + edge(f"gt.{end.isoformat()}", "time"))]


def last_moment(user_id):
    rows, _ = db.call("GET", "points", {"select": "time", "user_id": f"eq.{user_id}", "order": "time.desc", "limit": 1})
    return db.to_time(rows[0]["time"]) if rows else None


def read_places(user_id):
    return db.read_all("places", {"select": "id,name,lat,lon,private", "user_id": f"eq.{user_id}", "order": "id"})


def read_guesses(stop_id):
    return db.read_all("candidates", {"select": "name,distance_m", "stop_id": f"eq.{stop_id}", "order": "distance_m,id"})


# ---- words ----

def day(time):
    return f"{time.astimezone(IST):%a %d %b %Y}"


def clock(time):
    return f"{time.astimezone(IST):%H:%M}"


def full(time):
    return f"{day(time)}, {clock(time)}"


def from_to(start, end):
    return f"{full(start)} to {clock(end) if day(start) == day(end) else full(end)}"


def how_long(start, end):
    minutes = round((end - start).total_seconds() / 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60} min"


def metres(number):
    if number >= 1000:
        return f"{number / 1000:.1f} km"
    return f"{round(number, -1):.0f} m" if number >= 50 else f"{number:.0f} m"


def where(stop, places):
    # "home (stop 3)", or everything we do know about a stop without a name.
    # Home is marked in the database once a stop is over. For the one I'm still at, the same rule is asked here.
    place = (next((place for place in places if place["id"] == stop["place_id"]), None)
             or at_private_place(stop, [place for place in places if place["private"]]))
    name = place and place["name"]
    if name:
        return f"{name} (stop {stop['number']})"

    def away(place):
        return distance_m(place["lat"], place["lon"], stop["lat"], stop["lon"])

    known = [f"a place with no name yet (stop {stop['number']})"]
    if stop.get("street"):
        known.append(f"near {stop['street']}")
    homes = [f"about {metres(away(place))} from {place['name']}" for place in places if place["private"]]
    known += homes[:1]
    if stop.get("accuracy_m"):
        known.append(f"GPS accurate to about {stop['accuracy_m']:.0f} m")
    mine = [(away(place), f"{place['name']}, which you named before") for place in places
            if not place["private"] and away(place) <= NEAR_M]
    guesses = sorted(mine + [(row["distance_m"], row["name"]) for row in read_guesses(stop["id"])])
    if guesses:
        unsure = ("Only guesses from the map, nearest first: " + "; ".join(f"{name} ({metres(far)} away)" for far, name in guesses[:10]))
    elif stop["looked_up_at"]:
        unsure = "The map has no guess for what it is"
    else:
        unsure = "The map hasn't been asked about it yet"
    return f"{', '.join(known)}. {unsure}"


def still_there(stop):
    return " You had not left when the last point came." if stop["status"] == "ongoing" else ""


def freshness(last, now):
    if not last:
        return "Nothing has ever been recorded."
    return f"The newest data is from {full(last)}, {how_long(last, now)} ago."


# ---- the two questions ----

def at(user_id, moment, now):
    # Where was I at this moment?
    last = last_moment(user_id)
    lines = []
    here = read_stops(user_id, moment, moment)
    if here:
        stop = here[-1]
        lines.append(f"At {full(moment)}: at {where(stop, read_places(user_id))}.")
        lines.append(f"That stop lasted from {from_to(stop['start'], stop['end'])} ({how_long(stop['start'], stop['end'])}).{still_there(stop)}")
    else:
        lines.append(f"At {full(moment)}: {why_not(read_moments(user_id, moment, moment), moment)}.")
        places = read_places(user_id)
        for side, words in (("before", "The stop before"), ("after", "The next stop")):
            stop = one_stop(user_id, moment, side)
            if stop:
                lines.append(f"{words}: {from_to(stop['start'], stop['end'])}, at {where(stop, places)}.{still_there(stop)}")
    return "\n".join(lines + [freshness(last, now)])


def why_not(moments, moment):
    # Not at a stop. Moving, or don't we know?
    before = [time for time in moments if time <= moment]
    after = [time for time in moments if time >= moment]
    if not before:
        return "nothing was recorded, so it is not known where you were. Recording began later"
    if not after:
        return "not known yet, no data has arrived for this time"
    if after[0] - before[-1] > SILENCE:
        return f"nothing was recorded from {from_to(before[-1], after[0])}, so it is not known where you were"
    return "moving, not at a stop"


def between(user_id, start, end, now):
    # What happened from start to end, in order, with nothing left out.
    end = min(end, now)
    places = read_places(user_id)
    lines = []
    stops = read_stops(user_id, start, end)
    for kind, first, last, stop in pieces(stops, read_moments(user_id, start, end), start, end):
        when = f"- {from_to(first, last)} ({how_long(first, last)}): "
        if kind == "stop":
            line = f"at {where(stop, places)}.{still_there(stop)}"
            if stop["start"] < start or stop["end"] > end:
                line += f" The whole stop: {from_to(stop['start'], stop['end'])}."
        else:
            line = {"moving": "moving.", "silent": "nothing was recorded, so it is not known where you were.",
                    "later": "no data has arrived for this time yet."}[kind]
        lines.append(when + line)
    if len(lines) > MOST:
        return (f"{from_to(start, end)} has {len(stops)} stops, too many to list. Ask for a shorter time, such as one day.\n"
                + freshness(last_moment(user_id), now))
    return "\n".join([f"{from_to(start, end)}, Indian time:"] + lines + [freshness(last_moment(user_id), now)])


def pieces(stops, moments, start, end):
    # Cuts the time into (kind, from, to, stop). Kinds: stop, moving, silent, later.
    found, reached = [], start
    for stop in stops:
        found += away(moments, reached, stop["start"])
        first, last = max(start, stop["start"], reached), min(end, stop["end"])
        if last > first:
            found.append(("stop", first, last, stop))
        reached = max(reached, last)
    found += away(moments, reached, end)
    return [piece for piece in found if piece[0] == "stop" or piece[2] - piece[1] >= timedelta(minutes=1)]


def away(moments, start, end):
    # The time between two stops: moving while points kept coming, silent where they didn't.
    if end <= start:
        return []
    edges = [None, *moments, None]
    found = []
    for before, after in zip(edges, edges[1:]):
        first, last = max(start, before or start), min(end, after or end)
        if last <= first:
            continue
        kind = "later" if after is None and before else "silent" if not before or after - before > SILENCE else "moving"
        if found and found[-1][0] == kind == "moving":
            found[-1] = (kind, found[-1][1], last, None)
        else:
            found.append((kind, first, last, None))
    return found
