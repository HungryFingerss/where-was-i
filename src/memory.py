import json

import model
import session_log

# Its one job: decide what the model gets to see of the past. That is (1) the last turns of this session, word for word,
# and (2) a short summary of everything before them. When turns drop out of the window, they are folded into the summary,
# so what is left out is always in there, and it is always the latest one (D38). The log itself keeps everything.

WINDOW = 6000                                    # letters of recent turns, about 1,500 tokens. With 1,250 for the
                                                 # instructions and up to 375 of summary, one call stays near 3,000. A
                                                 # question takes two, and 8,000 a minute is the limit
KEEP = 3000                                      # when it is full, fold down to this. Folding a few turns at once means
                                                 # one extra call now and then, not one for every message
ONE_FOLD = 12000                                 # the most to fold at once. What is left waits for the next message
LONGEST = 1500                                   # letters in a summary

HOW = """You keep the memory of a personal assistant. You get the memory so far and the newest part of a conversation. Write \
the memory again, with the new part worked in, in at most 150 words of plain sentences.

Keep what a friend would remember: what the user told about themselves, the people in their life, how they felt, what they \
like, their plans, why a place matters to them, and anything they still wanted to do. Give the date where it matters.
Leave out greetings. Leave out when they were where, and anything the assistant looked up, couldn't find or didn't know: \
that is stored somewhere else.
Never add anything that wasn't said. If the new part disagrees with the old, the new part is right. If nothing in it is worth \
keeping, write the old memory again as it is. Write only the memory. If there is none, write: nothing yet."""


def recall(user_id, session):
    # Returns (the summary so far or "", what happened after it in this session, turns that should be folded in now).
    old = session_log.last_summary(user_id)
    rows = session_log.read_after(user_id, old["covers"] if old else 0)
    leaving = leave(rows, session)
    gone = {row["id"] for row in leaving}
    return old["content"] if old else "", [row for row in rows if row["session_id"] == session and row["id"] not in gone], leaving


def leave(rows, session):
    # All turns of earlier sessions, and the oldest of this one if it got too long. Never the last turn: it may hold a
    # question I still have to answer.
    turns = {}
    for row in rows:
        turns.setdefault((row["session_id"], row["turn"]), []).append(row)
    leaving = [turn for (where, _), turn in turns.items() if where != session]
    here = [turn for (where, _), turn in turns.items() if where == session]
    if sum(map(size, here)) > WINDOW:
        while len(here) > 1 and sum(map(size, here)) > KEEP:
            leaving.append(here.pop(0))

    letters, some = 0, []
    for turn in leaving:
        letters += size(turn)
        if some and letters > ONE_FOLD:
            break
        some += turn
    return some


def size(turn):
    return len(json.dumps(session_log.as_talk(turn), ensure_ascii=False))


def fold(user_id, session, turn, summary, leaving):
    # Works the leaving turns into the summary, and returns the new one. If that fails, the old one still counts, and since
    # nothing is marked as covered, the same turns are tried again at the next message.
    try:
        reply = model.ask([{"role": "system", "content": HOW}, {"role": "user", "content":
                          f"The memory so far:\n{summary or 'nothing yet'}\n\nThe newest part:\n{as_text(leaving)}"}],
                          which=model.SMALL)
    except model.ModelError as error:
        print(f"no new summary: {error}")
        return summary
    new = shorten(reply.text.strip())
    if not new:
        return summary
    session_log.save(user_id, session, turn, "summary", new, covers=leaving[-1]["id"], model=model.SMALL, tokens=reply.tokens)
    return new


def as_text(rows):
    lines, day = [], None
    for row in rows:
        if row["at"][:10] != day:
            day = row["at"][:10]
            lines.append(f"[{day}]")
        if row["kind"] in ("user", "reply", "question"):
            lines.append(f"{'User' if row['kind'] == 'user' else 'Assistant'}: {row['content'][:2000]}")
        elif row["kind"] == "tool_result":
            lines.append(f"(the assistant looked something up: {row['content'][:200]})")
    return "\n".join(lines)


def shorten(text):
    if len(text) <= LONGEST:
        return text
    cut = text[:LONGEST]
    return cut[:cut.rfind(".") + 1] or cut
