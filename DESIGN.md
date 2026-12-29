# Where Was I: a personal location agent

Ask your phone's location history in plain words: "Where was I at 4 pm last Tuesday?", "Where was that restaurant
last month?" This file is the design discussion and the decision log. Code comes later.

## How we work on this project

- **Jagan has decision control and flow control.** Claude brings the options and the trade-offs; Jagan decides.
- **Every decision is written down here with Jagan's reason**, so the reasons survive, not just the choices.
- **Industry standards in every discussion:** name the standard pattern and what real teams do, not just our
  opinions.
- **Architecture first:** a full day of design before any code.
- **Design for scale, build for one.** For each part, we ask where it would break at 1,000 users and at a million,
  and leave room for that. We don't build that part until it's needed.
- **Frameworks only when a requirement needs them.** We use what the project needs, not what's popular.
- **One brick, one job** (single responsibility). A brick finds stops, or names them, or stores them, never two at once.
- **Jagan and Claude build it together**, in conversation: Claude writes the code and explains it in short pieces, Jagan
  decides.
- A changed decision is **superseded, not deleted**: the old row stays, marked, so the reasoning trail survives.

## Scope of v1

- **In:** recording location, and answering "where was I at <time>?" (that moment, last week, last month).
- **Out:** the safety version, and anything else, until v1 works.

## The architecture so far

```
  PHONE (our small Android app)               CLOUD
  ┌──────────────────────────────┐  HTTPS +   ┌────────────────────────┐        ┌────────────────────────┐
  │ record a point every ~25–30 m│  secret    │ Vercel server: THE HUB │  only  │ Supabase (Postgres)    │
  │ → SQLite (raw points)        │  key       │ - receives batches     │ server │ - raw points           │
  │ → outbox of unsent points    │ ─────────► │ - finds / updates stops│ ─────► │ - stops                │
  │ → push in batches (D13)      │ ◄───────── │ - names stops (OSM)    │ ◄───── │ - place names (guesses)│
  │   "got it" → marked synced   │  confirm   │ - answers questions    │        └────────────────────────┘
  └──────────────────────────────┘            └───────────▲────────────┘
                                                          │
                                  "Where was I last night?" → agent → hub → answer
```

- **Phone collects, hub thinks, database remembers.**
- The phone never talks to the database. Only the server holds the database credentials.
- Raw points are never edited, on the phone or in the cloud. Stops are built from them (like the journal and the
  wiki in traveller-brain).

## Decisions

