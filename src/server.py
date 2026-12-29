import hmac
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

sys.path.insert(0, str(Path(__file__).resolve().parent))      # so Vercel finds the files next to this one
import agent
import asking
import db
import phones
import session_log
from auth import BadToken, user_from
from model import ModelError
from save_candidates import run
from save_stops import update_stops

# The hub. /points: the phone sends points, hears back which ones are safely saved, and the stops are brought up to date.
# /ask: the phone sends what I said, and gets the agent's reply. /chat: what we said before, to show when the app opens.
# /jobs/questions: the same, 5 minutes later, to ask me about stops without a name.
# /phone: the phone says where Google can reach it, or that I logged out.
# /jobs/nearby-places: Vercel calls it every 15 minutes (see vercel.json) to look up what is near new stops.
#   python -m uvicorn server:app --app-dir src        (on the laptop, at http://127.0.0.1:8000)

app = FastAPI(title="Where Was I", docs_url=None, redoc_url=None, openapi_url=None)      # no public manual
ticket = HTTPBearer(auto_error=False)
MOST_POINTS = 100                                # a phone that was offline for a day sends several batches


# Check 1: whose phone is it?
def current_user(shown: HTTPAuthorizationCredentials | None = Depends(ticket)):
    if shown is None:
        raise HTTPException(401, "log in first")
    try:
        return user_from(shown.credentials)
    except BadToken:
        raise HTTPException(401, "this token is not valid: log in again")
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "can't check tokens right now: try again")


# Check 2: does each point make sense? Anything that doesn't fit is refused before our code runs.
class PointIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)     # a user_id sent by the phone is refused too

    id: UUID
    time: AwareDatetime                          # must say its time zone
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    speed: float | None = Field(default=None, ge=0)
    provider: str | None = Field(default=None, max_length=20)
    battery: int | None = Field(default=None, ge=0, le=100)

    @field_validator("time")
    @classmethod
    def not_in_the_future(cls, time):
        if time > datetime.now(timezone.utc) + timedelta(minutes=5):      # phone clocks are a little off
            raise ValueError("this time hasn't happened yet")
        return time.astimezone(timezone.utc)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[PointIn] = Field(min_length=1, max_length=MOST_POINTS)


# Check 3: is it new? The database skips an ID it already has.
@app.post("/points")
def receive_points(batch: Batch, user_id: str = Depends(current_user)):
    rows = {str(point.id): {**point.model_dump(mode="json"), "user_id": user_id} for point in batch.points}
    try:
        db.add_new("points", list(rows.values()))
        # Name every point that is now safe, not only the new ones. If our last reply got lost, the phone sends the same
        # points again, and it has to hear "got it" for those too, or it would send them forever.
        safe = db.read_all("points", {"select": "id", "user_id": f"eq.{user_id}", "id": f"in.({','.join(rows)})",
                                      "order": "id"})
    except db.DatabaseError as error:
        print(error)                             # for our own log; the phone only hears that it should retry
        raise HTTPException(503, "couldn't save: send them again later")

    # The points are safe now, so the phone gets its "got it" even if this part fails. The next batch catches up.
    try:
        update_stops(user_id, min(point.time for point in batch.points))
    except db.DatabaseError as error:
        print(f"stops not updated: {error}")
    return {"saved": [row["id"] for row in safe]}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)


@app.post("/ask")
def ask(question: Question, user_id: str = Depends(current_user)):
    try:
        return {"reply": agent.answer(user_id, question.text)}
    except (db.DatabaseError, ModelError) as error:
        print(error)
        raise HTTPException(503, "the agent can't answer right now: try again later")


@app.get("/chat")
def chat(user_id: str = Depends(current_user)):
    try:
        return {"messages": session_log.read_chat(user_id)}
    except db.DatabaseError as error:
        print(error)
        raise HTTPException(503, "the database is away: try again later")


class Phone(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID                                     # made by our app
    google_id: str = Field(pattern=r"^[A-Za-z0-9_-]{10,200}$")


@app.post("/phone")
def phone_seen(phone: Phone, user_id: str = Depends(current_user)):
    try:
        phones.seen(user_id, str(phone.id), phone.google_id)
    except db.DatabaseError as error:
        print(error)
        raise HTTPException(503, "couldn't save: try again later")
    return {"saved": True}


class PhoneOff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID


@app.post("/phone/off")
def phone_off(phone: PhoneOff, user_id: str = Depends(current_user)):
    try:
        phones.logged_out(user_id, str(phone.id))
    except db.DatabaseError as error:
        print(error)
        raise HTTPException(503, "couldn't save: try again later")
    return {"saved": True}


# Vercel shows the CRON_SECRET we set there. Without the right one, or if none is set, the job doesn't run.
def only_vercel(shown: HTTPAuthorizationCredentials | None = Depends(ticket)):
    secret = os.environ.get("CRON_SECRET", "")
    if not secret or shown is None or not hmac.compare_digest(shown.credentials.encode(), secret.encode()):
        raise HTTPException(401, "not for you")


@app.post("/jobs/nearby-places", dependencies=[Depends(only_vercel)])
def nearby_places():
    try:
        done = run()
    except db.DatabaseError as error:
        print(error)
        raise HTTPException(503, "the database is away: the next run will do it")
    print(done)
    return done


@app.post("/jobs/questions", dependencies=[Depends(only_vercel)])
def questions():
    try:
        done = asking.run()
    except db.DatabaseError as error:
        print(error)
        raise HTTPException(503, "the database is away: the next run will do it")
    print(done)
    return done
