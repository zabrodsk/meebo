"""What Meebo knows about one meeting, and the numbers it derives from that."""

import re
import time
import uuid
from dataclasses import dataclass, field

from .config import settings
from .stt import Segment
from .speaker_names import introduction

AGENDA_LINE = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s*(.+?)(?:,\s*(\d+)\s*min\w*)?\s*$", re.I)  # "2. Demo plan, 10 min"

# Gemini's per-line emotion as a 0-1 tone value for the speaker report; "" (live lines) is no evidence.
EMOTION_TONE = {
    "positive": 1.0, "laughing": 1.0, "excited": 1.0, "calm": 0.85, "neutral": 0.8,
    "bored": 0.5, "sad": 0.5, "tense": 0.4, "frustrated": 0.35, "sarcastic": 0.35,
    "angry": 0.0, "aggressive": 0.0, "shouting": 0.0,
}
HOSTILE = {"angry", "aggressive", "shouting"}
WARM = {"positive", "laughing", "excited"}
STRAINED = {"tense", "frustrated", "sarcastic"}

# The meeting score, 0-100 (see score()). Weights add up to 100; a part without data is left out.
SCORE_PARTS = {"on_topic": 40, "balance": 20, "tone": 15, "on_time": 15, "room": 10}
SCORE_PRIOR = 0.85  # every part starts here and real readings take over as the planned time passes
SCORE_LIFT = 0.85  # raw ** lift: a little generous in the middle, 0 and 100 stay put


