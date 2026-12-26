-- A short number for each stop (1, 2, 3...), so I and the agent can say "stop 14". It never changes and is never reused.
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

alter table public.stops add column number integer;

-- The stops I already have, oldest first.
update public.stops set number = counted.number
from (select id, row_number() over (partition by user_id order by start_time, id) as number from public.stops) as counted
where stops.id = counted.id;

-- A new stop gets the next number. Counting by hand, not with a sequence: the server saves an ongoing stop again after
-- every batch, and a sequence would use up a number each time.
create function public.number_new_stop() returns trigger language plpgsql set search_path = '' as $$
begin
    if new.number is null then
        perform pg_advisory_xact_lock(hashtext(new.user_id::text));      -- two batches at once must not pick the same one
        select coalesce(max(number), 0) + 1 into new.number from public.stops where user_id = new.user_id;
    end if;
    return new;
end $$;

create trigger number_new_stop before insert on public.stops for each row execute function public.number_new_stop();

alter table public.stops alter column number set not null;
alter table public.stops add constraint stops_one_number_each unique (user_id, number);

commit;
