-- The rolling summary: what the agent carries over from earlier chats. It is one more kind of row in the session log, so
-- old summaries stay readable. The newest one counts.
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

alter table public.messages drop constraint messages_kind_check;
alter table public.messages add constraint messages_kind_check
    check (kind in ('user', 'reasoning', 'tool_call', 'tool_result', 'reply', 'summary'));

-- Everything up to this message is in the summary. Later messages are not yet.
alter table public.messages add column covers bigint;
alter table public.messages add constraint messages_covers_check check ((covers is not null) = (kind = 'summary'));

create index on public.messages (user_id, id) where kind = 'summary';

commit;
