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
- It asks Nominatim for 42 kinds of place, one request each, so a new spot takes one to three minutes. A later stop
  within 25 m reuses the answer from `data/names.json`, so the place isn't sent again.
- **Result, 22 December:** 1 place near the restaurant, 6 near the cafe. Going from 8 kinds to 42 added only one place, so
  the map itself is thin here. Typing a name will matter.

---

# Brick 3: save it all in Supabase (built 2026-12-24)

**Its one job:** keep points, stops and candidates in the database, and never save anything twice.

| file | job |
|---|---|
| `sql/001_tables.sql` | the four tables, with the doors locked (row level security) |
| `src/db.py` | the only file that talks to the database: Supabase's web API, with the secret key from `.env` |
| `src/load.py` | raw CSV points in |
| `src/save_stops.py` | points in the database → stops |
| `src/save_candidates.py` | finished stops → nearby places. Home is never sent |

- **IDs make retries safe:** a point's ID is made from the reading, a stop's from when it began, a candidate's from its
  stop and its map ID. The same thing always gets the same ID, so running anything again adds nothing.
- **A rebuild never touches a name:** `save_stops.py` doesn't send `place_id`.
- **Result, 22 and 23 December:** 191 points, 6 stops, 14 candidates. Run again: 0 new. With the public key: nothing.
- `places` is empty: naming a stop is still to be built.

## Side experiment: does Google know the places OpenStreetMap misses? (2026-12-24)

Billing for the API couldn't be set up, so the two pins were pasted into Google Maps by hand. Distances are read off the
map's scale, so they are rough.

| | OpenStreetMap | Google Maps |
|---|---|---|
| the restaurant | not on the map | there, about 12 m from the pin, the nearest place |
| the cafe | not on the map | there, about 30 m from the pin, about the 5th nearest labelled place |

- **Google's map is far better here:** 2 of 2 against 0 of 2.
- **But "take the nearest" would still be wrong for the cafe,** so a list to pick from (D19) and the fingerprint (D20) stay.
- Free for one user (35,000 searches a month in India), but its names can't be stored, only its place IDs.
- `src/try_google.py` is ready for when there is a key. It prints and saves nothing.
- Parked: stay on OpenStreetMap for now.

---

# Brick 4: the server (done and online 2026-12-24)

**Its one job:** be the only door between the phone and the database.

| piece | status |
|---|---|
| 1. `/points`: check the token, check the points, save the new ones, reply with the IDs that are safe | online 2026-12-24 |
| 2. Send real points with a real login | done 2026-12-24: 20 points sent, 20 confirmed, nothing saved twice |
| 3. Update the stops after each batch | online 2026-12-24; the silence rule (D24) added 2026-12-25 |
| 4. Put it on Vercel | online 2026-12-24, real login tested |
| 5. The 15-minute job for nearby places | done 2026-12-24 on the laptop: 3 stops near home skipped, 1 answer reused. Seen running by itself online 2026-12-25 |

- `src/auth.py`: a login token in, the user's ID out. `src/server.py`: the address and the checks.
- FastAPI does the web part and check 2. It is the first framework here, and the first packages (`requirements.txt`).
- The reply names every point that is safe, not only the new ones. If a reply gets lost, the phone sends the same points
  again and must still hear "got it".
- **Stops, batch by batch:** a finished stop never changes, so after each batch only the points since the last finished stop
  are read again. Tested against rebuilding everything: the same stops, on made-up days and on the two real ones.
- If updating the stops fails, the phone still hears "got it", because the points are safe. The next batch catches up.
- A point that arrives very late can leave an outdated stop behind. For now the server only reports it.
- **The job** (`src/save_candidates.py`): takes finished stops the map hasn't been asked about, one at a time. Within 50 m of
  home: marked as home. Within 100 m: never sent, so the name has to come from me (D25). Same spot as an earlier stop: the old answer is reused. Otherwise: ask the map. Only then is
  the stop marked as done, so a run that breaks halfway is simply repeated.
- Vercel starts it by calling `/jobs/nearby-places` with a secret (`CRON_SECRET`). A fully private job, with no address, is
  still experimental for Python there (checked 2026-12-24).
- One run on Vercel's free plan may take 300 seconds. If there isn't enough time left for a lookup, the next run does it.
- **For brick 6:** one bad point refuses the whole batch, and the answer says which one. The phone has to set that point
  aside, or it would send the same refused batch forever.

---

# Brick 6: the phone app (in progress)

**Its one job:** record where I am, and get every point safely to the server. Kotlin, in `android/`.

| piece | status |
|---|---|
| 1. A point every 25 m into the phone's own database, screen locked too | done 2026-12-25: a 19-minute walk, points 25 to 30 m apart |
| 2. The heartbeat (D17) | done 2026-12-25: first one after 3 min 1 s. Needs the battery setting "Unrestricted" to be on time |
| 3. Log in, the outbox, "Send now" (a test button; keep or remove it later) | done 2026-12-25: 50 sent, 50 arrived, none twice |
| 4. Sending by itself (D13) | built 2026-12-25, being tested on the phone |
| 5. A full day, some of it offline, loses nothing | done 2026-12-29: airplane mode on a walk, about 35 minutes with one short online moment. 44 points recorded in that time, all arrived, none twice, no hole |
| 6. Recording comes back by itself after Android closed the app (D45, `KeepRecording.kt`, `Trouble.kt`) | 2026-12-29: killed on purpose, it was recording again within 5 seconds. With only the recorder stopped, the 15-minute check brought it back after 11 minutes |

