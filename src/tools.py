from datetime import datetime, timedelta, timezone

import naming
import renaming
import timeline

# What the model may ask for. It chooses a tool and fills in the arguments; the code here checks them, because they are a
# guess. A bad argument gets an answer in words, so the model can put it right.
#
# Some questions are only for me. A tool then answers "ASK THE USER", and takes my answer in one extra argument. That
# argument counts only if I was really asked (asked=True, set by the loop). Otherwise it is dropped, so the model can't
# answer for me.

LONGEST = timedelta(days=31)

FIND_STOPS = {"type": "function", "function": {
    "name": "find_stops",
    "description": "Looks up where the user was. For one moment (\"at 4 pm\") give only start, with its time. For a whole day "
                   "give only start, as a date without a time. For anything else (\"between 5 and 8\", \"this week\") give "
                   "start and end. Never widen a moment into a stretch.",
    "parameters": {"type": "object", "required": ["start"], "additionalProperties": False, "properties": {
        "start": {"type": "string", "description": "Indian date and time as YYYY-MM-DD HH:MM, or only YYYY-MM-DD for the whole day"},
        "end": {"type": "string", "description": "The same way. Leave it out for one moment or one whole day."},
    }}}}


NAME_STOP = {"type": "function", "function": {
    "name": "name_stop",
    "description": "Saves the name the user gave for ONE visit, or corrects it. Use only a name the user said or picked. "
                   "It changes that visit only, never other visits to the same place.",
    "parameters": {"type": "object", "required": ["stop", "name"], "additionalProperties": False, "properties": {
        "stop": {"type": "integer", "description": "The stop number, from find_stops"},
        "name": {"type": "string", "description": "The name of the place, as the user said it"},
        "place": {"type": "string", "enum": ["same", "another"], "description":
                  "Only when this tool asked the user, and the user has answered: the same place as before, or another "
                  "one with the same name. Otherwise leave it out."},
    }}}}

RENAME_PLACE = {"type": "function", "function": {
    "name": "rename_place",
    "description": "Corrects the name of a place itself, for example its spelling, for EVERY visit there. It changes nothing "
                   "by itself: it checks, and tells you what to ask the user. After a clear yes the change is made "
                   "for you. If only one visit was somewhere else, use name_stop instead.",
    "parameters": {"type": "object", "required": ["old_name", "new_name"], "additionalProperties": False, "properties": {
        "old_name": {"type": "string", "description": "The name it has now"},
        "new_name": {"type": "string", "description": "The name the user wants"},
        "stop": {"type": "integer", "description":
                 "Only when this tool asked which place is meant, and the user has answered: the number of one visit to "
                 "that place. Otherwise leave it out."},
    }}}}

LONGEST_NAME = 80


class BadArgument(Exception):
    pass


def is_whole_day(text):
    return len(str(text).strip()) <= 10


def to_moment(name, text):
    try:
        moment = datetime.fromisoformat(str(text).strip())
    except ValueError:
        raise BadArgument(f"{name} must be a real date and time written as YYYY-MM-DD HH:MM, not \"{text}\"") from None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timeline.IST)).astimezone(timezone.utc)


def find_stops(user_id, arguments, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        strange = set(arguments or {}) - {"start", "end"}
        if arguments is None or strange or not arguments.get("start"):
            raise BadArgument("find_stops takes start, and end if it is a stretch of time")
        start = to_moment("start", arguments["start"])
        # A date without a time is the whole day, not midnight.
        last = arguments.get("end") or (arguments["start"] if is_whole_day(arguments["start"]) else None)
        end = to_moment("end", last) if last else None
        if last and is_whole_day(last):
            end += timedelta(days=1)
        if start > now:
            raise BadArgument(f"{timeline.full(start)} hasn't happened yet. It is now {timeline.full(now)}")
        if end and end < start:
            raise BadArgument("end is before start")
        if end and end - start > LONGEST:
            raise BadArgument("that is more than 31 days. Ask for a shorter time")
    except BadArgument as problem:
        return f"Not looked up: {problem}."
    return timeline.between(user_id, start, end, now) if end and end > start else timeline.at(user_id, start, now)


def to_name(argument, text):
    if not isinstance(text, str) or not text.strip() or len(text) > LONGEST_NAME:
        raise BadArgument(f"{argument} must be a name, at most {LONGEST_NAME} letters")
    return text


def to_stop(number):
    if isinstance(number, bool) or not str(number).strip().isdecimal():
        raise BadArgument("stop must be a stop number from find_stops, like 14")
    return int(number)


def name_stop(user_id, arguments, asked=False):
    try:
        if arguments is None or set(arguments) - {"stop", "name", "place"}:
            raise BadArgument("name_stop takes stop and name, and place only after the user answered")
        stop, name = to_stop(arguments.get("stop")), to_name("name", arguments.get("name"))
        place = arguments.get("place") or None if asked else None
        if place not in (None, "same", "another"):
            raise BadArgument("place must be same or another")
    except BadArgument as problem:
        return f"Not saved: {problem}."
    return naming.name_stop(user_id, stop, name, place)


def rename_place(user_id, arguments, asked=False):
    # Returns (what to say, the change that waits for a yes, or None).
    try:
        if arguments is None or set(arguments) - {"old_name", "new_name", "stop"}:
            raise BadArgument("rename_place takes old_name and new_name, and stop only after the user answered")
        old, new = (to_name(argument, arguments.get(argument)) for argument in ("old_name", "new_name"))
        stop = to_stop(arguments["stop"]) if asked and arguments.get("stop") is not None else None
    except BadArgument as problem:
        return f"Not changed: {problem}.", None
    return renaming.prepare(user_id, old, new, stop)