| # | decision | options considered | chosen | Jagan's reason | date |
|---|---|---|---|---|---|
| D1 | Who is v1 for? | just Jagan / a product for many users | **just Jagan, on his Samsung S24** | start small and real | 2026-12-22 |
| D2 | How does location get off the phone? | Google Maps Timeline export / a ready-made logger app (OwnTracks, GPSLogger) sending to our own server / our own Android app | ~~OwnTracks → a server we run~~ **superseded by D10** | real data within a day; phone → server → database → agent is the same shape a product with many users would have | 2026-12-22 |
| D3 | When does the phone record a point? | OwnTracks defaults (500 m **and** 15 min) / 500 m while moving + a 10 m pin when still / record often, server finds the stops | **wait time 0, distance about 25–30 m; the server finds the stops** (still holds with our own app) | moving can be a rough trail, but a stop needs a precise pin; a 15-minute wait loses whole rides | 2026-12-22 |
| D4 | Import the old Google Timeline history? | import now / import later / never | **import later, after the plan is done** | the past comes free, with Google's own stops and place names: a ready answer key for our stop-finding | 2026-12-22 |
| D5 | Which questions must v1 answer? | the six question types below | **types 1, 2, 4, 5, 6; type 3 parked** | type 3 needs who and how it felt, which GPS can't know | 2026-12-22 |
| D6 | What does an answer look like? | just the answer / answer + evidence + how sure | **answer + evidence (time range, map pin) + how sure** | a confident wrong place is worse than an honest "somewhere on MG Road" | 2026-12-22 |
| D7 | How do stops get a place name? | Google Places API / OpenStreetMap (Nominatim) / Mapbox, HERE, Foursquare / Timeline export names | **OpenStreetMap (Nominatim), a one-week trial** | free and open; if the accuracy isn't good enough after a week, switch | 2026-12-22 |
| D8 | How is the data stored? | flat files / raw + structured files / raw + structured in a database; keep or drop coordinates on the structured side | ~~one SQLite database~~ **superseded by D10/D11**; still holds: **two layers, raw points (never edited) + stops built from them, each stop keeping its centre point** | questions are answered from the structured stops; raw stays untouched, like the journal vs the wiki | 2026-12-22 |
| D9 | How available must it be? | only when the laptop is on / "when I'm home" / any time, from anywhere | **any time, from anywhere** | a question can come at any moment; that rules out the laptop as the server | 2026-12-22 |
| D10 | The overall shape | laptop server / everything on the phone / cloud server / local-first phone + cloud | **local-first: our own small Android app (SQLite + outbox) → Vercel server (the hub) → Supabase. No laptop backup** | nothing is lost offline (the WhatsApp pattern); the server is always on; the managed database is backed up already | 2026-12-22 |
| D11 | Which cloud database? | SQLite on Vercel / Neon (Postgres) / Supabase (Postgres) | **Supabase (Postgres)** | free tier; Postgres, with PostGIS for location queries | 2026-12-22 |
| D12 | Who talks to the database? | the phone writes to Supabase directly / only the server | **only the server.** The phone sends raw points to the server; the server adds the metadata (stops, place, street, area) and writes to Supabase | the phone never holds the database password: a leaked app key reaches the API, not the whole database | 2026-12-22 |
| D13 | When does the phone send points? | on every point / on a timer / on a count / a mix | **whichever comes first: every 15 minutes, or 20 points waiting, or a question is asked (send the queue first), or the connection comes back** | fresh enough for questions about the past, kind to the battery, and "where was I 10 minutes ago" still works | 2026-12-22 |
| D14 | When are stops built? | a timed job (e.g. every 30 minutes) / on each push (event-driven) | **on each push (event-driven)** | the work happens when new data arrives, not on a clock | 2026-12-22 |
| D15 | What comes before building the agent? | design the agent now / build the whole pipeline / a data spike first | **a spike: one day (6–8 hours) of collecting with GPSLogger (25 m, no wait), plus a hand log of places with arrival and leaving times. No app or server yet** | test the riskiest part first, the data; the agent design waits until the data is trusted | 2026-12-22 |
| D16 | What to do about indoor GPS drift? | raise the phone's distance to 40–50 m / keep 25 m and clean up on the server | **keep 25 m; the server treats points that stay within about 50 m as one stop** | collect raw, filter in code: a point thrown away on the phone is gone forever | 2026-12-23 |
| D17 | Should the phone also record while sitting still? | no points when still (the gap says how long) / a heartbeat | **a heartbeat, in our own app: after 3 minutes with no new point, one careful point; then one every 15 minutes; back to the 25 m rule on moving** | the gap alone can't tell "sat still" from "the app was killed", and the cafe stop had no point from inside it | 2026-12-23 |
| D18 | How are points grouped into a stop? | A: measure from the group's first point / B: measure from the middle of the group | **B: the middle of all the points so far** | the first point is often recorded while still walking in, so A cut one visit in two; B settles where the time was actually spent | 2026-12-23 |
| D19 | What does the naming brick return? | the one nearest place / a list of nearby places, never certain | **always a list: the nearest 5–10 places within about 100 m, nearest first, all marked unsure.** Only Jagan's choice makes a name certain | its one job is "you were around here, and these places are nearby"; GPS can't tell next-door shops apart | 2026-12-23 |
| D20 | How does the app know a place on later visits? | ask every time / Google's likely-place feature / UPI payment notifications / a Wi-Fi fingerprint | **a Wi-Fi fingerprint, captured at the visit. A place = Jagan's name + its fingerprint + a rough location** | name it once, no bookkeeping after that; a name tied to GPS alone would mix up two neighbours. UPI: too much work for v1, and reading payments is a red flag for users | 2026-12-23 |
| D21 | What is the server written in? | JavaScript / Python | **Python** | bricks 1 to 3 are Python, so their code is reused | 2026-12-24 |
| D22 | How does the server know it's really my phone? | one shared secret key / a login token | **a login token (JWT): log in once, and every batch carries it.** The server checks the signature and takes the user ID from the token, never from the phone's own words | nobody can send points pretending to be me | 2026-12-24 |
| D23 | When are nearby places looked up? | while the phone waits / in the background | **in the background, every 15 minutes, for finished stops that have no candidates yet.** On each push the server only saves the points, updates the stops and replies | the map takes a minute or more; the phone should never wait for it | 2026-12-24 |
| D24 | What does a long silence mean? | I stayed (GPSLogger's rule) / nobody knows | **no point recorded for more than 45 minutes (three missed heartbeats) ends the stop at its last point, and the time in between is "I don't know".** The gap isn't stored: it is the space between two stops | the server claimed 37 hours at home while nothing was recording; an honest "don't know" beats a confident wrong answer. Price: if the app is killed in a cafe, that visit becomes two stops | 2026-12-25 |
| D25 | What counts as home? | one 100 m circle that is both "private" and "home" / two circles | **two circles: within 50 m of home I was home; within 100 m nothing is sent to the map.** A stop from 50 to 100 m is a real stop, and its name has to come from me | an hour at a place about 70 m away was treated as home. So far, every stop at home was within 28 m of the pin | 2026-12-26 |
| D26 | Framework or not, and which model? | LangGraph / plain tool calling; a local model on the phone / Claude / Groq | **plain tool calling, on the server, with one Groq key** (`src/model.py`; changing company means changing three lines) | one simple loop doesn't need a framework; LangChain and LangGraph get their own small project after v1. The free key allows 100 requests a day | 2026-12-25 |
| D27 | Which tools does v1 have? | the four sketched before / three | **find stops, name a stop, rename a place.** Naming changes one visit; renaming changes the place, so every visit there. No confirm step: a wrong name is easy to change | the needed tools first, more when using it shows a flaw | 2026-12-26 |
| D28 | What does "find stops" take? | a range the model picks / a start and an optional end | **start, and end only for a stretch of time.** One moment stays one moment: the server finds what covers it. A date without a time is the whole day. Indian time; code checks the rest | don't trouble a small model with choices the server can make | 2026-12-26 |
| D29 | What does a tool give back? | JSON / plain sentences | **plain sentences with everything in them:** the place or that it has no name, guesses marked as guesses, moving, "nothing was recorded", how sure, how fresh, and a stop number that never changes | the less the model has to guess, the less it gets wrong | 2026-12-26 |
| D30 | I name a stop with a name I already used, but far away? | link to the old place / make a second one / ask | **ask.** Within 100 m it is the same place. Further away nothing is saved until I answer "same" or "another" | two branches of one restaurant and one wrong stop look the same to code | 2026-12-26 |
| D31 | What happens to an old name? | it is replaced / it is kept | **kept, in a history the database writes itself** (triggers on `stops` and `places`) | naming has no confirm step, so it must be possible to see what was there before | 2026-12-26 |
| D32 | Two places have the name I want to change? | take the one we were talking about / ask | **ask, with the distance from home and the visits of each.** And code makes sure of it: my answer only counts if the tool really asked me | a rename changes every visit there; the model shouldn't guess, or answer for me | 2026-12-26 |
| D33 | Does a rename need a confirm step? | no, like naming / yes, and the model confirms / yes, and code does | **yes, every rename, and code does it.** The tool only checks and says what would change. Our code keeps the change, decides whether my answer is a clear yes, and only then writes. The model has no tool that can write a rename | one wrong rename changes every visit; naming one visit is cheap to fix, so that stays without a confirm step | 2026-12-26 |
| D34 | How much does the agent remember? | the last messages only / every chat sent again / everything saved, a part sent | **everything is saved for good, one row for every single thing (my words, reasoning, tool calls, tool answers, replies). The model gets only the last turns of this session, whole, with what the tools said.** Older chats are found by searching (to build) | like people: we don't repeat everything we ever said, but we can remember it. And the stop number is only in the tool's answer | 2026-12-26 |
| D35 | When does a session end? | a "New chat" button / a quiet time / both | **after 1 hour of silence. No button** | it is one personal agent, so starting a new chat makes no sense | 2026-12-26 |
| D36 | When does the loop give up? | 8 calls, like my harness / 5 / no limit | **5 calls to the model for one message, then an honest "I couldn't work this out"** | a normal question takes 2; the free key allows 100 a day; no guess is better than a guess | 2026-12-26 |
| D37 | A tool to search old chats? | build it now / log first, decide later | **later.** Everything is logged from the first day; decide after a few days of real use | real chats will show what searching has to find | 2026-12-26 |
| D38 | What about the turns that don't fit any more? | they are lost / send everything / a rolling summary | **a rolling summary, across sessions.** The last turns go word for word; whatever drops out, and every finished session, is folded into one short summary that is always the latest. A smaller model writes it, because it has its own allowance | a friend remembers what you told them. One call stays near 3,000 tokens: a question takes two calls, and Groq allows 8,000 tokens a minute | 2026-12-26 |
| D39 | What does the app open on? | the recording screen with a chat button / the chat | **the chat, with a thin line on top that says how the recording is going.** Three lines at the top left open a menu; the recording and login screen is in there | I open the app to ask something, not to look at a point counter | 2026-12-26 |
| D40 | What does the agent say about a stop without a name when the map has no guess? | only the stop number / the street and area | **the street and area, saved for every stop that isn't near home, then the guesses, then the question what it was.** The map is also asked for more kinds (offices, playgrounds, sports grounds, stations...), a few kinds count without a name ("a playground"), and a big park counts if I was inside its outline | a stop number means nothing to me, a street does. The map knows streets almost everywhere, but shops only here and there. Cost: about 90 requests, 1.5 to 2.5 minutes, per new spot | 2026-12-27 |
| D41 | How does the agent answer questions about a place, like "how many times did I go there"? | one tool for a place / one small tool per question / a place name added to find stops | **one new tool for a place.** It gives back everything together: how many visits, the last one, the time spent, the list. Code does the counting. Time questions stay with find stops | all questions about a place belong together | 2026-12-28 |
| D42 | What if no stop has that name yet? | search the map's guesses for the name / ask for one visit I'm sure of | **ask me when I was last there.** That visit gives the spot, and code looks for my other stops at the same spot. They are shown to me as a strong guess, and I confirm before they get the name. The map's guesses are only a hint, for when I can't remember a visit | the map can miss the place, so a count from its guesses can't be honest. The real answer has to come from me | 2026-12-28 |
| D43 | How do places get names, when I forget to name them? | wait until I ask / one round-up in the evening / the agent asks me first, per stop | **the agent asks first, with a push notification, like a friend would.** Two moments: while I'm still there, after two heartbeats (about 18 to 20 minutes), or after I leave a shorter stop. It shows the guesses it has. At most one question per stop, and never for home or a place that already has a name. **A one-week trial**, because it may be about 10 a day; if it's annoying, we change it | I often don't name places, and right after a visit I still know the answer | 2026-12-28 |
| D44 | Where does the server keep the phones it may write to? | one address per user / a phones table | **a phones table, one row per phone:** phone ID (made by our app, stays the same), user ID, Google's ID (can change), active, last seen, inactive since. **Rows are never deleted,** a dead phone gets active = false. The secret for sending is never in a table, only in the server's settings | keep the history, and see when a phone died | 2026-12-29 |
| D45 | What if Android closes the app while it records? | tell me, and I tap / start again by itself | **both. The app remembers whether I want recording on, checks every 15 minutes, after a restart and when I open it, and starts it again. If it can't, it tells me.** This needs location "all the time". Stop still means stop | on 29 December it lost seven hours and said nothing | 2026-12-29 |
| D46 | Who draws a notification? | Google and Android / our app | **our app, always.** The server sends only the information. The app checks that I'm logged in, then shows it | it closes the logout gap, and tapping it can open the right question later | 2026-12-29 |
| D47 | How many questions a day? | every stop without a name / only stops of 5 minutes or more, and 30 minutes between questions | **every stop, for the trial week.** On the real days so far that would have been 1 to 7 a day, five of the seven within one hour. With the two limits: 1 to 3 | try the full version first, and tighten it if it annoys me | 2026-12-29 |
| D48 | When does the question come, and with what? | at once, without guesses / a little later, with the map's guesses | **with the guesses.** The map is asked first, also while I'm still there. If the map hasn't answered after one full run, I'm asked anyway, with only the street. **The stop number is always in it,** so I can name any stop later, even after swiping four notifications away | an easy answer matters more than a fast question | 2026-12-29 |
| D49 | Where does a question live? | only in the notification / in the chat, as something the agent said | **in the chat, as the agent's own message.** The notification only says that it's there, and tapping it opens the chat. An open question keeps the chat open until I answer, however late. No new question while a yes of mine is still open. Google gets only the stop number, the app fetches the words from our own server | the agent has to know what I'm answering | 2026-12-29 |

## Notes behind the decisions

**Input and recording (D2, D3)**
- **Legal:** recording your own location on your own phone is fine. Other people's location is where the law comes
  in (India's DPDP Act, Europe's GDPR): consent, a clear purpose, safe storage, deletion. v1 tracks only Jagan.
  (Not legal advice; a real product would check properly.)
- **Samsung** is known for killing background apps to save battery: the app will need to be whitelisted.
- **How OwnTracks decides** (why D3 exists): two settings, *displacement* (metres) and *interval* (seconds), and both
  must be true before a point is saved. Defaults: 500 m and 900 s (15 min). With interval 0, distance alone decides.
- **Why not Jagan's first idea** (500 m moving, 10 m pin when still): one distance setting can't be both. So the phone
  records often, and the server does **stay-point detection**: many points within about 30 m over several minutes =
  one stop. Sitting still sends nothing, and the gap says how long you stayed (a point at 9:10 pm, the next at
  10:40 pm = 90 minutes there).
- **Limits:** indoors, GPS drifts 20–50 m, so a 10 m pin isn't always possible (averaging helps); 25–30 m keeps
  drift from looking like movement. Check battery use after the first day.

**The heartbeat (D17), an addition to D3**
- **How it works:** a timer in the phone app. Every new point resets it. If 3 minutes pass with no new point, the app
  takes one careful reading (the pin). Then it sets the timer for 15 minutes, and repeats until you move.
- **Example:** sit down in a cafe at 8:00 → a point at 8:03, then 8:18, 8:33... A two-hour stay is about 8 or 9 points.
- **Why 3 minutes:** it's our stop length; much shorter, and a red light would count as a stop. **Why 15:** often
  enough to show the app is alive, rare enough to be light on the battery (to be measured).
- **It must live on the phone:** the server only sees what the phone sends; it can't take a reading. GPSLogger stays
  as it is until our own app replaces it (brick 6).
- **To check when building:** Android may delay timers while the phone is idle (Doze), so 15 minutes may not be exact.

**Storage (D8)**
- **Raw points:** latitude, longitude, timestamp, accuracy, and a unique ID. Saved as they arrive, never edited.
- **Stops:** start time, end time, **centre point**, accuracy, and the place name, **marked as a guess with its
  source** (e.g. "OpenStreetMap, 40 m away"), with the nearest few candidates. Exact fields settled when building.
- **Why keep coordinates on stops:** the name is a guess; switching from OpenStreetMap to Google means re-naming
  stops from their centre points, with no rebuild from raw; and the answer needs a map pin as evidence.
- On the phone, the app writes each point **straight into SQLite**: no raw text file plus a script, which is one
  more step that can break.
- Walked through by Jagan: this can answer all five v1 question types from the stops.

**Naming places (D7, D19, D20)**
- **First test, 2 stops:** OpenStreetMap's nearest place was wrong both times, but both were true neighbours: the pins
  were right. One of the two places isn't on the map at all, so typing a name must always be possible.
- **OpenStreetMap is the map; Nominatim and Overpass are two servers that answer questions about it.** Overpass fits
  better (every kind of place in one question), and Jagan preferred it. Tried on 2026-12-23: the main public server is
  overloaded, and it says it's not meant for automated use. So we're back on Nominatim, which needs a list of
  kinds (restaurant, cafe, gym...). The grown-up answer at scale is our own copy of the map data.
- **The flow:** the visit captures a fingerprint → the brick offers nearby places → Jagan picks one or types the name,
  the first time only → later visits are recognised by the fingerprint.
- **A fingerprint** = the Wi-Fi routers in range: each one's unique address (BSSID) and signal strength. The phone only
  scans; it never connects.
- **Why three parts:** the rough location narrows it to nearby places, the fingerprint picks between neighbours. If
  there is no Wi-Fi (a street stall, a changed router, a skipped scan), the location is all that's left: back to unsure.
- **Matching is "how similar", never exact:** signals wobble. The fingerprint is refreshed a little on each visit.
- A name can always be edited; the old one is kept underneath.
- **Android's limit:** all background apps share one scan per 30 minutes; an app in the foreground gets 4 per 2 minutes.
  One scan per stop is enough. To test on the S24: which limit our app gets with a permanent notification.

**Availability and the shape (D9, D10)**
- **Availability** = can the system answer whenever you ask? Decide how available it must be first, then where it
  runs. A laptop at home is never the industry answer for something that must always be on.
- **Local-first (offline-first), the WhatsApp pattern:** save to the phone first (SQLite) → an outbox of unsent
  items (the single grey tick) → push when there's signal → the server confirms ("got it", two ticks) → mark as
  synced. Every item has an **ID**, so a retry never saves anything twice (**idempotency**).
- **Phones push to servers; servers don't pull from phones.** A phone has no public address and sleeps half the
  time. That's why "database on the phone, work on Vercel, Vercel reads the phone" can't work.
- **Graceful degradation:** when the server can't be reached, the app says so honestly ("can't reach your history
  right now") instead of guessing. An answer is only as fresh as the last sync, so the agent says when that was.
- Tools built for phone-SQLite ↔ Postgres sync exist (PowerSync, ElectricSQL), if we ever need more than our own
  outbox.

**Cloud (D10, D11, D12)**
- **Vercel runs serverless functions:** each request starts a fresh small machine, does its job and disappears.
  Anything saved to its disk is thrown away, so the database can't live there. The industry pattern: serverless
  functions + a **managed database** (someone else runs it, always on, backed up).
- Vercel's free plan: the 100 GB is **bandwidth** (data sent out a month), not storage, and the plan is for
  personal, non-commercial use. Fine for v1.
- **Supabase** gives Postgres, built-in login, ready-made APIs, and **PostGIS**, the Postgres extension for location
  data ("all points within 30 m of this one" becomes one query). Free projects are paused after about a week without
  use; daily syncs should prevent that. Neon is the same database (Postgres) from another company, so switching
  later is easy.
- **The API layer in front of the database** (D12) is the industry standard: the phone never holds the database
  credentials.

**Sending and processing (D13, D14)**
- **Android WorkManager** is the standard tool for "run this when there's a network": it handles retries and the
  battery. Its repeating jobs can't run more often than every 15 minutes (a platform rule), which is why D13 uses 15.
- **Stops are event-driven** (on each push). A stop isn't finished until you leave: while you're still in the cafe,
  the server marks the last stop **"ongoing"** and closes it when the next points show you moved away.
- Only **stops** are named, not every point: a handful of lookups a day.

**The server (D21, D22, D23)**
- **One address for the phone:** `/points`. A batch of points goes in; the IDs that were saved come back, and the phone
  marks those as synced.
- **Three checks:** is the token good? Is each point sensible (a real time, a latitude and longitude in range)? Is it
  new? A known ID is skipped, so a retry never doubles anything.
- The token lasts about an hour, and the phone swaps it for a fresh one, so a stolen one is not useful for long.
- **Answer fast, do slow work later** (D23). The schedule may run twice for one slot, which is harmless: stops that
  already have candidates are skipped.
- To check when building: Vercel's free plan allows a schedule every 15 minutes, and how long one run may take (one new
  spot needs 1 to 3 minutes of map lookups).

