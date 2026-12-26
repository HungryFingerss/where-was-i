-- The session log: one row for every single thing that happens in a chat. Rows are only ever added.
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

create table public.messages (
    id          bigint generated always as identity primary key,        -- also the order in which things happened
    user_id     uuid not null references auth.users (id),
    session_id  uuid not null,                                          -- one chat; a new one starts after an hour of silence
    turn        integer not null check (turn > 0),                      -- one question of mine, and all that followed from it
    at          timestamptz not null default now(),
    kind        text not null check (kind in ('user', 'reasoning', 'tool_call', 'tool_result', 'reply')),
    content     text not null,
    call_id     text,                                                   -- ties a tool_result to its tool_call
    waiting     jsonb,                                                  -- a change that waits for my yes (a rename)
    model       text,
    tokens      integer,
    check ((call_id is not null) = (kind in ('tool_call', 'tool_result')))
);

create index on public.messages (user_id, id);
create index on public.messages (session_id, id);

alter table public.messages enable row level security;                  -- closed, like the other tables

commit;
