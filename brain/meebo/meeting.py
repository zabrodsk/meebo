"""What Meebo knows about one meeting, and the numbers it derives from that."""

import time
import uuid
from dataclasses import dataclass, field

from .config import settings
from .stt import Segment
from .speaker_names import introduction


@dataclass
class Meeting:
    title: str
    agenda: str = ""
    minutes: float = 30
    invitees: list[str] = field(default_factory=list)
    source: str = "manual"  # manual | setup | calendar | adhoc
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
        """0 (hostile) to 1 (calm), from Gemini's per-chunk tension; aggression and shouting cost extra."""
        if not self.moods:
            return None
        per = [max(0.0, 1 - float(m.get("tension") or 0) - 0.25 * bool(m.get("aggression")) - 0.25 * bool(m.get("shouting")))
               for m in self.moods]
        return sum(per) / len(per)

    def score(self) -> int | None:
        """0–100 from what the box measured: 50 on topic, 30 balance, 20 tone (PLAN.md).
        A part without data is left out and the others share its weight; the knob rating is shown apart."""
        if self.ended_at is None:
            return None
        parts = {"on_topic": self.on_topic_share(), "balance": self.balance(), "tone": self.tone()}
        weights = {"on_topic": 50, "balance": 30, "tone": 20}
        have = {k: w for k, w in weights.items() if parts[k] is not None}
        if not have:
            return None
        return round(100 * sum(parts[k] * w for k, w in have.items()) / sum(have.values()))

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
            "source": self.source,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "remaining_s": self.remaining_s(now),
            "elapsed_s": self.elapsed_s(now),
            "talk_seconds": self.talk_seconds(),
            "talk_share": self.talk_share(),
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
            "score": self.score(),
            "wrap": self.wrap,
        }

    def archive(self) -> dict:
        """What is kept after the meeting (PLAN.md privacy default): no audio, no transcript."""
        data = self.to_json(drift_tail=None)
        data["transcript"] = None
        return data
