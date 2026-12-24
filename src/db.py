import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# The one door to the database: Supabase's web API, over HTTPS. Keys come from .env, which git ignores, and are never
# printed. The secret key opens everything, so only our own scripts and server may hold it, never the phone.

ENV = Path(__file__).resolve().parent.parent / ".env"
NEEDED = ("SUPABASE_URL", "SUPABASE_SECRET_KEY")


class DatabaseError(Exception):
    pass


def settings():
    # On the laptop: the .env file. On the server there is no file: the same names are set there as environment variables.
    found = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            name, equals, value = line.partition("=")
            if equals and not name.strip().startswith("#"):
                found[name.strip()] = value.strip().strip("\"'")
    found.update({name: os.environ[name] for name in NEEDED if os.environ.get(name)})
    missing = [name for name in NEEDED if not found.get(name)]
    if missing:
        raise DatabaseError(f"missing settings: {', '.join(missing)}")
    return found


def call(method, table, query, rows=None, prefer=""):
    # One request. Returns (the rows that came back, the headers).
    env = settings()
    url = f"{env['SUPABASE_URL'].rstrip('/')}/rest/v1/{table}?{urllib.parse.urlencode(query)}"
    headers = {"apikey": env["SUPABASE_SECRET_KEY"], "Content-Type": "application/json", "Prefer": prefer,
               "User-Agent": "where-was-i/0.1"}
    body = None if rows is None else json.dumps(rows).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers, method=method), timeout=30) as response:
            text = response.read()
            return (json.loads(text) if text else []), response.headers
    except urllib.error.HTTPError as error:
        raise DatabaseError(f"the database said no ({error.code}): {error.read().decode()[:300]}") from None
    except OSError as error:                     # no internet, or no answer in time
        raise DatabaseError(f"can't reach the database: {error}") from None


def add_new(table, rows):
    # Adds the rows whose id isn't there yet. The others are left exactly as they are. Returns the new IDs.
    added, _ = call("POST", table, {"on_conflict": "id", "select": "id"}, rows,
                    "resolution=ignore-duplicates,return=representation")
    return [row["id"] for row in added]


def add_or_update(table, rows):
    # Adds new rows and refreshes the ones already there. Columns that aren't in the rows are left alone.
    call("POST", table, {"on_conflict": "id", "select": "id"}, rows, "resolution=merge-duplicates,return=minimal")


def change(table, row_id, values):
    call("PATCH", table, {"id": f"eq.{row_id}"}, values, "return=minimal")


def read_all(table, query):
    # Every matching row. The database hands over at most 1,000 at a time, so keep asking until a page comes back short.
    rows = []
    while True:
        page, _ = call("GET", table, {**query, "limit": 1000, "offset": len(rows)})
        rows += page
        if len(page) < 1000:
            return rows


def to_time(text):
    # The database trims zeros ("...07.61+00:00"), which older Pythons can't read, so put them back.
    return datetime.fromisoformat(re.sub(r"\.(\d+)", lambda found: "." + found[1].ljust(6, "0"), text))


def count(table, user_id):
    _, headers = call("GET", table, {"select": "id", "user_id": f"eq.{user_id}", "limit": 1}, prefer="count=exact")
    return int(headers["Content-Range"].split("/")[1])
