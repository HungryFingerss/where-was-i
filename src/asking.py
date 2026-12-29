import sys
from datetime import datetime, timedelta, timezone

import db
import push
import session_log
import timeline
from geo import distance_m
from names import ask_street
from save_candidates import HOME_M, LONG_ENOUGH, PRIVATE_M

# Its one job: ask me about a stop without a name, while I still remember it (D43, D47). A job runs it every 15 minutes, 5
# minutes after the one that asks the map.
#   python src/asking.py
# Every stop is asked about once, never home, and never a place that already has a name. The words come from here, not from
# the model. The question goes into the chat first, and then a notification says it's there. So nothing is lost if I
# swipe it away.

TOO_OLD = timedelta(hours=6)                     # after a day without internet, don't ask about the whole day at once
MOST_GUESSES = 3


def ready(stop, places):
    # Still there: after about 18 minutes, two heartbeats. Left: always.
    if stop["place_id"] or stop["asked_at"]:
        return False
    if stop["status"] == "ongoing" and stop["end"] - stop["start"] < LONG_ENOUGH:
        return False
    return all(distance_m(place["lat"], place["lon"], stop["lat"], stop["lon"]) > HOME_M for place in places)


def near_home(stop, places):
    return any(place["private"] and distance_m(place["lat"], place["lon"], stop["lat"], stop["lon"]) <= PRIVATE_M
               for place in places)


def clock(time):
    return f"{time.astimezone(timeline.IST):%I:%M %p}".lstrip("0").lower()


def when(time, now):
    day, today = (one.astimezone(timeline.IST).date() for one in (time, now))
    return clock(time) if day == today else f"{clock(time)} yesterday" if day == today - timedelta(days=1) else \
        f"{clock(time)} on {time.astimezone(timeline.IST):%A}"


def words(stop, close_to_home, guesses, now):
    # The stop number is always in it, so I can name any stop later, even after swiping four questions away.
    number = f"stop {stop['number']}"
    spot = "close to home" if close_to_home else f"near {stop['street']}" if stop.get("street") else "at a place I don't know"
    if stop["status"] == "ongoing":
        text = f"You've been {spot} since {when(stop['start'], now)} ({number}). What is this place?"
    else:
        text = f"You were {spot} from {clock(stop['start'])} to {when(stop['end'], now)} ({number}). What was it, and how was it?"
    if guesses:
        names = [guess["name"] for guess in guesses[:MOST_GUESSES]]
        text += f" The map's guess is {names[0]}." if len(names) == 1 else \
            f" The map's guesses are {', '.join(names[:-1])} and {names[-1]}."
    return text


def claim(stop, now):
    # Marked first, and only if nobody else did. So two runs at the same moment can't ask the same thing twice.
    rows, _ = db.call("PATCH", "stops", {"id": f"eq.{stop['id']}", "asked_at": "is.null", "select": "id"},
                      {"asked_at": now.isoformat()}, "return=representation")
    return bool(rows)


def run(now=None):
    now = now or datetime.now(timezone.utc)
    done = {"asked": 0, "waiting": 0, "busy": 0, "pushed": 0}
    stops = [timeline.with_times(row) for row in db.read_all("stops", {
        "select": "*", "place_id": "is.null", "asked_at": "is.null", "end_time": f"gte.{(now - TOO_OLD).isoformat()}",
        "order": "start_time"})]
    for user_id in dict.fromkeys(stop["user_id"] for stop in stops):
        places = timeline.read_places(user_id)
        if not any(place["private"] for place in places):        # no home saved yet, so any stop could be home
            continue
        mine = [stop for stop in stops if stop["user_id"] == user_id and ready(stop, places)]
        if mine and session_log.in_the_middle(user_id, now):     # I'm talking, or a yes is still open: next time
            done["busy"] += len(mine)
            continue
        for stop in mine:
            hidden = near_home(stop, places)
            if not stop["looked_up_at"] and not hidden:
                if not stop["noticed_at"]:                       # give the map one more run, then ask without its guesses
                    db.change("stops", stop["id"], {"noticed_at": now.isoformat()})
                    done["waiting"] += 1
                    continue
                if stop["street"] is None:
                    try:
                        stop["street"] = ask_street(stop["lat"], stop["lon"])
                    except OSError:
                        pass
            if not claim(stop, now):
                continue
            text = words(stop, hidden, [] if hidden else timeline.read_guesses(stop["id"]), now)
            message = session_log.save_question(user_id, text, now)
            done["asked"] += 1
            done["pushed"] += notify(user_id, stop["number"], message)
    return done


def notify(user_id, number, message):
    # Google only learns that there is a question, and its number. The app gets the words from our own server.
    try:
        return push.send(user_id, which=f"stop {number}", stop=number, message=message)["sent"]
    except (push.PushError, db.DatabaseError) as error:          # the question is in the chat all the same
        print(f"no notification: {error}")
        return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run())
