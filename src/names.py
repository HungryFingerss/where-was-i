import json
import sys
import time
import urllib.parse
import urllib.request
from math import cos, radians
from pathlib import Path

from geo import distance_m
from points import load_points
from stops import find_stops

# Brick 2's one job: "you were around here, and these places are nearby." It never says which one is right (D19).
#   python src/names.py data/raw/20261222.csv
# It asks OpenStreetMap (the Nominatim server). Places in data/known_places.json (home) are recognised here, on the
# laptop: their location is never sent. Answers are kept in data/names.json, so the same spot is never sent twice.

ROOT = Path(__file__).resolve().parent.parent
KNOWN = ROOT / "data" / "known_places.json"      # [{"name": "home", "lat": ..., "lon": ..., "radius_m": 100}]
CACHE = ROOT / "data" / "names.json"
URL = "https://nominatim.openstreetmap.org/search?"
APP = "where-was-i/0.1 (personal project)"       # the server's rules: say who you are, at most 1 request a second

RADIUS_M = 100
MOST = 10

# The server only finds the kinds we ask for, one request each, so ask widely. Jagan never sees these, only the names.
KINDS = [f"{key}={value}" for key, values in {
    "amenity": "restaurant cafe fast_food ice_cream bar pub place_of_worship hospital clinic doctors dentist pharmacy bank "
               "school college library cinema theatre fuel community_centre",
    "shop": "supermarket convenience bakery confectionery mall department_store clothes shoes jewelry electronics "
            "mobile_phone books hairdresser beauty",
    "leisure": "fitness_centre park sports_centre",
    "tourism": "hotel guest_house hostel museum attraction",
}.items() for value in values.split()]


def known_name(stop):
    for place in json.loads(KNOWN.read_text(encoding="utf-8")):
        if distance_m(place["lat"], place["lon"], stop.lat, stop.lon) <= place["radius_m"]:
            return place["name"]
    return None


def ask_osm(lat, lon, kind):
    # Every place of one kind in a square around the spot.
    up = RADIUS_M / 111_195                      # metres -> degrees
    side = up / cos(radians(lat))
    query = urllib.parse.urlencode({
        "q": f"[{kind}]", "bounded": 1, "limit": 40, "format": "jsonv2", "accept-language": "en",
        "viewbox": f"{lon - side:.5f},{lat + up:.5f},{lon + side:.5f},{lat - up:.5f}"})
    request = urllib.request.Request(URL + query, headers={"User-Agent": APP})
    with urllib.request.urlopen(request, timeout=20) as response:
        found = json.load(response)
    time.sleep(1.1)
    return [{"name": place["name"], "kind": place["type"], "lat": float(place["lat"]), "lon": float(place["lon"])}
            for place in found if place.get("name")]


def places_around(lat, lon):
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    keys = {kind: f"{lat:.5f},{lon:.5f},{RADIUS_M}m,{kind}" for kind in KINDS}
    for kind, key in keys.items():
        if key not in cache:
            cache[key] = ask_osm(lat, lon, kind)
            CACHE.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    return [place for key in keys.values() for place in cache[key]]


def nearest(places, lat, lon):
    # The candidates: within the circle, nearest first, no repeats, all unsure.
    candidates = {}
    for place in places:
        away = round(distance_m(lat, lon, place["lat"], place["lon"]))
        if away <= RADIUS_M:
            candidates[place["name"], away] = {"name": place["name"], "kind": place["kind"], "metres": away, "sure": False}
    return sorted(candidates.values(), key=lambda candidate: candidate["metres"])[:MOST]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if not KNOWN.exists():
        sys.exit("data/known_places.json is missing: add home first, so it is never sent")
    for number, stop in enumerate(find_stops(load_points(sys.argv[1])), start=1):
        name = known_name(stop)
        if name:
            print(f"stop {number}: {name} (known, not sent)")
            continue
        candidates = nearest(places_around(stop.lat, stop.lon), stop.lat, stop.lon)
        print(f"stop {number}: not sure. {len(candidates)} places nearby:")
        for candidate in candidates:
            print(f"   {candidate['metres']:4} m  {candidate['name']}")


if __name__ == "__main__":
    main()
