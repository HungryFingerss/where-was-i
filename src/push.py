import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import jwt

import phones

# Its one job: hand a message to Google (Firebase Cloud Messaging), which delivers it to my phones.
# It sends only the information. The app decides whether to show it, because only the app knows if I'm logged in (D46).

KEY = "firebase_key"                             # its name on Vercel: the whole content of the key file
KEY_FILE = Path(__file__).resolve().parent.parent / "data" / "firebase-key.json"      # on the laptop. git ignores data/
PASSES = "https://oauth2.googleapis.com/token"
MAY = "https://www.googleapis.com/auth/firebase.messaging"       # the pass is good for sending messages, nothing else
TOO_LATE = "10800s"                              # a phone that is off for 3 hours doesn't get an old question any more

_pass = {"text": None, "ends": 0}


class PushError(Exception):
    pass


class TryLater(PushError):
    pass


def read_key():
    text = os.environ.get(KEY) or (KEY_FILE.read_text(encoding="utf-8") if KEY_FILE.exists() else None)
    if not text:
        raise PushError(f"missing setting: {KEY}")
    try:
        key = json.loads(text)
        return {name: key[name] for name in ("project_id", "client_email", "private_key")}
    except (ValueError, KeyError, TypeError):
        raise PushError(f"{KEY} is not a Firebase key file") from None       # never print what is in it


def post(url, body, headers):
    # Returns (the code, the answer).
    request = urllib.request.Request(url, body, {"User-Agent": "where-was-i/0.1", **headers})
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            return answer.status, json.load(answer)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except ValueError:
            return error.code, {}
    except (OSError, ValueError) as error:
        raise TryLater(f"can't reach Google: {type(error).__name__}") from None


def get_pass(key):
    # We sign a note with the secret key, and Google gives a pass for an hour. The key itself never leaves the server.
    now = int(time.time())
    if _pass["text"] and now < _pass["ends"]:
        return _pass["text"]
    try:
        note = jwt.encode({"iss": key["client_email"], "scope": MAY, "aud": PASSES, "iat": now, "exp": now + 3600},
                          key["private_key"], algorithm="RS256")
    except (ValueError, TypeError, jwt.PyJWTError):
        raise PushError(f"the private key in {KEY} can't be read") from None
    code, answer = post(PASSES, urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": note}).encode(),
        {"Content-Type": "application/x-www-form-urlencoded"})
    if code >= 500 or code == 429:
        raise TryLater(f"Google gives no pass right now ({code})")
    if code != 200:
        raise PushError(f"Google refused our key ({code}: {answer.get('error')})")
    _pass.update(text=answer["access_token"], ends=now + int(answer.get("expires_in", 3600)) - 300)      # 5 minutes to spare
    return _pass["text"]


def send_one(key, google_id, data):
    # "sent" means Google has taken it. It doesn't mean that I have seen it.
    body = {"message": {"fid": google_id, "data": data, "android": {"priority": "HIGH", "ttl": TOO_LATE}}}
    code, answer = post(f"https://fcm.googleapis.com/v1/projects/{key['project_id']}/messages:send", json.dumps(body).encode(),
                        {"Authorization": f"Bearer {get_pass(key)}", "Content-Type": "application/json"})
    problem = answer.get("error") or {}
    reasons = [detail.get("errorCode") for detail in problem.get("details", [])]
    if code == 200:
        return "sent"
    if "UNREGISTERED" in reasons:                # the app is gone from that phone
        return "dead"
    if code == 401:
        _pass.update(text=None, ends=0)          # the pass was refused: get a new one next time
    if code in (401, 429) or code >= 500:
        return "later"
    raise PushError(f"Google refused the message ({code}: {reasons or problem.get('status')})")


def send(user_id, **data):
    # To every living phone of mine. which: the same one again replaces the notification instead of adding one.
    data = {name: str(value) for name, value in data.items()}    # Google only takes words
    key = read_key()
    done = {"sent": 0, "dead": 0, "later": 0}
    for phone in phones.living(user_id):
        how = send_one(key, phone["google_id"], data)
        if how == "dead":
            phones.gone(phone["id"], phone["google_id"])
        done[how] += 1
    return done
