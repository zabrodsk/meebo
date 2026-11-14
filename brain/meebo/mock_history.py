"""Six months of believable team meetings for the manager tab (MEEBO_MOCK_HISTORY=1).

Built in memory at startup and never saved: each meeting runs through Meeting.score(),
Meeting.speaker_stats() and Room._summary() like a real one, so the scores, ratings and reasons
are the product's own. The last two weeks are written by hand; before them, recurring series
whose quality follows their organizer, so the insights have a story to find:
Petr and Jakub run the worst meetings, and Ondra sits in most of them."""

import functools
import random
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .meeting import Meeting
from .stt import Segment

PRAGUE = ZoneInfo("Europe/Prague")  # the VM runs in UTC; the team doesn't

# name -> how they tend to behave in a meeting: (on-topic level, emotion mix)
PEOPLE = {
    "Klára": (.86, ["positive", "calm", "calm", "neutral"]),
    "Martin": (.82, ["calm", "neutral", "tense", "excited"]),
    "Eva": (.96, ["calm", "neutral", "positive"]),
    "Jakub": (.48, ["laughing", "excited", "neutral", "bored"]),
    "Petr": (.78, ["tense", "frustrated", "neutral", "calm"]),
    "Lucie": (.88, ["neutral", "calm", "positive"]),
    "Ondra": (.7, ["bored", "neutral", "calm", "sarcastic"]),
    "Hanka": (.84, ["calm", "positive", "neutral"]),
    "Tomáš": (.9, ["calm", "neutral", "positive", "excited"]),
}

# (title, organizer, planned min, actual min, working days ago, hour, {name: talk share}, knob ratings, should've been an email, summary)
RECENT = [
    ("Sprint planning", "Martin", 45, 52, 10, 10, {"Martin": .38, "Klára": .24, "Eva": .14, "Jakub": .12, "Lucie": .12}, [4, 3, 4, 4], False,
     "Committed to 34 points for sprint 21: the onboarding rewrite, SSO for enterprise accounts and two billing bugs. Analytics export slips to the next sprint."),
    ("Weekly product sync", "Klára", 30, 28, 9, 14, {"Klára": .34, "Martin": .22, "Eva": .2, "Jakub": .24}, [4, 4, 5, 3], False,
     "Reviewed the activation funnel: the new checklist lifted day-one activation from 31% to 38%. Agreed to roll it out to all workspaces on Thursday."),
    ("Q1 budget review", "Petr", 60, 74, 8, 9, {"Petr": .52, "Klára": .2, "Ondra": .18, "Lucie": .1}, [2, 3, 2, 3], False,
     "Hardware budget approved at €48k for the pilot. Cloud spend capped at €6k a month, with a review in February. The meeting ran 14 minutes over, mostly re-arguing the cloud cap."),
    ("Customer escalation: Rohlik", "Lucie", 30, 22, 7, 16, {"Lucie": .36, "Martin": .3, "Klára": .22, "Jakub": .12}, [5, 4, 5, 4], False,
     "Root cause was the webhook retry limit. Martin ships the fix today and Lucie calls their ops lead by 17:00 with a timeline and a credit."),
    ("Design review: onboarding", "Eva", 45, 41, 6, 11, {"Eva": .41, "Klára": .27, "Tomáš": .17, "Jakub": .15}, [5, 5, 4, 4], False,
     "Approved the three-step onboarding with the workspace template picker. Empty states get one more pass before Friday's handoff."),
    ("Marketing launch plan", "Jakub", 30, 47, 6, 15, {"Jakub": .49, "Ondra": .21, "Eva": .15, "Lucie": .15}, [2, 2, 3, 2], True,
     "The launch date stays 2 December. Most of the time went on conference stories and a booth idea that isn't in the budget; channel owners were left for email."),
    ("Weekly product sync", "Klára", 30, 31, 5, 14, {"Klára": .31, "Martin": .25, "Eva": .19, "Jakub": .25}, [4, 4, 4, 3], False,
     "Checklist rollout is live for every workspace. Churn interviews point at missing Slack alerts, which moves up to next sprint's top item."),
    ("Hiring loop debrief", "Martin", 30, 26, 4, 13, {"Martin": .33, "Klára": .28, "Lucie": .21, "Hanka": .18}, [4, 5, 4, 4], False,
     "Offer to the senior backend candidate at the top of the band. The design candidate gets a second portfolio round with Eva."),
    ("Pricing workshop", "Petr", 60, 63, 3, 10, {"Petr": .37, "Klára": .26, "Jakub": .22, "Ondra": .15}, [3, 4, 3, 3], False,
     "Moving to per-room pricing at €29 a month with an annual discount. Petr models the margin impact; Jakub tests the price with five accounts."),
    ("Status update", "Petr", 30, 38, 2, 9, {"Petr": .4, "Jakub": .25, "Ondra": .15, "Hanka": .2}, [2, 3, 2, 2], True,
     "Everyone read out progress that was already on the board. No decisions were needed and nothing was blocked."),
    ("Release go/no-go", "Martin", 30, 18, 1, 16, {"Martin": .35, "Lucie": .25, "Klára": .25, "Tomáš": .15}, [5, 5, 4, 5], False,
     "Go for 3.4 tonight. The two open bugs are cosmetic and ship as a patch on Monday. Lucie owns the status page."),
]