**Security standards, part of v1, not extras** (your exact location now leaves the phone)
- HTTPS on every request (Vercel gives it by default).
- A login token on every request (D22), so only your phone can write.
- The database encrypted at rest (managed providers do this), and a login so only you can read.

## The questions v1 answers (D5)

| # | type | example | v1 |
|---|---|---|---|
| 1 | a point in time | "Where was I last night around 12?" | yes |
| 2 | a place, by name | "When was I last at Cafe X?" | yes |
| 3 | a place, by description | "That cozy place I went to with my brother last week?" | **parked** |
| 4 | a count or pattern | "How many times did I go to the gym this month?" | yes |
| 5 | a duration | "How long was I at the office yesterday?" | yes |
| 6 | a gap | "Where was I between 3 and 5 on Saturday?" (honest when data is missing) | yes |

Example answer (D6): "Most likely Cafe X, MG Road, 9:10 to 10:40 pm. GPS was accurate to about 20 metres."

## The process

1. **Record and save (phone):** a point every ~25–30 m into SQLite, with an ID. Raw, never edited.
2. **Send (phone → hub):** batches by the D13 triggers; marked synced only after the server confirms.
3. **Find stops (hub, on each push):** within about 30 m for at least 3 minutes. Each stop has a start, an end and a
   centre point; the latest one stays "ongoing" until you leave.