@dataclass
class Meeting:
    title: str
    agenda: str = ""
    minutes: float = 30
    invitees: list[str] = field(default_factory=list)
    source: str = "manual"  # manual | setup | calendar | adhoc
    organizer: str = ""  # from the invite: the meeting's score is theirs
    people: int = 0  # headcount entered on the box (setup, or the knob while paused); 0 = unknown
    id: str = field(default_factory=lambda: time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4])
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None

    segments: list[Segment] = field(default_factory=list)
    speaker_alias: dict[str, str] = field(default_factory=dict)  # Scribe's speakers_merged
    speaker_names: dict[str, str] = field(default_factory=dict)  # speaker_0 -> "Dušan" after enrolment
    introduced_names: dict[str, str] = field(default_factory=dict)
    context_names: dict[str, str] = field(default_factory=dict)
    drift: list[dict] = field(default_factory=list)  # the on-topic timeline: a point per status change, or every 10 s
    focus: float | None = None  # the live on-topic score, 0-1, smoothed (Room._topic_check)
    focus_s: float = 0.0  # focus integrated over time, for the meeting's on-topic share
    focus_span_s: float = 0.0
    parked: list[dict] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)
    nudges: list[dict] = field(default_factory=list)
    moods: list[dict] = field(default_factory=list)  # one per Gemini chunk: t0, t1, overall, tension, aggression, shouting, summary
    env: list[dict] = field(default_factory=list)
    levels: list[tuple[float, int, int]] = field(default_factory=list)  # (t, rms, peak), once a second
    paused_s: float = 0.0  # finished pauses
    paused_at: float | None = None  # set while paused
    ratings: list[int] = field(default_factory=list)
    rating_people: list[str] = field(default_factory=list)
    named_ratings: list[dict] = field(default_factory=list)
    wrap: dict | None = None

    # ---- time (a pause stops the clock) ----
    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    def pause(self, now: float | None = None) -> None:
        if self.paused_at is None:
            self.paused_at = now or time.time()

    def resume(self, now: float | None = None) -> float:
        """Ends the pause; returns how long it lasted."""
        if self.paused_at is None:
            return 0.0
        took = (now or time.time()) - self.paused_at
        self.paused_s += took
        self.paused_at = None
        return took

    def paused_total(self, now: float | None = None) -> float:
        now = now or time.time()
        return self.paused_s + (now - self.paused_at if self.paused_at is not None else 0.0)

    @property
    def scheduled_end(self) -> float:
        return self.started_at + self.minutes * 60 + self.paused_total(self.ended_at)

    def remaining_s(self, now: float | None = None) -> float:
        now = now or time.time()
        return self.started_at + self.minutes * 60 + self.paused_total(now) - now

    def elapsed_s(self, now: float | None = None) -> float:
        end = self.ended_at or now or time.time()
        return end - self.started_at - self.paused_total(end)

    # ---- agenda ----
    def agenda_items(self) -> list[tuple[str, float]]:
        """Numbered or bulleted agenda lines as (item, minutes, 0 when not given)."""
        return [(mt[1].strip(), float(mt[2] or 0)) for raw in self.agenda.splitlines() if (mt := AGENDA_LINE.match(raw))]

    def agenda_now(self, guess: str = "", now: float | None = None) -> str:
        """The agenda item that's up: by the clock when every item has a length, else `guess`
        (the drift LLM's pick) if it is quoted from the agenda."""
        items = self.agenda_items()
        if items and all(mins for _, mins in items):
            left = self.elapsed_s(now) / 60
            for item, mins in items:
                left -= mins
                if left < 0:
                    return item
            return items[-1][0]
        guess = re.sub(r",\s*\d+\s*min\w*\s*$", "", (guess or "").strip(), flags=re.I)
        return guess if guess and guess.lower() in self.agenda.lower() else ""

    # ---- speakers ----
    def resolve(self, spk: str) -> str:
        seen = set()
        while spk in self.speaker_alias and spk not in seen:
            seen.add(spk)
            spk = self.speaker_alias[spk]
        return spk

    def speaker_ids(self) -> list[str]:
        return sorted({self.resolve(spk) for seg in self.segments for spk, _ in seg.runs
                       if "?" not in spk})

    def refresh_speaker_names(self) -> None:
        # Recompute after Scribe enriches a committed line in place. A corrected
        # introduction must not leave its old name attached to the wrong voice.
        found: dict[str, set[str]] = {}
        for seg in self.segments:
            for spk, text in seg.runs:
                if "?" in spk:
                    continue
                name = introduction(text, self.invitees)
                if name:
                    found.setdefault(self.resolve(spk), set()).add(name)
        self.introduced_names = {spk: next(iter(names)) for spk, names in found.items() if len(names) == 1}

    def merge_speakers(self, src: str, dst: str) -> None:
        src, dst = self.resolve(src), self.resolve(dst)
        if src == dst:
            return
        if src in self.speaker_names and dst not in self.speaker_names:
            self.speaker_names[dst] = self.speaker_names[src]
        elif src in self.speaker_names and dst in self.speaker_names and self.speaker_names[src] != self.speaker_names[dst]:
            self.speaker_names[dst] = ""  # conflicting identities need a fresh confirmation
        self.speaker_names.pop(src, None)
        self.speaker_alias[src] = dst
        if src in self.context_names and dst not in self.context_names:
            self.context_names[dst] = self.context_names[src]
        self.context_names.pop(src, None)
        self.refresh_speaker_names()

    def assigned_name(self, spk: str) -> str:
        spk = self.resolve(spk)
        return self.speaker_names.get(spk, self.introduced_names.get(spk, self.context_names.get(spk, "")))

    def display_name(self, spk: str) -> str:
        spk = self.resolve(spk)
        name = self.assigned_name(spk)
        if name:
            return name
        # speaker_0 -> Speaker 1; after a lost Scribe session speaker_0~2 -> Speaker 1b
        if spk.startswith("voice_") and spk[6:].isdigit():  # Gemini's labels
            return f"Voice {int(spk[6:]) + 1}"
        base, _, session = spk.partition("~")
        if base.startswith("speaker_") and base[8:].isdigit():
            suffix = chr(ord("a") + int(session) - 1) if session.isdigit() else ""
            return f"Speaker {int(base[8:]) + 1}{suffix}"
        return "Unknown"

    def talk_seconds(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for seg in self.segments:
            for spk, s in seg.talk.items():
                name = self.display_name(spk)
                out[name] = out.get(name, 0.0) + s
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    def talk_share(self) -> dict[str, float]:
        secs = self.talk_seconds()
        total = sum(secs.values()) or 1.0
        return {k: v / total for k, v in secs.items()}

    def transcript(self, since: float = 0.0, named: bool = True) -> str:
        self.refresh_speaker_names()
        lines = []
        for seg in self.segments:
            if seg.t < since:
                continue
            for spk, text in seg.runs:
                lines.append(f"{self.display_name(spk)}: {text}" if named else text)
        return "\n".join(lines)

    # ---- people ----
    def headcount(self) -> int:
        """The count entered on the box, but never fewer people than distinct voices."""
        # Speakers from a reconnected Scribe session are probably the same people again,
        # so count the most voices heard in any one session, not the sum.
        per_session: dict[str, set[str]] = {}
        for seg in self.segments:
            for spk in seg.talk:
                spk = self.resolve(spk)
                if self.display_name(spk) != "Unknown":
                    group = "gemini" if spk.startswith("voice_") else spk.partition("~")[2]
                    per_session.setdefault(group, set()).add(spk)
        voices = max((len(v) for v in per_session.values()), default=0)
        return max(self.people, voices, 1 if self.segments else 0)


    # ---- scoring ----
    def on_topic_share(self) -> float | None:
        """0-1: the live on-topic score averaged over the meeting's time."""
        if self.focus_span_s:
            return self.focus_s / self.focus_span_s
        if not self.drift:
            return None
        weights = {"on_topic": 1.0, "drifting": 0.5, "off_topic": 0.0}
        return sum(weights[d["status"]] for d in self.drift) / len(self.drift)

    def balance(self) -> float | None:
        """1.0 when everyone in the room spoke equally, 0.0 when one voice had it all.
        People who never spoke count as a zero share; None with fewer than two people."""
        share = list(self.talk_share().values())
        if not share:
            return None
        share += [0.0] * (self.headcount() - len(share))
        if len(share) < 2:
            return None
        ideal = 1 / len(share)
        spread = sum(abs(s - ideal) for s in share) / (2 * (1 - ideal))
        return max(0.0, 1 - spread)

    def tone(self) -> float | None:
        """0 (hostile) to 1 (calm), from Gemini's per-chunk tension; aggression and shouting cost extra.
        Before the first chunk, the lines' own emotions (EMOTION_TONE), weighted by words."""
        if not self.moods:
            heard = [(EMOTION_TONE[seg.emotion], len(seg.text.split())) for seg in self.segments if seg.emotion in EMOTION_TONE]
            words = sum(w for _, w in heard)
            return sum(v * w for v, w in heard) / words if words else None
        per = [max(0.0, 1 - float(m.get("tension") or 0) - 0.25 * bool(m.get("aggression")) - 0.25 * bool(m.get("shouting")))
               for m in self.moods]
        return sum(per) / len(per)

    def on_time(self, now: float | None = None) -> float:
        """1 until the planned end; then each 10 % over the plan costs 0.2."""
        over = self.elapsed_s(now) / 60 - self.minutes
        return max(0.0, 1 - 2 * over / self.minutes) if over > 0 and self.minutes else 1.0

    def room(self) -> float | None:
        """0-1 comfort from the box's readings: 20-24 °C and 30-60 % humidity are perfect."""
        temps = [e["temp_c"] for e in self.env if e.get("temp_c") is not None]
        if not temps:
            return None
        t = sum(temps) / len(temps)
        comfort = 1 - 0.15 * max(0.0, 20 - t, t - 24)
        rhs = [e["rh"] for e in self.env if e.get("rh") is not None]
        if rhs:
            rh = sum(rhs) / len(rhs)
            comfort -= 0.01 * max(0.0, 30 - rh, rh - 60)
        return max(0.0, min(1.0, comfort))

    def score_parts(self, now: float | None = None) -> dict[str, float]:
        """Each part 0-1 as it counts toward the score. Readings weigh in as the planned time passes
        (elapsed / planned), the rest is SCORE_PRIOR: a minute off topic in a 30-minute meeting costs
        a thirtieth of what a whole meeting off topic would, so the live score moves calmly."""
        seen = min(1.0, self.elapsed_s(now) / (self.minutes * 60)) if self.minutes else 1.0
        raw = {"on_topic": self.on_topic_share(), "balance": self.balance(), "tone": self.tone(), "room": self.room()}
        parts = {k: SCORE_PRIOR + (v - SCORE_PRIOR) * seen for k, v in raw.items() if v is not None}
        parts["on_time"] = self.on_time(now)
        return parts

    def score(self, now: float | None = None) -> int | None:
        """0-100, live while the meeting runs: 40 on the agenda, 20 balance, 15 tone, 15 on time,
        10 the room (SCORE_PARTS). A part without data is left out and the others share its weight;
        the knob rating is shown apart. None until anyone has spoken."""
        if not self.segments and self.focus is None:
            return None
        parts = self.score_parts(now)
        weight = sum(SCORE_PARTS[k] for k in parts)
        return round(100 * (sum(v * SCORE_PARTS[k] for k, v in parts.items()) / weight) ** SCORE_LIFT)

    def speaker_stats(self) -> list[dict]:
        """Per person, for the manager view: talk share, how much of what they said was on the
        agenda (each line scored on its own), their tone from Gemini's
        per-line emotion, and a 0-100 rating with a one-line reason. Best first."""
        self.refresh_speaker_names()
        people: dict[str, dict] = {}
        for seg in self.segments:
            p = seg.on_topic
            for spk, text in seg.runs:
                spk = self.resolve(spk)
                if "?" in spk or self.display_name(spk) == "Unknown":
                    continue
                x = people.setdefault(self.display_name(spk), {"named": False, "talk_s": 0.0, "words": 0, "topic": [0.0, 0],
                                                              "tone": [0.0, 0], "emotions": {}})
                x["named"] |= bool(self.assigned_name(spk))
                words = len(text.split())
                x["words"] += words
                if p is not None:
                    x["topic"][0] += p * words
                    x["topic"][1] += words
                if seg.emotion in EMOTION_TONE:
                    x["tone"][0] += EMOTION_TONE[seg.emotion] * words
                    x["tone"][1] += words
                    x["emotions"][seg.emotion] = x["emotions"].get(seg.emotion, 0) + words
            for spk, secs in seg.talk.items():
                name = self.display_name(spk)
                if name in people:
                    people[name]["talk_s"] += secs
        total = sum(x["talk_s"] for x in people.values()) or 1.0
        n = max(len(people), self.headcount(), 1)
        useful = sum(x["talk_s"] / total * (x["topic"][0] / x["topic"][1]) for x in people.values() if x["topic"][1]) or 1.0
        out = []
        for name, x in people.items():
            share = x["talk_s"] / total
            on_topic = x["topic"][0] / x["topic"][1] if x["topic"][1] else None
            tone = x["tone"][0] / x["tone"][1] if x["tone"][1] else None
            # Airtime against a fair share: up to it counts in full, past 1.75x it starts to cost.
            ratio = share * n
            airtime = max(0.0, min(1.0, ratio) - max(0.0, ratio - 1.75) * 0.5) if n > 1 else 1.0
            parts = {"on_topic": (on_topic, 50), "airtime": (airtime, 30), "tone": (tone, 20)}
            have = {k: v for k, v in parts.items() if v[0] is not None}
            rating = round(100 * sum(v * w for v, w in have.values()) / sum(w for _, w in have.values()))
            out.append({
                "name": name, "named": x["named"], "rating": rating, "talk_s": round(x["talk_s"], 1),
                "talk_share": share, "words": x["words"], "on_topic": on_topic, "tone": tone,
                "value_share": share * on_topic / useful if on_topic is not None else None,
                "emotions": x["emotions"], "ratio": ratio, "people": n,
            })
        out.sort(key=lambda x: -x["rating"])
        for i, x in enumerate(out):
            x["tag"], x["why"] = _verdict(x, i == 0 and len(out) > 1)
            del x["ratio"], x["people"]
        return out

    def all_action_items(self) -> list[str]:
        items = [a["text"] for a in self.actions]
        if self.wrap:
            items += [i for i in self.wrap.get("action_items") or [] if i not in items]
        return items

    def stats_text(self) -> str:
        share = ", ".join(f"{k} {v:.0%}" for k, v in self.talk_share().items()) or "nobody spoke"
        silent = max(0, max(len(self.invitees), self.headcount()) - len(self.talk_share()))
        return (
            f"Length {self.elapsed_s() / 60:.0f} min of {self.minutes:.0f} planned. "
            f"Talk share: {share}. People who never spoke: {silent}. "
            f"On-topic share: {self.on_topic_share() if self.on_topic_share() is not None else 'n/a'}. "
            f"Parked: {[p['text'] for p in self.parked]}. Button action items: {[a['text'] for a in self.actions]}. "
            f"Mood per chunk (from the voices): {[(m.get('overall'), round(float(m.get('tension') or 0), 2), m.get('summary')) for m in self.moods] or 'n/a'}."
        )

    def to_json(self, now: float | None = None, drift_tail: int | None = 180) -> dict:
        """The live view for the dashboard; drift_tail keeps its timeline (a point per 10 s) short."""
        now = now or time.time()
        self.refresh_speaker_names()
        return {
            "id": self.id,
            "title": self.title,
            "agenda": self.agenda,
            "minutes": self.minutes,
            "invitees": self.invitees,
            "organizer": self.organizer,
            "source": self.source,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "remaining_s": self.remaining_s(now),
            "elapsed_s": self.elapsed_s(now),
            "talk_seconds": self.talk_seconds(),
            "talk_share": self.talk_share(),
            "speaker_stats": self.speaker_stats(),
            "speakers": [{"id": spk, "name": self.display_name(spk),
                          "assigned_name": self.assigned_name(spk)}
                         for spk in self.speaker_ids()],
            "transcript": [
                {"t": seg.t, "speaker": self.display_name(spk), "speaker_id": self.resolve(spk), "text": text, "emotion": seg.emotion, "intensity": seg.intensity}
                for seg in self.segments[-60:] for spk, text in seg.runs
            ],
            "drift": self.drift[-drift_tail:] if drift_tail else self.drift,
            "focus": round(self.focus * 100) if self.focus is not None else None,
            "on_topic_share": self.on_topic_share(),
            "parked": self.parked,
            "actions": self.actions,
            "nudges": self.nudges,
            "moods": self.moods,
            "tone": self.tone(),
            "env": self.env[-1] if self.env else None,
            "headcount": self.headcount(),
            "people": self.people,
            "paused": self.paused,
            "paused_s": round(self.paused_total(now)),
            "ratings": self.ratings,
            "rating_people": self.rating_people,
            "named_ratings": self.named_ratings,
            "score": self.score(now),
            "score_parts": {k: round(v, 3) for k, v in self.score_parts(now).items()},
            "wrap": self.wrap,
        }

    def archive(self) -> dict:
        """What is kept after the meeting (PLAN.md privacy default): no audio, no transcript."""
        data = self.to_json(drift_tail=None)
        data["transcript"] = None
        return data


def _verdict(x: dict, best: bool) -> tuple[str, str]:
    """A short tag and one plain sentence on what a person brought, from their numbers alone."""
    share, on, tone = x["talk_share"], x["on_topic"], x["tone"]
    crowd = x["people"] > 1
    loud, quiet = crowd and x["ratio"] >= 1.75, crowd and x["ratio"] < 0.4
    emo = x["emotions"]
    words = sum(emo.values()) or 1
    part = lambda kinds: sum(v for k, v in emo.items() if k in kinds) / words
    hostile, warm, strained = part(HOSTILE), part(WARM), part(STRAINED)
    talk = (f"Held the floor with {share:.0%} of the talk" if loud else f"Barely spoke, {share:.0%} of the talk" if quiet
            else f"Spoke {share:.0%} of the time")
    topic = ("" if on is None else f", {on:.0%} of it on the agenda" if on >= 0.75
             else f", mostly on the agenda ({on:.0%})" if on >= 0.5 else f", often off the agenda ({on:.0%} on topic)")
    feel = ("Got heated." if hostile >= 0.2 else "Sounded tense at times." if strained >= 0.3
            else "Upbeat and constructive." if warm >= 0.3 else "Calm throughout." if tone is not None else "")
    tag = ("Heated" if hostile >= 0.2 else "Most value" if best else "Drifted off" if on is not None and on < 0.5
           else "Dominated" if loud else "Quiet" if quiet else "On track" if on is not None and on >= 0.75 else "Steady")
    return tag, f"{talk}{topic}. {feel}".strip()