# How well each organizer runs a meeting, 0-1.
ORGANIZER = {"Klára": .88, "Eva": .86, "Lucie": .84, "Martin": .78, "Tomáš": .8, "Hanka": .68, "Jakub": .42, "Petr": .38}

# Recurring series before the last two weeks: (title, organizer, attendees, planned min, weekdays, hour, every n weeks)
SERIES = [
    ("Daily stand-up", "Martin", ["Eva", "Tomáš", "Lucie"], 15, (0, 1, 2, 3, 4), 9, 1),
    ("Weekly status update", "Petr", ["Ondra", "Jakub", "Hanka", "Martin"], 60, (0,), 10, 1),
    ("Budget check-in", "Petr", ["Ondra", "Lucie", "Klára"], 45, (3,), 14, 1),
    ("Sales pipeline review", "Jakub", ["Ondra", "Hanka", "Petr"], 45, (1,), 11, 1),
    ("Partnership brainstorm", "Jakub", ["Ondra", "Tomáš", "Eva"], 60, (4,), 13, 2),
    ("Weekly product sync", "Klára", ["Martin", "Eva", "Jakub", "Lucie"], 30, (1,), 14, 1),
    ("Sprint planning", "Martin", ["Eva", "Klára", "Tomáš", "Lucie"], 45, (0,), 13, 2),
    ("Design critique", "Eva", ["Klára", "Tomáš", "Hanka"], 45, (2,), 11, 1),
    ("Customer success review", "Lucie", ["Hanka", "Jakub", "Klára"], 30, (3,), 10, 1),
    ("All-hands prep", "Hanka", ["Petr", "Ondra", "Klára"], 30, (4,), 10, 2),
    ("Tech debt triage", "Tomáš", ["Martin", "Eva", "Ondra"], 30, (2,), 15, 2),
]

# What goes wrong in a bad series, so the overview has a different fix to suggest for each.
FLAW = {"Weekly status update": "over", "Budget check-in": "tone", "Sales pipeline review": "balance",
        "Partnership brainstorm": "drift", "All-hands prep": "room"}

GOOD = [
    "Decided {a} and {b}. Everyone left with an owner and a date; finished early.",
    "Agreed on {a}. {b} moves to next week with a clear owner.",
    "Unblocked {a}. Short and to the point; {b} confirmed for Friday.",
]
BAD = [
    "Went round {a} without a decision. {b} came up again and was left open; the meeting ran over.",
    "Status read-out on {a} that could have been a message. Two people did most of the talking, {b} was never reached.",
    "Long detour away from the agenda; {a} was postponed and {b} needs another meeting.",
]
TOPICS = ["the Q1 roadmap", "the pricing page", "SSO for enterprise", "the Rohlik renewal", "hiring for the backend role",
          "the onboarding funnel", "cloud costs", "the conference booth", "the churn interviews", "the billing bugs",
          "the release checklist", "the partner API", "the mobile app", "support response times"]


def _day(days: int) -> datetime:
    """Midnight in Prague, so many working days ago."""
    day = datetime.now(PRAGUE).replace(hour=0, minute=0, second=0, microsecond=0)
    while days:
        day -= timedelta(days=1)
        days -= day.weekday() < 5
    return day


