"""What the box says out loud: the owner's script, a shouty head chef running the meeting.

An homage to the TV chef's style, not an impersonation: no real name, no cloned voice.
It shouts at the room, never at a named person. Off-topic lines come from here, not
from the LLM, with bounded context variants provided by voice_messages; LIVE is where
the LLM fills a short slot. Kinds with several lines pick one at random; TTS caches each.
"""

import random
import re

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


# Additive variants. Existing entries keep their order for callers and cached clips.
LINES['time_minutes'].extend(['{n} minutes left, kitchen! Pick the decision and plate it up!', 'We have {n} minutes. Less waffle, more decisions!', '{n} minutes on the clock! Bring this bloody thing home!', 'Right, {n} minutes left. What are we actually deciding?', '{n} minutes to go! Save the side dishes for later!'])
LINES['time_one'].extend(['One minute left! Plate the decision, you donuts!', 'Sixty seconds! Land the bloody plane!', 'Last minute, kitchen! Agree the next step!', 'One minute. What is the decision?', 'One minute left! Finish the main course!'])
LINES['time_seconds'].extend(['{s} seconds left! Final decision, please!', '{s} seconds! Wrap it up, kitchen!', 'Only {s} seconds. Get the next step agreed!', '{s} seconds on the clock! Finish the bloody sentence!', '{s} seconds left. Bring it home!'])
LINES['time_up'].extend(['Time is up! Put a lid on it!', 'That is the timer! Wrap up the bloody meeting!', 'Kitchen closed! Finish the decision and move on!', 'Time is up, you donuts! Save the rest for later!', 'The clock has spoken! Finish up!', 'Time is up! Agree the next step and call it!'])
LINES['drift'].extend(['The meeting is wandering off the menu! Focus!', 'Less waffle, kitchen! Back to the point!', 'This tangent is getting overcooked! Back to work!', 'We ordered a decision, not a bloody detour!', 'Back to the subject, you donuts!', 'Keep the side dishes for later! Focus!'])
LINES['back_on_topic'].extend(['There we go! Back on the menu!', 'That is more like it! Keep going!', 'Good! Now cook that idea properly!', 'Lovely! Keep the focus, kitchen!', 'Back on track! Keep it bloody useful!', 'Yes! That is the conversation we came for!'])
LINES['participation'].extend(['A few more voices, kitchen! Who has a thought?', 'Room, give us something to work with!', 'Who has another angle? Speak up, kitchen!', 'Any other thoughts before we plate this up?', 'Come on, room! What are we missing?', 'Let us hear a fresh view, you donuts!'])
LINES['air'].extend(['Room is getting warm! Crack a window if you can!', 'A bit of ventilation, kitchen! Open a window if it is safe!', 'Getting toasty in here! Let some cooler air in!', 'Warm room, hot ideas! Could we open a window?', 'Kitchen, give the room a little air if you can!', 'It is warm in here! A quick ventilation break, perhaps?'])
LINES['tone'].extend(['Easy, kitchen! One voice at a time!', 'Turn the heat down on the conversation!', 'Take a breath, room! Then make the point calmly!', 'Less shouting, more listening, you donuts!', 'Let us lower the volume and hear each other!', 'Cool heads, kitchen! Give the next voice some room!'])


# Rendered live, not baked (room._drift_line): {tangent} is what the room is on about instead,
# {item} the agenda item that's up. The drift LLM only fills these slots, after slot() cleans them.
LIVE: dict[str, list[str]] = {
    "drift_named": [
        "{tangent}? The agenda says {item}, you donuts!",
        "Nobody booked this room for {tangent}! Back to {item}!",
        "Enough about {tangent}! {item}. NOW!",
    ],
    "drift_tangent": [  # no agenda item to send them back to
        "{tangent}?! Really? GET BACK TO WORK, YOU DONUTS!",
        "Nobody booked this room for {tangent}! FOCUS!",
    ],
}

# Every value the placeholders can take (room.py: the warning comes at most 5 min before the end).
FIELDS = {"time_minutes": [{"n": n} for n in range(2, 6)], "time_seconds": [{"s": s} for s in range(5, 35, 5)]}
SLOT_RE = re.compile(r"^\w[\w '’&-]*$")


def line(kind: str, **fields) -> str:
    return random.choice(LINES[kind]).format(**fields)


def slot(text: str, max_words: int, banned: set[str] = frozenset()) -> str:
    """A model-written phrase made safe to say aloud: short, plain words, nobody's name. "" if not."""
    text = " ".join((text or "").strip(" .,!?;:\"'").split())
    if not text or len(text) > 40 or len(text.split()) > max_words or not SLOT_RE.match(text):
        return ""
    if {w.lower() for w in re.findall(r"\w+", text)} & banned:
        return ""
    return text


def named_drift(tangent: str, item: str = "") -> str:
    if item and not item[:2].isupper():  # keep acronyms like "QA plan"
        item = item[0].lower() + item[1:]
    text = random.choice(LIVE["drift_named" if item else "drift_tangent"]).format(tangent=tangent.lower(), item=item)
    return re.sub(r"(^|[.!?] +)(\w)", lambda mt: mt[1] + mt[2].upper(), text)


def all_lines() -> list[str]:
    """Every sentence the box can say, for prebake_voice.py."""
    return [text.format(**f) for kind, texts in LINES.items() for text in texts for f in FIELDS.get(kind, [{}])]
