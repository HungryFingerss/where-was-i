-- The server's address book: which phones may get a notification, and where Google delivers it (D44).
-- One row per phone. A row is never deleted: a phone that is gone gets active = false, and the time that happened.
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

create table public.phones (
    id              uuid primary key,                                   -- made by our app, once per installation. It stays the same
    user_id         uuid not null references auth.users (id),           -- who is logged in on it
    google_id       text not null,                                      -- Google's address for the app on this phone. It can change
    active          boolean not null default true,                      -- false: logged out, or Google says the app is gone
    last_seen       timestamptz not null default now(),                 -- when the phone last told us its address
    inactive_since  timestamptz,
    check (active = (inactive_since is null))
);

-- One address belongs to one living phone, so no question can arrive twice. Dead rows don't count.
create unique index on public.phones (google_id) where active;
create index on public.phones (user_id) where active;

alter table public.phones enable row level security;                   -- closed, like the other tables

commit;
