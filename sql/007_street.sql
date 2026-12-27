-- The street a stop was near, from the map, like "Mill Road, Green Park". It says where a stop without a name was (D40).
-- Empty (null) = never asked. A stop near home is never sent to the map, so it stays empty. '' = the map knows no street there.
-- Run once, in Supabase: SQL Editor -> paste -> Run.

alter table public.stops add column street text;
