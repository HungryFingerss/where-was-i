-- The agent asks me first, about a stop without a name (D43, D48).
-- Run once, in Supabase: SQL Editor -> paste -> Run. One transaction: either all of it happens, or nothing.

begin;

-- noticed_at: the stop was ready for a question, but the map hadn't answered yet. asked_at: I was asked. At most once per stop.
alter table public.stops add column noticed_at timestamptz, add column asked_at timestamptz;

-- A question is one more kind of message. The chat shows it as the agent's, and so does the model.
alter table public.messages drop constraint messages_kind_check;
alter table public.messages add constraint messages_kind_check
    check (kind in ('user', 'reasoning', 'tool_call', 'tool_result', 'reply', 'summary', 'question'));

commit;
