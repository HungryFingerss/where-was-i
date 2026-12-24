import json
import time
import urllib.parse
import urllib.request
from math import cos, radians

from geo import distance_m

# Brick 2's one job: a spot in, the places the map knows nearby out, nearest first. It never says which one is right (D19).
# It asks OpenStreetMap (the Nominatim server). Who may be asked about, and when, is decided in save_candidates.py.

URL = "https://nominatim.openstreetmap.org/search?"
APP = "where-was-i/0.1 (personal project)"       # the server's rules: say who you are, at most 1 request a second

RADIUS_M = 100
MOST = 10
SAME_SPOT_M = 25                                 # two visits to one place never land on exactly the same pin

# The server only finds the kinds we ask for, one request each, so ask widely. I never see these, only the names.
KINDS = [f"{key}={value}" for key, values in {
    "amenity": "restaurant cafe fast_food ice_cream bar pub place_of_worship hospital clinic doctors dentist pharmacy bank "
               "school college library cinema theatre fuel community_centre",
    "shop": "supermarket convenience bakery confectionery mall department_store clothes shoes jewelry electronics "
            "mobile_phone books hairdresser beauty",
    "leisure": "fitness_centre park sports_centre",
    "tourism": "hotel guest_house hostel museum attraction",
}.items() for value in values.split()]


class TooSlow(Exception):
    pass


def ask_osm(lat, lon, kind):
    # Every place of one kind in a square around the spot, a bit wider than needed so that a nearby pin can reuse it.
    up = (RADIUS_M + SAME_SPOT_M) / 111_195      # metres -> degrees
    side = up / cos(radians(lat))
    query = urllib.parse.urlencode({
        "q": f"[{kind}]", "bounded": 1, "limit": 40, "format": "jsonv2", "accept-language": "en",
        "viewbox": f"{lon - side:.5f},{lat + up:.5f},{lon + side:.5f},{lat - up:.5f}"})
    request = urllib.request.Request(URL + query, headers={"User-Agent": APP})
    with urllib.request.urlopen(request, timeout=20) as response:
        found = json.load(response)
    time.sleep(1.1)
    return [{"name": place["name"], "kind": place["type"], "lat": float(place["lat"]), "lon": float(place["lon"]),
             "source_id": f"{place['osm_type']}/{place['osm_id']}"}
            for place in found if place.get("name")]


def ask_all(lat, lon, stop_by):
    places = []
    for kind in KINDS:
        if time.monotonic() > stop_by:
            raise TooSlow
        places += ask_osm(lat, lon, kind)
    return places


def nearest(places, lat, lon):
    # The candidates: within the circle, nearest first, no repeats, all unsure.
    candidates = {}
    for place in places:
        away = round(distance_m(lat, lon, place["lat"], place["lon"]))
        if away <= RADIUS_M:
            candidates[place["name"], away] = {"name": place["name"], "metres": away, "source_id": place["source_id"],
                                               "lat": place["lat"], "lon": place["lon"]}
    return sorted(candidates.values(), key=lambda candidate: candidate["metres"])[:MOST]
