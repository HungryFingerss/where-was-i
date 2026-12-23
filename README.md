# Where Was I

Ask your own location history in plain words: "Where was I last night around 12?", "When was I last at that cafe?"

It started with a restaurant my brother took me to. I remember neither its name nor where it was.

**Status:** early. Two bricks work on my laptop, on my own recordings. There is no server, app or agent yet.

## How it will work

The phone records points and saves them on the phone first → a server groups them into stops and suggests nearby places →
a database remembers → an agent answers, with evidence and how sure it is.

## Built so far

| brick | its one job |
|---|---|
| 1. `src/stops.py` | raw points in, stops out: staying within 50 m for at least 3 minutes |
| 2. `src/names.py` | a stop in, a list of nearby places out (from OpenStreetMap), never claiming to be sure |

What two days of real data taught me:
- Sitting still doesn't look still. Indoors the dot wandered up to 42 m while I sat in my room.
- The stops were right, but the map didn't have either place I went to. It only knew the neighbours.
- So a place will be a name I give once, plus its Wi-Fi fingerprint, plus a rough location.

## Run it

Python 3.10+, no packages. The recordings are CSV files from [GPSLogger](https://github.com/mendhak/gpslogger).

```
python src/show_stops.py data/raw/20261222.csv     # where I stopped
python src/names.py data/raw/20261222.csv          # what's near each stop (sends those stops to OpenStreetMap's Nominatim server)
python -m unittest discover tests
```

`names.py` needs `data/known_places.json` with your home in it, so that home is never sent anywhere:
`[{"name": "home", "lat": 0.0, "lon": 0.0, "radius_m": 100}]`

My recordings aren't in this repo: they show where I live. The tests use made-up points.

- [DESIGN.md](DESIGN.md): every decision, the options, and why
- [PLAN.md](PLAN.md): the bricks

Designed and built together with Claude: it brings the options and writes the code, I make the calls.
