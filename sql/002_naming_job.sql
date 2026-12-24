-- What the 15-minute job needs. Run once, in Supabase: SQL Editor -> paste -> Run. It only adds columns.

begin;

-- When the map was asked about this stop. Empty = not yet. Without it, a stop with nothing nearby is asked about forever.
alter table public.stops add column looked_up_at timestamptz;

-- Where each candidate is, so a later stop at the same spot can reuse the answer without asking the map again.
alter table public.candidates add column lat double precision;
alter table public.candidates add column lon double precision;

-- Never send stops near this place to the map. For home, and any other place I want kept private.
alter table public.places add column private boolean not null default false;

create index on public.stops (start_time) where looked_up_at is null;

commit;
