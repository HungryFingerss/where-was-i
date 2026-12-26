-- Keeps every old name. A name I gave can be changed at any time, so nothing is ever really lost: this table remembers what
-- it was before. The database writes it by itself, in the same step as the change, so no code can forget to.
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

create table public.name_changes (
    id           bigint generated always as identity primary key,
    user_id      uuid not null references auth.users (id),
    changed_at   timestamptz not null default now(),
    stop_id      uuid references public.stops (id) on delete cascade,    -- one visit changed. Empty = the place itself
    place_before uuid,
    place_after  uuid,
    name_before  text,                                                   -- empty = it had no name
    name_after   text
);

alter table public.name_changes enable row level security;               -- closed, like the other tables

-- One visit now points to another place.
create function public.remember_stop_change() returns trigger language plpgsql security definer set search_path = '' as $$
begin
    insert into public.name_changes (user_id, stop_id, place_before, place_after, name_before, name_after)
    values (new.user_id, new.id, old.place_id, new.place_id,
            (select name from public.places where id = old.place_id), (select name from public.places where id = new.place_id));
    return null;
end $$;

create trigger remember_stop_change after update of place_id on public.stops for each row
    when (old.place_id is distinct from new.place_id) execute function public.remember_stop_change();

-- A place got another name, so every visit there did too.
create function public.remember_place_change() returns trigger language plpgsql security definer set search_path = '' as $$
begin
    insert into public.name_changes (user_id, place_before, place_after, name_before, name_after)
    values (new.user_id, new.id, new.id, old.name, new.name);
    return null;
end $$;

create trigger remember_place_change after update of name on public.places for each row
    when (old.name is distinct from new.name) execute function public.remember_place_change();

-- Only the triggers may call these two.
revoke execute on function public.remember_stop_change() from public;
revoke execute on function public.remember_place_change() from public;

commit;
