from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

import db
from auth import BadToken, user_from
from save_stops import update_stops

# The hub. For now it has one address: the phone sends points, and hears back which ones are safely saved.
# After each batch, the stops are brought up to date.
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