- A point leaves the outbox only when the server has named it as saved. The point itself stays on the phone.
- The app stays logged in until I log out. Only the login service saying "this login has ended" can end it, never an error.
- The app reads three public values from `.env` when it is built. The server's secret key must never be one of them.
- To build: open `android/` in Android Studio. Tests: `gradlew testDebugUnitTest`.

---

# Brick 5: asking (in progress)

**Its one job:** a question in plain words in, an honest answer out.

| piece | status |
|---|---|
| 1. The model client (`src/model.py`) | done 2026-12-25 |
| 2. Tool: find stops (`src/tools.py` checks the arguments, `src/timeline.py` writes the sentences) | built 2026-12-26, tried on the real days |
| 3. Stop numbers (`sql/003_stop_numbers.sql`) | run 2026-12-26: 13 stops, numbered 1 to 13 |
| 4. Tool: name a stop (`src/naming.py`), and the history of old names (`sql/004_name_changes.sql`) | done 2026-12-26 |
| 5. Tool: rename a place (`src/renaming.py`) | done 2026-12-26 |
| 6. The session log (`src/session_log.py`, `sql/005_messages.sql`) | done 2026-12-26 |
| 7. The loop (`src/agent.py`) | built 2026-12-26, tried with the real model and the real days, saving switched off |
| 8. The rolling summary (`src/memory.py`, `sql/006_summaries.sql`) | done 2026-12-26 |
| 9. Asking from the app: `/ask` and `/chat` on the server, the chat screen in `android/`. It sends the waiting points first (D13) | done 2026-12-27: the first real questions, from the phone |
| 10. Streets and more kinds of places, so a stop without a name can still be recognised (D40). `sql/007_street.sql` first | live 2026-12-27: the job filled in the last three older stops by itself, and the first place got its name on 2026-12-28 |
| 11. Searching old chats: words (BM25) and meaning (embeddings) | decide after a few days of real use (D37) |
| 12. Traces, then evals that read them | to do |

- **For the loop:** the model needs a calendar of the last days in its instructions, and one line saying when "last night"
  was and which date its midnight has. Without that line it put "last night around 12" a whole day too early, and nothing
  looked wrong. With it: 8 of 8 questions right.
- The answer always says the date it used, so a wrong guess can be seen.
- When a tool's answer says ASK THE USER, the loop has to stop there and wait for me. The tools already drop an answer to a
  question that was never asked (`asked=False`); the loop has to say whether it was.
- A rename comes back with a change that waits. The loop keeps it, and if my next message is a clear yes (`src/yes.py`) the
  loop itself calls `renaming.apply`. Any other message drops it.
- Say everything in full: the model read "Tall Tree (12 m)" as a tree 12 metres high. Now it says "12 m away".
- The free key allows 8,000 tokens a minute. Six quick questions in a row went over it; the agent then says it is busy.
- Tell it when NOT to use a tool. "I miss the place I grew up in" got "On Saturday the 19th it isn't known where you were".
- The model answered a question twice in one reply, every time. It has to get its own reasoning back together with the
  tool's answer (`src/model.py`).
- A tool's answer without a date made the model invent one. Every answer of ours says its date.

---

# Brick 8: the agent asks first (started 2026-12-28)

**Its one job:** ask me about a stop without a name while I still remember it, with a push notification (D43). Built
together, one piece at a time, before the place tool (D41, D42).

| piece | status |
|---|---|
| 1. A Firebase project, and the app registered in it | done 2026-12-29 |
| 2. The app gets its ID from Google, and shows a test message sent from Firebase's own page | done 2026-12-29: it arrived with the app in the background, and with the app open |
| 3. The app gives that ID to our server, which saves it (`sql/008_phones.sql`, `src/phones.py`, `AddressBook.kt`) | done 2026-12-29: my phone's row arrived by itself. A failed address also held up the points, so each has its own job now (`TellServer.kt`) |
| 4. Our server sends a message through Google (`src/push.py`), and the app shows it only when I'm logged in (D46). `python src/try_push.py` sends one from the laptop | done 2026-12-29: it arrived, sent by our own code. The server itself needs `firebase_key` on Vercel |
| 5. When to ask, and about which stop (`src/asking.py`, its own job every 15 minutes, `sql/009_questions.sql`, D47, D48) | live. 2026-12-30: the server asked by itself, 25 minutes after I left, with the map's guesses |
| 6. Tapping the notification opens the chat with the question in it (D49) | done 2026-12-29 |
| 7. One week of real use, then decide what to change | to do |

- **Nothing was recorded on 29 December from 3:41 to 10:37 in the morning, and the app said nothing about it.** Android's own record:
  at 3:57 it closed the app because the phone was low on memory. The phone had not restarted. In that record the app counted as
  idle, not as recording, so the recorder may have stopped a few minutes earlier for a reason we don't know. The 15-minute job woke the
  app again later, but the recorder stayed off. The app may only use location "while using the app", so it can't start
  recording again from the background.

---

# Version 1 is done (2026-12-30)

Recording, asking, and the agent asking first all run every day. Set aside on purpose: the place tool (D41, D42), a small
"there again?" question near a named place, searching old chats, the Wi-Fi fingerprint, traces and evals.

# Version 2, the safety version: parked (2026-12-30)

The idea: warn a person when an area is unsafe, with the reasons and a trusted source. No reply in 3 to 5 minutes, and the
saved emergency contacts are told.

Parked because the data isn't there. It needs crime records that are official, recent and exact about the place. The official
numbers have all of Bengaluru city as one row. The detailed set stops in March 2024 and its source isn't confirmed.

Comes back when: an official source gives recent records with place, date and time.
