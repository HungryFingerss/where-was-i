# Plan: brick by brick

The design and every decision are in `DESIGN.md`. This file says what to build, one brick at a time.

## Rules
- One brick at a time, one job per brick. Small, plain Python, standard library only unless a brick needs more.
- **Never edit anything in `data/raw/`.** It's the raw truth.
- **Never commit `data/`, and never put real coordinates in code, tests, docs or commit messages.** They show where
  Jagan lives. Tests use made-up coordinates.
- A design choice that isn't in `DESIGN.md` goes to Jagan first.

## The bricks (the order after brick 2 is a proposal)

| # | brick | done when |
|---|---|---|
| **1** | **Find the stops** from the raw points, on the laptop | the stops match the hand log |
| 2 | For each stop, list the nearby places from OpenStreetMap, all unsure (D19) | each stop has its nearest 5–10 places |
| 3 | Store raw points and stops in Supabase | loading the same file twice adds nothing |
| 4 | The hub on Vercel: receives points, updates stops | points sent from the phone show up as stops |
| 5 | Asking: the tools, then the agent | the five v1 question types are answered with evidence |
| 6 | Our own phone app (SQLite + outbox + the D17 heartbeat), replacing GPSLogger | a day of recording, with some of it offline, loses nothing |
| 7 | Recognise a named place by its Wi-Fi fingerprint (D20) | a second visit gets its name without asking, and next-door shops aren't mixed up |

Until brick 6, GPSLogger stands in for the app. It can post points to a URL, so brick 4 can be tested with the real phone.

---

# Brick 1: find the stops (done 2026-12-23, version B: D18)

**Its one job:** raw points in, stops out: a spot, a start and an end. It doesn't name places, and it can't tell a cafe
from a traffic jam.

| file | job |
|---|---|
| `src/points.py` | read a GPSLogger CSV |
| `src/geo.py` | metres between two places |
| `src/stops.py` | group points into stops |
| `src/show_stops.py` | print them (distances only, never coordinates) |
| `tests/test_stops.py` | 7 tests on made-up points |

**The rule:** points that stay within 50 m for at least 3 minutes are one stop. Version **A** measures from the group's
first point; version **B** from the middle of the group.

**Result on 22 December** (the hand log has 5 stops), number of stops found:

| circle | A | B |
|---|---|---|
| 25 m | 0 | 0 |
| 30 m | 9 | 6 |
| 40 m | 7 | 6 |
| **50 m** | 7 | **5, all matching the hand log** |
| 75 m | 6 | 7 |

- **A at 50 m** cut the restaurant in two, and the evening at home in two: the first point of a group is often off to
  one side, so later points look too far away.
- **25 m finds nothing**, because the phone only records after moving 25 m, so no two points are ever that close.
- **75 m** starts to count slow walking as a stop.
- 23 December: 2 stops, home and the same cafe, correct. Brick 1 says 8:20 to 8:35 pm; Jagan's own times were "around
  8:22" and "around 8:30". So the start is good and the end is a few minutes late: points just outside the door still count
  as inside the 50 m circle. The two visits' pins, a day apart, are 9 m from each other.
- **Careful:** 50 m was checked on one day with two places away from home. More days are needed before trusting it.

---

# Brick 2: list the nearby places (built 2026-12-23)

**Its one job:** a stop in, the nearest named places within 100 m out (at most 10), nearest first, all unsure. Home is
recognised on the laptop and never sent.

- Files: `src/names.py`, `tests/test_names.py` (4 tests, no internet).
- It asks Nominatim for 42 kinds of place, one request each, so a new stop takes about a minute. Repeats come from
  the cache in `data/names.json`.
- **Result, 22 December:** 1 place near the restaurant, 6 near the cafe. Going from 8 kinds to 42 added only one place, so
  the map itself is thin here. Typing a name will matter.
