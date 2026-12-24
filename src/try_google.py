import json
import sys
import urllib.error
import urllib.request

from db import read_all, settings, to_time
from geo import distance_m
from names import RADIUS_M, SAME_SPOT_M
from save_candidates import PRIVATE_M, close
from stops import Stop

# An experiment: does Google know the places OpenStreetMap doesn't?
#   python src/try_google.py
# It only prints. Google's rules don't allow keeping its names (only its place IDs), so nothing here is saved.
# One request for each spot, and home is never sent.

URL = "https://places.googleapis.com/v1/places:searchNearby"


def ask_google(key, lat, lon):
    body = {"maxResultCount": 20, "rankPreference": "DISTANCE", "languageCode": "en",
            "locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": RADIUS_M}}}
    headers = {"Content-Type": "application/json", "X-Goog-Api-Key": key,
               "X-Goog-FieldMask": "places.displayName,places.location"}      # ask for no more, or the price goes up
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode(), headers), timeout=20) as reply:
            return json.load(reply).get("places", [])
    except urllib.error.HTTPError as error:
        sys.exit(f"Google said no ({error.code}): {json.load(error)['error']['message'][:300]}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    env = settings()
    key = env.get("GOOGLE_MAPS_KEY") or sys.exit("missing in .env: GOOGLE_MAPS_KEY")
    rows = read_all("stops", {"select": "*", "user_id": f"eq.{env['my_user_id']}", "status": "eq.closed", "order": "start_time"})
    private = read_all("places", {"select": "lat,lon", "private": "is.true", "order": "id"})
    if not private:
        sys.exit("no private place saved yet: home would be sent")
    asked = []
    for row in rows:
        stop = Stop(to_time(row["start_time"]), to_time(row["end_time"]), row["lat"], row["lon"], row["point_count"], 0)
        if any(close(place, row, PRIVATE_M) for place in private) or any(distance_m(*spot, stop.lat, stop.lon) <= SAME_SPOT_M for spot in asked):
            continue
        asked.append((stop.lat, stop.lon))
        places = ask_google(key, stop.lat, stop.lon)
        print(f"\nstop at {stop.start:%d %b %H:%M} UTC: {len(places)} places")
        for place in places:
            spot = place["location"]
            away = round(distance_m(stop.lat, stop.lon, spot["latitude"], spot["longitude"]))
            print(f"   {away:4} m  {place['displayName']['text']}")


if __name__ == "__main__":
    main()
