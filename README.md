# Where Was I

An Android app that records where I go, and an agent I can ask about it. "Where was I last night around 12?"

It started with a restaurant my brother took me to. I remember neither its name nor where it was.

**Status (28 December 2026).** The first version has been running on my own phone since 25 December. It has one user, me.

## How it works

1. **The phone records.** It saves a point about every 25 metres in its own database first, so no internet is needed. When there is internet, it sends the points by itself.
2. **The server finds the stops.** Staying within 50 metres for at least 3 minutes is a stop. A background job then asks OpenStreetMap for the street and the places nearby.
3. **The database remembers.** Points, stops, guesses, the names I give and our chats are kept in Supabase.
4. **The agent answers.** The model picks a tool. The code does the looking up, the times and the distances. Then the model says it in plain words.

When a place has no name yet, it tells me the street, shows the map's guesses as guesses and asks me what it was. I name it once and it is saved for that visit.

## The parts

| part | its one job |
|---|---|
| `android/` | the phone app, in Kotlin. It records, sends and has the chat |
| `src/server.py` | the only door to the database. It checks the login, takes in points and answers questions |
| `src/stops.py` | raw points in, stops out |
| `src/names.py`, `src/save_candidates.py` | the street and the nearby places from OpenStreetMap, never claiming to be sure |
| `src/agent.py` | the loop. A message in, an answer out, at most 5 calls to the model |
| `src/tools.py` | the three tools the model may use. Find stops, name a stop, rename a place |
| `src/session_log.py`, `src/memory.py` | every message and tool call is logged, and older chats become a short summary |
| `sql/` | the tables |

The agent uses plain tool calling with no framework. The model is `openai/gpt-oss-120b` on Groq.

The first four tables are drawn here. Open [the drawing](docs/tables.excalidraw) at excalidraw.com to edit it.

![The first four tables. Points, stops, candidates and places](docs/tables.png)

## What real days taught me

- Sitting still doesn't look still. Indoors the dot wandered up to 42 metres while I sat in my room.
- The map often doesn't know the place I went to, only its neighbours. So the name has to come from me.
- The model once told me there was no record of my evening. It had never looked. Now its instructions say to look first.
- It gave the same answer twice in one message until it got its own reasoning back together with the tool's result.
- A rename changes every visit to a place, so it needs a clear yes from me. Code reads that yes, not the model.

## What it can't do yet

- Search or count by place, like "How many times did I go there this month?" That is next.
- Recognise a place by itself on the second visit. The plan is a Wi-Fi fingerprint.
- Prove that a day with long offline stretches loses nothing. That test is still to be done.

## Privacy

- My recordings and keys aren't in this repo. The tests use made-up points.
- The model never gets coordinates. It does get times, street names, place names and rough distances.
- To find nearby places, the middle of a stop is sent to OpenStreetMap's Nominatim server. Stops within 100 metres of home are never sent, and until a home is saved, nothing is sent at all.
- The phone never talks to the database. It only talks to the server, with a login.

## Run it

You need Python 3.10 or newer. The tests need no internet and no keys.

```
pip install -r requirements-dev.txt
python -m unittest discover tests
```

For the real thing you need a Supabase project, a Groq key and a Vercel project.

1. Run the files in `sql/` in Supabase, in order. Add yourself as a user, and save your home in `places` with `private` set to true.
2. Put `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `groq_key` and `my_user_id` in a `.env` file. On Vercel, add `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `groq_key` and a `CRON_SECRET` for the background job.
3. Start the server on your laptop, or deploy it to Vercel.
4. Add `SERVER_URL` to `.env`, open `android/` in Android Studio and run it on your phone.

```
python -m uvicorn server:app --app-dir src
```

## More

- [DESIGN.md](DESIGN.md) has every decision, the options and why.
- [PLAN.md](PLAN.md) has the bricks and what is done.

Designed and built together with Claude. It brings the options and writes the code. I make the calls.
