import json
import sys
import threading
import time
import urllib.error
import urllib.request
from getpass import getpass
from pathlib import Path

import uvicorn

import db
from load import as_row
from points import load_points
from server import app

# A test with a real login: log in, and send the server 20 points that are already saved.
#   python src/try_login.py                                         (starts the server on this laptop)
#   python src/try_login.py https://your-server.example            (the real one, online)
# The login comes from my_email and my_password in .env, or from the keyboard if they aren't there. It goes to Supabase
# and nowhere else. Neither the password nor the token is printed.

HERE = "http://127.0.0.1:8765"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "20261222.csv"


def post(url, body, headers):
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def log_in(env):
    status, reply = post(f"{env['SUPABASE_URL'].rstrip('/')}/auth/v1/token?grant_type=password",
                         {"email": env.get("my_email") or input("email: ").strip(),
                          "password": env.get("my_password") or getpass("password (nothing will show): ")},
                         {"apikey": env["SUPABASE_PUBLISHABLE_KEY"], "User-Agent": "where-was-i/0.1"})
    if status != 200:
        sys.exit(f"login failed: {reply.get('msg') or reply.get('error_description') or status}")
    return reply["access_token"]


def start_here():
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    return HERE


def main():
    address = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else None
    if address and not address.startswith("https://"):
        sys.exit("the address must start with https://, so the ticket travels locked")
    env = db.settings()
    token = log_in(env)
    print("1. logged in, and got a real ticket")

    address = address or start_here()
    print(f"   the server: {address}")

    me = env["my_user_id"]
    before = db.count("points", me), db.count("stops", me)
    batch = [as_row(me, point) for point in load_points(RAW)[:20]]
    for row in batch:
        del row["user_id"]                       # the phone never says who it is: the ticket does
    status, reply = post(f"{address}/points", {"points": batch},
                         {"Authorization": f"Bearer {token}", "User-Agent": "where-was-i/0.1"})
    if status != 200:
        sys.exit(f"2. the server said no ({status}): {reply}")
    print(f"2. sent {len(batch)} points, and heard 'got it' for {len(reply['saved'])}")
    after = db.count("points", me), db.count("stops", me)
    print(f"3. points before and after: {before[0]}, {after[0]}. stops: {before[1]}, {after[1]}")
    print("all good" if len(reply["saved"]) == 20 and before == after else "something is off: tell Claude")


if __name__ == "__main__":
    main()