def _meeting(rng: random.Random, title: str, organizer: str, planned: float, actual: float, start: float,
             shares: dict[str, float], q: float, ratings: list[int], email: bool, summary: str, flaw: str = "") -> Meeting:
    """One finished meeting. q (0-1) is how well it went: drift, tension and a stuffy room all follow it."""
    m = Meeting(title=title, minutes=planned, invitees=list(shares), source="calendar", people=len(shares), organizer=organizer)
    m.id = datetime.fromtimestamp(start, PRAGUE).strftime("%Y%m%d-%H%M%S-mock")
    m.started_at, m.ended_at = start, start + actual * 60
    talk_total = actual * 60 * .8  # people talk about 80% of a meeting
    drag = .55 + .5 * q - (.25 if flaw == "drift" else 0)  # a bad meeting drifts for everyone
    t, focus_s = start, 0.0
    for i, (name, share) in enumerate(shares.items()):
        spk = f"speaker_{i}"
        m.speaker_names[spk] = name
        level, moods = PEOPLE[name]
        lines = max(2, round(share * 20))
        for j in range(lines):
            secs = talk_total * share / lines
            p = max(.02, min(.99, rng.gauss(level * drag, .12)))
            emotion = moods[(j + i) % len(moods)]
            if rng.random() < (1 - q) * .45 + (.35 if flaw == "tone" else 0):
                emotion = rng.choice(["tense", "frustrated", "bored", "sarcastic"])
            focus_s += p * secs
            t += 5
            m.segments.append(Segment(t=t, text="…", talk={spk: secs}, runs=[(spk, " ".join(["word"] * round(secs * 2.6)))],
                                      emotion=emotion, intensity=round(rng.uniform(.2, .7), 2), on_topic=p))
    m.focus_s, m.focus_span_s = focus_s, talk_total
    tension = sum(.6 if s.emotion in ("tense", "frustrated", "sarcastic") else .1 for s in m.segments) / len(m.segments)
    m.moods = [{"t0": start, "t1": m.ended_at, "overall": "tense" if tension > .3 else "calm", "tension": round(tension, 2),
                "aggression": False, "shouting": False, "summary": ""}]
    m.env = [{"temp_c": round(22 + (1 - q) * 5 + (4 if flaw == "room" else 0) + rng.gauss(0, .6), 1), "rh": round(45 + rng.gauss(0, 8))}]
    m.ratings = ratings
    m.wrap = {"summary": summary, "should_have_been_email": email, "tone": "tense" if tension > .3 else "focused"}
    return m


def _recent(rng: random.Random) -> list[Meeting]:
    out = []
    for title, organizer, planned, actual, days, hour, shares, ratings, email, summary in RECENT:
        start = _day(days).replace(hour=hour, minute=rng.choice([0, 0, 5, 30])).timestamp()
        q = sum(ratings) / len(ratings) / 5 - (.15 if email else 0)
        out.append(_meeting(rng, title, organizer, planned, actual, start, shares, q, ratings, email, summary))
    return out


def _series(rng: random.Random, first: int = 1, last: int = 130) -> list[Meeting]:
    """Working days first..last ago, every series on its weekdays (RECENT adds the last two weeks' highlights)."""
    out = []
    for days in range(last, first - 1, -1):
        day = _day(days)
        week = day.isocalendar().week
        for title, organizer, attendees, planned, weekdays, hour, every in SERIES:
            if day.weekday() not in weekdays or week % every or rng.random() < .08:  # the odd one is cancelled
                continue
            # The team gets better over the quarter as people see their scores; Petr slips.
            ramp = max(0.0, min(1.0, (days - 10) / 50))
            learning = -.08 * (1 - ramp) if organizer == "Petr" else .3 * ramp
            q = max(.05, min(.98, rng.gauss(ORGANIZER[organizer] - learning, .1)))
            room = [a for a in attendees if rng.random() > .15]  # someone is always out
            names = [organizer, *room]
            # A weak organizer holds the floor; the rest share what is left, some barely speaking.
            flaw = FLAW.get(title, "")
            lead = .2 + (1 - q) * .4 + (.25 if flaw == "balance" else 0)
            rest = [rng.uniform(.3, 1) ** (1 + (1 - q) * 2) for _ in room]
            shares = {organizer: lead, **{a: (1 - lead) * w / sum(rest) for a, w in zip(room, rest)}} if room else {organizer: 1.0}
            actual = max(5, round(planned * (.85 + max(0, .75 - q) * (2.2 if flaw == "over" else .6) + rng.gauss(0, .06))))
            email = q < .5 and rng.random() < .6
            a, b = rng.sample(TOPICS, 2)
            summary = re.sub(r"(^|\. )([a-z])", lambda x: x[1] + x[2].upper(), rng.choice(GOOD if q >= .6 else BAD).format(a=a, b=b))
            ratings = [max(1, min(5, round(1 + 4 * q + rng.gauss(0, .5)))) for _ in names[:4]]
            start = day.replace(hour=hour, minute=rng.choice([0, 0, 0, 30])).timestamp()
            out.append(_meeting(rng, title, organizer, planned, actual, start, shares, q, ratings, email, summary, flaw))
    return out


def history() -> list[dict]:
    """The mock meetings as Room.history entries, oldest first. Built once per process."""
    return list(_history())


@functools.cache
def _history() -> tuple[dict, ...]:
    from .room import Room

    rng = random.Random(2026)
    meetings = _series(rng) + _recent(rng)
    return tuple(Room._summary(m.archive()) for m in sorted(meetings, key=lambda m: m.started_at))
