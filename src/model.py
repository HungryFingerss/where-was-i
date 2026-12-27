import json
import os
import time
import urllib.error
import urllib.request
from typing import NamedTuple

from db import settings

# The one door to the language model. Its one job: send a conversation, bring back what the model said.
# It doesn't know about places, stops or tools of ours, and it never runs a tool: it only reports what the model asked for.
# Almost every company speaks this same format, so moving to another one means changing these lines.

URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
SMALL = "openai/gpt-oss-20b"                     # for easy work, with an allowance of its own
KEY = "groq_key"                                 # its name in .env and on Vercel, never the key itself

TRIES = 3
LONGEST_WAIT = 10                                # seconds. Someone is waiting for an answer, so don't wait longer


class ModelError(Exception):
    pass


class ModelBusy(ModelError):                     # over the limit, or down: the same question may work later
    pass


class Call(NamedTuple):
    # The model asking for a tool. arguments is None if what it wrote can't be read.
    id: str
    name: str
    arguments: dict | None


class Reply(NamedTuple):
    text: str                                    # empty when it asks for a tool instead
    calls: list[Call]
    message: dict                                # the reply as it has to go back into the conversation
    tokens: int
    limits: dict                                 # what the company says is left of our allowance
    reasoning: str = ""                          # what it thought first, for our log


def ask(messages, tools=None, which=None):
    key = os.environ.get(KEY) or settings().get(KEY)
    if not key:
        raise ModelError(f"missing setting: {KEY}")
    body = {"model": which or MODEL, "messages": messages, "temperature": 0}      # 0: the same question, the same answer
    if tools:
        body["tools"] = tools
    for attempt in range(1, TRIES + 1):
        try:
            return read(*post(body, key))
        except ModelBusy as error:
            wait = error.args[1] if len(error.args) > 1 else 2 ** (attempt - 1)
            if attempt == TRIES or wait > LONGEST_WAIT:
                raise
            time.sleep(wait)


def post(body, key):
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "where-was-i/0.1"}
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), headers), timeout=30) as answer:
            return json.load(answer), answer.headers
    except urllib.error.HTTPError as error:
        why = error.read().decode(errors="replace")[:300]
        if error.code == 429:
            raise ModelBusy("over the limit", seconds(error.headers.get("retry-after"))) from None
        if error.code >= 500 or "tool_use_failed" in why:        # it stumbled over its own tool call: ask again
            raise ModelBusy(f"the model is in trouble ({error.code})") from None
        raise ModelError(f"the model said no ({error.code}): {why}") from None
    except OSError as error:                     # no internet, or no answer in time
        raise ModelBusy(f"can't reach the model: {error}") from None


def seconds(text):
    try:
        return max(0.0, float(text))
    except (TypeError, ValueError):
        return 1.0


def read(answer, headers):
    said = answer["choices"][0]["message"]
    message = {"role": "assistant", "content": said.get("content") or ""}
    if said.get("tool_calls"):
        message["tool_calls"] = said["tool_calls"]
        # It has to see its own thinking again when the tool's answer comes back. Without it, it lost its place and wrote
        # the same answer twice. Only until this question is answered: older thinking isn't sent again (session_log.py).
        if said.get("reasoning"):
            message["reasoning"] = said["reasoning"]
    calls = [Call(call["id"], call["function"]["name"], arguments(call["function"]["arguments"]))
             for call in said.get("tool_calls") or []]
    limits = {name.lower().removeprefix("x-ratelimit-"): value for name, value in headers.items()
              if name.lower().startswith("x-ratelimit-")}
    return Reply(message["content"], calls, message, answer.get("usage", {}).get("total_tokens", 0), limits,
                 said.get("reasoning") or "")


def arguments(text):
    # They arrive as text that should be JSON. The model wrote it, so it can be wrong.
    try:
        found = json.loads(text or "{}")
    except json.JSONDecodeError:
        return None
    return found if isinstance(found, dict) else None