4. **Name the place (hub):** reverse geocoding for each stop (D7). Store the nearest few candidates with their
   distance, not one name.
5. **Answer (hub):** the model turns the question into tool calls ("stops between these times", "visits to this
   place", "count visits this month"). **Code does the time maths and the counting**; the model reads the question
   and words the answer, with the D6 evidence and the last sync time.

Notes on D7 (place names):
- **The trial test (proposed, Jagan to confirm):** check 10 stops by hand; keep OpenStreetMap if at least 7 have
  the right place name.
- **If a name is wrong or missing:** a possible fallback is letting Jagan name a stop himself once. Not decided.
- The public Nominatim server allows about 1 request a second and needs an app name in each request; at scale you
  run your own copy.
- Small Indian shops and cafes are often missing from OpenStreetMap: that's what the trial checks. Later, compare
  with the Timeline export's names.
- At a million users, lookups cost real money (or a self-hosted server): cache by place, and look up each place once.

## The spike (D15)

- **Collect:** GPSLogger on the S24, 25 m, no wait. Whitelist it from Samsung's battery saving.
- **Hand log (the answer key):** each place visited, with arrival and leaving times, written on the day.
- **Check afterwards:** battery used; gaps in the data; drift indoors; do the stops found by code match the hand log?

**Results (22 and 23 December, 128 + 7 points):**
- **Logging survived the locked phone.** While walking, a point came about every 30 seconds.
- **Two real stops**, both visible in the data: a restaurant (about 5:07 to 5:19 pm) and a small cafe (about 8:09 to
  8:17 pm).
- **Indoor drift is real:** 24 points between 9:30 and 10:40 pm while Jagan sat in his room. The dot wandered up to
  42 m from the first point of the day. That led to D16.
- **Speed can't spot drift:** the median speed was 0.4 m/s sitting still and 0.5 m/s walking, and the drift reached
  2.4 m/s. Accuracy overlaps too. What separates them is **staying in a small circle over time**.
- **Ignore height:** it swung by about 150 m in a building of a few floors.
- **Battery:** about 2% for each 35-minute walk (the whole phone, not just the logger). A full day isn't measured
  cleanly, because the phone was charged in between.
- **The cafe stop has no points inside it:** only the last point before and the first one after, 8 minutes apart. So
  its pin is a guess from the street outside, which matters for naming the place.
- **Silence is ambiguous.** On the 22nd there is nothing from 2:00 to 4:56 pm. Sitting still and "the app was
  killed" look exactly the same. D3 assumed a gap means "stayed here"; the data can't prove it.
- **Limits:** one real day and two stops. The place names came from memory the next day, and the times were read
  from the GPS file, so the hand log doesn't check the times independently.

- Agent design so far (not decided, paused until after the spike): the model reads the question; **code** turns
  "last night around 12" into exact timestamps in IST; four narrow tools (stops between two times, with gaps / find
  a place by name / visits to a place / time spent at a place), each returning evidence and the last sync time.

## Parked
- Question type 3 (a place by description): needs notes from Jagan or place details.
- **What is the purpose of the app?** To discuss after the output and the process.
- The safety version.
- **Routes, after v1:** "Which street did I take to get there?" The raw points already hold it, so nothing extra needs
  saving now.

## The place tool, still open (nothing is built yet)
- How close is "the same spot"? About 50 m was suggested, because the dot drifts up to 42 m indoors. A shop next door can
  get in, so I confirm the list.
- Today naming changes one visit only (D27). Naming several visits after one yes would be new.

## The agent asks first, still open
- Built together, step by step: Jagan wants to understand every part of push notifications.
- The phone sends in batches, so a question can come up to about 15 minutes late.
- Which name counts as "already named" when a new stop is close to a named place? Same question as "the same spot" above.

## Open questions (next, in order)

1. ~~Input~~ (D2, D3, D4). ~~Storage~~ (D8). ~~Where the server lives~~ (D9–D14). ~~Output~~ (D5, D6).
2. **Asking:** how a question becomes a time range and a lookup; which tools the agent gets; which model.
3. **The phone app:** how small can it be? (language, background location on Android, WorkManager)
4. **Scale:** where each part breaks at 1,000 and at a million users, and what changes then.
5. Confirm the D7 trial test (7 of 10).
6. ~~A heartbeat?~~ (D17).

## Side note: what the frameworks are (asked on 2026-12-22)

Each one is a pre-built version of a piece already built by hand in earlier projects:

| framework | what it is | built by hand already |
|---|---|---|
| LangChain | a box of parts: model clients, prompt templates, tool calling, retrievers | `llm.py`, `tools.py`, RAG search |
| LangGraph | an agent as a graph of steps, with state passed between them | traveller-brain ingest (read → find → propose → check → apply), and the ask loop |
| LlamaIndex | RAG: loading, chunking, indexing, retrieving documents | the RAG project |
| CrewAI | several agents with roles working together | (not yet) |
| Claude Agent SDK / OpenAI Agents SDK | the agent loop itself | the harness with the 8-step cap |
