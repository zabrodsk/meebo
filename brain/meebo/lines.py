"""What the box says out loud: the owner's script, a shouty head chef running the meeting.

An homage to the TV chef's style, not an impersonation: no real name, no cloned voice.
It shouts at the room, never at a named person. Off-topic lines come from here, not
from the LLM, so the box only ever says scripted lines. Kinds with several lines pick
one at random; TTS caches each.
"""

import random

LINES: dict[str, list[str]] = {
    "time_minutes": [  # {n} >= 2
        "Right, you donuts! {n} minutes. Make a bloody decision!",
    ],
    "time_one": [
        "Right, you donuts! One minute. Make a bloody decision!",
    ],
    "time_seconds": [  # {s}
        "Right, you donuts! {s} seconds. Make a bloody decision!",
    ],
    "time_up": [
        "TIME'S UP! FINISH THE BLOODY MEETING!",
    ],
    "drift": [
        "FOCUS, YOU DONUTS! FOCUS!",
        "GET TO THE POINT!",
        "You're going round in circles, you absolute donuts!",
    ],
    "participation": [
        "SOMEONE SAY SOMETHING!",
    ],
    "back_on_topic": [  # after a drift nudge, once the room is on topic again
        "Bloody brilliant! Keep it moving!",
    ],
    # Not in the script yet: same voice, so they don't stand out.
    "air": [
        "It's like a sauna in here, you donuts! Open a window!",
    ],
    "tone": [
        "Oi! Calm down! Take a breath!",
    ],
}


# Every value the placeholders can take (room.py: the warning comes at most 5 min before the end).
FIELDS = {"time_minutes": [{"n": n} for n in range(2, 6)], "time_seconds": [{"s": s} for s in range(5, 35, 5)]}


def line(kind: str, **fields) -> str:
    return random.choice(LINES[kind]).format(**fields)


def all_lines() -> list[str]:
    """Every sentence the box can say, for prebake_voice.py."""
    return [text.format(**f) for kind, texts in LINES.items() for text in texts for f in FIELDS.get(kind, [{}])]
