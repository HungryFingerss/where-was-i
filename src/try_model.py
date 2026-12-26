import sys
import time

import model

# Does the key work, and does a tool call come back in the right shape? A made-up tool, and nothing personal is sent.
#   python src/try_model.py

WEATHER = {"type": "function", "function": {
    "name": "get_weather", "description": "The weather in a city on one day.",
    "parameters": {"type": "object", "required": ["city", "day"], "properties": {
        "city": {"type": "string"}, "day": {"type": "string", "enum": ["today", "tomorrow"]}}}}}


def show(title, messages, tools=None):
    started = time.monotonic()
    reply = model.ask(messages, tools)
    print(f"\n{title}  ({time.monotonic() - started:.1f} s, {reply.tokens} tokens)")
    print("  text: ", reply.text or "(none)")
    print("  calls:", [(call.name, call.arguments) for call in reply.calls])
    return reply


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    show("1. a plain question", [{"role": "user", "content": "In one short sentence: what is a heartbeat in software?"}])

    talk = [{"role": "user", "content": "Do I need an umbrella in Paris tomorrow?"}]
    first = show("2. a question it needs a tool for", talk, [WEATHER])

    talk += [first.message] + [{"role": "tool", "tool_call_id": call.id, "content": '{"rain": true, "chance": 0.9}'}
                               for call in first.calls]
    show("3. the same question, after our code gave it the tool's result", talk, [WEATHER])

    last = show("4. a question it doesn't need the tool for", [{"role": "user", "content": "What is 2 + 2?"}], [WEATHER])
    print("\nallowance:", last.limits)


if __name__ == "__main__":
    main()
