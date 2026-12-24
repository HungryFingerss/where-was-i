# Where Was I

Ask your own location history in plain words: "Where was I last night around 12?", "When was I last at that cafe?"

It started with a restaurant my brother took me to. I remember neither its name nor where it was.

**Status:** early. The server works on my laptop, on my own recordings. It isn't online yet, and there is no phone app or
agent.

## How it will work

The phone records points and saves them on the phone first → a server groups them into stops and suggests nearby places →
a database remembers → an agent answers, with evidence and how sure it is.

## Built so far

| brick | its one job |
|---|---|
| 1. `src/stops.py` | raw points in, stops out: staying within 50 m for at least 3 minutes |
| 2. `src/names.py` | a spot in, the nearby places out (from OpenStreetMap), never claiming to be sure |
| 3. `sql/`, `src/db.py` | keep it all in Supabase, and never save anything twice |
| 4. `src/server.py`, `src/save_candidates.py` | the only door to the database: checks the login, takes in points, updates the stops, and looks up nearby places in the background |

The four tables ([open the drawing](docs/tables.excalidraw) at excalidraw.com to edit it):

![The four tables: points, stops, candidates and places](docs/tables.png)

What two days of real data taught me:
- Sitting still doesn't look still. Indoors the dot wandered up to 42 m while I sat in my room.
- The stops were right, but the map didn't have either place I went to. It only knew the neighbours.
- So a place will be a name I give once, plus its Wi-Fi fingerprint, plus a rough location.

## Run it

Python 3.10+. The recordings are CSV files from [GPSLogger](https://github.com/mendhak/gpslogger).

```
pip install -r requirements-dev.txt
python -m unittest discover tests                  # no internet needed
python src/show_stops.py data/raw/<day>.csv        # where I stopped; needs no database
```

With a Supabase project: run the two files in `sql/` there, and put `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`,
`SUPABASE_SECRET_KEY` and `my_user_id` in a `.env` file. Then:

```
python src/load.py data/raw/<day>.csv              # save the points
python src/save_stops.py                           # build the stops
python src/save_candidates.py                      # look up nearby places
python -m uvicorn server:app --app-dir src         # the server, on this laptop only
```

The lookups send a stop's location to OpenStreetMap's Nominatim server. Stops near a place marked `private` are never sent,
and until one is saved (home), nothing is sent at all.

My recordings and keys aren't in this repo. The tests use made-up points.

- [DESIGN.md](DESIGN.md): every decision, the options, and why
- [PLAN.md](PLAN.md): the bricks

Designed and built together with Claude: it brings the options and writes the code, I make the calls.
