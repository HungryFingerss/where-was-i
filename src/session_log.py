import json
import uuid
from datetime import datetime, timedelta, timezone

import db
from naming import ASK

# Its one job: write down everything that happens in a chat, and read it back. Everything is kept (D34).
# What the model gets to see of it is decided in memory.py.

SILENCE = timedelta(hours=1)                     # an hour without a word, and the next message starts a new session

KINDS = ("user", "reasoning", "tool_call", "tool_result", "reply", "summary", "question")
JUST_NOW = timedelta(minutes=2)


def begin(user_id, now=None):
    # Something new is said: does it carry on, or start a new session? Returns (session, turn).
    # After a question from the agent it always carries on, however late I answer. Otherwise it would have forgotten what
    # it asked.
    now = now or datetime.now(timezone.utc)
    rows, _ = db.call("GET", "messages", {"select": "session_id,turn,at,kind", "user_id": f"eq.{user_id}", "order": "id.desc",
                                          "limit": 1})
    if rows and (rows[0]["kind"] == "question" or now - db.to_time(rows[0]["at"]) <= SILENCE):
        return rows[0]["session_id"], rows[0]["turn"] + 1
    return str(uuid.uuid4()), 1


def save(user_id, session, turn, kind, content, **more):
    # One thing that happened, written the moment it happens. more: call_id, waiting, covers, model, tokens.
    if kind not in KINDS:
        raise ValueError(f"unknown kind: {kind}")
    db.call("POST", "messages", {}, [{"user_id": user_id, "session_id": session, "turn": turn, "kind": kind,
                                      "content": content, **more}], "return=minimal")


def save_question(user_id, text, now=None):
    # The agent speaks first (asking.py). Returns the message's id, so the app can find it.
    session, turn = begin(user_id, now)
    rows, _ = db.call("POST", "messages", {"select": "id"}, [{"user_id": user_id, "session_id": session, "turn": turn,
                                                              "kind": "question", "content": text}], "return=representation")
    return rows[0]["id"]


def in_the_middle(user_id, now=None):
    # Is this a bad moment for a new question? Yes while we are talking, and while a tool waits for my answer: my "yes" would
    # go to the wrong question.
    now = now or datetime.now(timezone.utc)
    rows, _ = db.call("GET", "messages", {"select": "id,session_id,turn,at,kind,content,call_id,waiting",
                                          "user_id": f"eq.{user_id}", "kind": "neq.summary", "order": "id.desc", "limit": 30})
    if not rows or rows[0]["kind"] == "question":
        return False
    silent = now - db.to_time(rows[0]["at"])
    last = [row for row in reversed(rows) if (row["session_id"], row["turn"]) == (rows[0]["session_id"], rows[0]["turn"])]
    return silent <= JUST_NOW or silent <= SILENCE and question(last) is not None


def save_call(user_id, session, turn, call, **more):
    save(user_id, session, turn, "tool_call", json.dumps({"name": call.name, "arguments": call.arguments}),
         call_id=call.id, **more)


def last_summary(user_id):
    rows, _ = db.call("GET", "messages", {"select": "content,covers", "user_id": f"eq.{user_id}", "kind": "eq.summary",
                                          "order": "id.desc", "limit": 1})
    return rows[0] if rows else None


def read_after(user_id, message):
    # Everything said and done after this message, in every session. Summaries are not something that was said.
    return db.read_all("messages", {"select": "id,session_id,turn,at,kind,content,call_id,waiting", "user_id": f"eq.{user_id}",
                                    "id": f"gt.{message}", "kind": "neq.summary", "order": "id"})


def read_chat(user_id, most=100):
    # What we said to each other, oldest first, for the screen. Only the newest messages, and nothing that went on behind them.
    rows, _ = db.call("GET", "messages", {"select": "id,at,kind,content", "user_id": f"eq.{user_id}",
                                          "kind": "in.(user,reply,question)", "order": "id.desc", "limit": most})
    return [{"id": row["id"], "at": row["at"], "mine": row["kind"] == "user", "text": row["content"]} for row in reversed(rows)]


def as_talk(rows):
    # The way the model wants to see it. Reasoning stays out: it was for that moment.
    answers = {row["call_id"]: row["content"] for row in rows if row["kind"] == "tool_result"}
    talk = []
    for row in rows:
        if row["kind"] == "user":
            talk.append({"role": "user", "content": row["content"]})
        elif row["kind"] in ("reply", "question"):
            talk.append({"role": "assistant", "content": row["content"]})
        elif row["kind"] == "tool_call" and row["call_id"] in answers:       # one that broke off halfway would confuse it
            asked = json.loads(row["content"])
            call = {"id": row["call_id"], "type": "function",
                    "function": {"name": asked["name"], "arguments": json.dumps(asked["arguments"] or {})}}
            talk += [{"role": "assistant", "content": "", "tool_calls": [call]},
                     {"role": "tool", "tool_call_id": row["call_id"], "content": answers[row["call_id"]]}]
    return talk


def question(rows):
    # What the last turn ended with, if a tool asked me something: (the tool, the change that waits or None). Else None.
    # It counts only for my very next message.
    last = [row for row in rows if rows and row["turn"] == rows[-1]["turn"]]
    results = [row for row in last if row["kind"] == "tool_result"]
    if not results or ASK not in results[-1]["content"]:
        return None
    name = next(json.loads(row["content"])["name"] for row in last
                if row["kind"] == "tool_call" and row["call_id"] == results[-1]["call_id"])
    return name, results[-1]["waiting"]
