-- Where Was I: the four tables. Run once, in Supabase: SQL Editor -> paste -> Run.
-- One transaction: either everything is created, or nothing is.

begin;

-- 1. Raw GPS readings. Never edited.
create table public.points (
    id          uuid primary key,                    -- made where the point is recorded, so a retry can't save it twice
    user_id     uuid not null references auth.users (id),
    time        timestamptz not null,                -- kept in UTC
    lat         double precision not null check (lat between -90 and 90),
    lon         double precision not null check (lon between -180 and 180),
    accuracy_m  real,
    speed       real,                                -- metres per second; empty for network readings
    provider    text,                                -- gps, network or fused
    battery     smallint check (battery between 0 and 100)
);

-- 2. Places I have named. One row per place, however many visits.
create table public.places (
    id           uuid primary key default gen_random_uuid(),
    user_id      uuid not null references auth.users (id),
    name         text not null,
    lat          double precision not null,          -- rough
    lon          double precision not null,
    fingerprint  jsonb                               -- the Wi-Fi seen there; empty until brick 7
);

-- 3. Where I stayed, built from points. Its points are the ones between start_time and end_time.
create table public.stops (
    id           uuid primary key default gen_random_uuid(),
    user_id      uuid not null references auth.users (id),
    start_time   timestamptz not null,
    end_time     timestamptz not null check (end_time >= start_time),
    lat          double precision not null,          -- the middle of its points
    lon          double precision not null,
    point_count  integer not null check (point_count > 0),
    accuracy_m   real,                               -- the average
    status       text not null check (status in ('ongoing', 'closed')),
    place_id     uuid references public.places (id) on delete set null    -- empty until I name it
);

-- 4. What the map says is near a stop. One name in each row, always a guess.
create table public.candidates (
    id          uuid primary key default gen_random_uuid(),
    stop_id     uuid not null references public.stops (id) on delete cascade,
    name        text not null,
    distance_m  real not null check (distance_m >= 0),
    source      text not null,                       -- openstreetmap
    source_id   text not null,
    unique (stop_id, source, source_id)              -- the same place can't be listed twice for one stop
);

-- The lookups we will do all the time.
create index on public.points (user_id, time);
create index on public.stops (user_id, start_time);
create index on public.stops (place_id);

-- Lock the doors. Supabase puts a public API in front of these tables. With row level security on and no rules
-- written, that API can read and write nothing. Only our server gets in.
alter table public.points     enable row level security;
alter table public.places     enable row level security;
alter table public.stops      enable row level security;
alter table public.candidates enable row level security;

commit;
