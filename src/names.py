import json
import time
import urllib.parse
import urllib.request
from math import cos, radians

from geo import distance_m

# Brick 2's one job: a spot in, the places the map knows nearby out, nearest first, and the street. It never says which
# place is right (D19).
# It asks OpenStreetMap (the Nominatim server). Who may be asked about, and when, is decided in save_candidates.py.

URL = "https://nominatim.openstreetmap.org/"
APP = "where-was-i/0.1 (personal project)"       # the server's rules: say who you are, at most 1 request a second

RADIUS_M = 100
MOST = 10
SAME_SPOT_M = 25                                 # two visits to one place never land on exactly the same pin

# The server only finds the kinds we ask for, one request each, so ask widely. I never see these, only the names.
KINDS = [f"{key}={value}" for key, values in {
    "amenity": "restaurant cafe fast_food ice_cream bar pub place_of_worship hospital clinic doctors dentist pharmacy bank "
               "school college library cinema theatre fuel community_centre kindergarten university police post_office "
               "marketplace food_court nightclub events_venue coworking_space bus_station",
    "shop": "supermarket convenience bakery confectionery mall department_store clothes shoes jewelry electronics "
            "mobile_phone books hairdresser beauty greengrocer optician stationery hardware furniture sports car_repair",
    "office": "company it government coworking educational_institution ngo",
    "leisure": "fitness_centre park sports_centre playground pitch garden stadium sports_hall swimming_pool track "
               "bowling_alley amusement_arcade",
    "tourism": "hotel guest_house hostel museum attraction zoo viewpoint",
    "railway": "station",
}.items() for value in values.split()]

# Most of these have no name on the map (of 11 playgrounds in the city centre, none had one). What it is still helps.
NAMELESS = {"playground": "a playground", "park": "a park", "garden": "a garden", "pitch": "a sports ground",
            "track": "a running track", "swimming_pool": "a swimming pool", "sports_hall": "a sports hall"}

# The map puts one pin in the middle of a place. In a big park I can be inside it and still far from that pin, so for these
# I also look further, and keep a place only if I was inside its real outline.
BIG = ["leisure=park", "leisure=garden", "leisure=stadium", "tourism=zoo", "amenity=university"]
BIG_M = 1500


class TooSlow(Exception):
    pass


def get(what, **query):
    query = urllib.parse.urlencode({**query, "format": "jsonv2", "accept-language": "en"})
    request = urllib.request.Request(f"{URL}{what}?{query}", headers={"User-Agent": APP})
    began = time.monotonic()
    with urllib.request.urlopen(request, timeout=20) as response:
        found = json.load(response)
    time.sleep(max(0, began + 1.1 - time.monotonic()))       # one request a second, counted from the start of each
    return found


def ask_osm(lat, lon, kind, metres=RADIUS_M + SAME_SPOT_M):
    # Every place of one kind in a square around the spot, a bit wider than needed so that a nearby pin can reuse it.
    up = metres / 111_195                        # metres -> degrees
    side = up / cos(radians(lat))
    found = get("search", q=f"[{kind}]", bounded=1, limit=40,
                viewbox=f"{lon - side:.5f},{lat + up:.5f},{lon + side:.5f},{lat - up:.5f}")
    return [{"name": place.get("name") or NAMELESS[place["type"]], "kind": place["type"], "lat": float(place["lat"]),
             "lon": float(place["lon"]), "source_id": f"{place['osm_type']}/{place['osm_id']}"}
            for place in found if place.get("name") or place["type"] in NAMELESS]


def inside(lat, lon, outline):
    # Is the spot inside this outline? Walk east from it and count the edges crossed: an odd number means inside.
    # Every ring counts, so a hole in a park is outside it.
    shapes = {"Polygon": lambda c: [c], "MultiPolygon": lambda c: c}.get(outline and outline["type"], lambda c: [])(
        outline and outline["coordinates"])
    odd = False
    for ring in (ring for shape in shapes for ring in shape):
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) / (y2 - y1) * (x2 - x1):
                odd = not odd
    return odd


def ask_inside(lat, lon, places):
    # Which of these places was I inside? A search gives no outlines, so they are asked for here, at most 50 at a time.
    if not places:
        return []
    ids = {place["source_id"]: place for place in places[:50]}
    found = get("lookup", osm_ids=",".join(f"{kind[0].upper()}{number}" for kind, number in (key.split("/") for key in ids)),
                polygon_geojson=1)
    # I was in it, so its pin is where I stood.
    return [{**ids[key], "lat": lat, "lon": lon} for key, outline in
            ((f"{place['osm_type']}/{place['osm_id']}", place.get("geojson")) for place in found)
            if key in ids and inside(lat, lon, outline)]


def ask_all(lat, lon, stop_by):
    places = []
    for ask in ([lambda kind=kind: ask_osm(lat, lon, kind) for kind in KINDS]
                + [lambda kind=kind: ask_inside(lat, lon, ask_osm(lat, lon, kind, BIG_M)) for kind in BIG]):
        if time.monotonic() > stop_by:
            raise TooSlow
        places += ask()
    return places


def ask_street(lat, lon):
    # "Mill Road, Green Park", or only one of the two, or "" if the map knows neither. It is the nearest street, so
    # it says roughly where I was, not which house.
    address = get("reverse", lat=f"{lat:.5f}", lon=f"{lon:.5f}", zoom=17, layer="address").get("address", {})
    area = next((address[part] for part in ("neighbourhood", "residential", "quarter", "suburb", "village", "town")
                 if part in address), None)
    parts = [part for part in (address.get("road"), area) if part and part.isascii()]       # some names have no English
    return ", ".join(dict.fromkeys(parts))


def nearest(places, lat, lon):
    # The candidates: within the circle, nearest first, no repeats, all unsure.
    candidates, seen = [], set()
    for away, place in sorted(((round(distance_m(lat, lon, place["lat"], place["lon"])), place) for place in places),
                              key=lambda pair: pair[0]):
        # The same place can come twice: once by its pin, once because I was inside it. And one "a playground" is enough.
        keys = {place["source_id"], place["name"] if place["name"] in NAMELESS.values() else (place["name"], away)}
        if away <= RADIUS_M and not keys & seen:
            candidates.append({"name": place["name"], "metres": away, "source_id": place["source_id"],
                               "lat": place["lat"], "lon": place["lon"]})
            seen |= keys
    return candidates[:MOST]
