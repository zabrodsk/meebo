"""Batch transcription and emotion with Gemini (gemini-4-hydrogen by default).

The room's audio is buffered and sent to Gemini every GEMINI_CHUNK_S (10 min by
default) and when the meeting ends. Each chunk goes up through the Files API as a
WAV, and Gemini returns structured JSON: who said what and when, the emotion of
each line (aggression and shouting included), and the mood of the whole chunk.
Speaker labels carry over between chunks: the prompt lists the voices heard so far,
with their descriptions, and asks Gemini to reuse their labels. Names come only
from the calendar's attendee list.

Same interface as ScribeLive (send / flush / close / status), plus on_mood.
Gemini answers in about a minute, so the transcript, talk time and mood arrive per
chunk, not live.
"""

import asyncio
import io
import json
import logging
import time
import wave
from typing import Awaitable, Callable

import httpx

from .config import settings
from .stt import SAMPLE_RATE, MergeHandler, PartialHandler, Segment, SegmentHandler

log = logging.getLogger("meebo.gemini")

API = "https://generativelanguage.googleapis.com"
BYTES_PER_S = SAMPLE_RATE * 2
MIN_CHUNK_S = 2.0  # don't send less audio than this
RETRY_STATUS = {429, 500, 503, 504}  # overloaded or rate-limited: worth another go
RETRY_WAITS_S = (5, 15, 30, 60)

EMOTIONS = [
    "neutral", "calm", "positive", "laughing", "excited", "bored", "sad",
    "tense", "frustrated", "sarcastic", "angry", "aggressive", "shouting",
]

SCHEMA = {
    "type": "object",
    "properties": {
        "speakers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                },
                "required": ["label", "name", "description"],
            },
        },
        "segments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string"},
                    "start_s": {"type": "number"},
                    "end_s": {"type": "number"},
                    "text": {"type": "string"},
                    "emotion": {"type": "string", "enum": EMOTIONS},
                    "intensity": {"type": "number"},
                },
                "required": ["speaker", "start_s", "end_s", "text", "emotion", "intensity"],
            },
        },
        "mood": {
            "type": "object",
            "properties": {
                "overall": {"type": "string", "enum": EMOTIONS},
                "tension": {"type": "number"},
                "aggression": {"type": "boolean"},
                "shouting": {"type": "boolean"},
                "summary": {"type": "string"},
            },
            "required": ["overall", "tension", "aggression", "shouting", "summary"],
        },
    },
    "required": ["speakers", "segments", "mood"],
}

PROMPT = """You are the ears of Meebo, a small box in a meeting room. The audio is {length:.0f} s of a live meeting (16 kHz mono, one microphone on the wall).

1. Transcribe every utterance in the language spoken. Separate speakers by voice. Times are seconds from the start of this clip.
2. Label speakers S1, S2, ... Voices already heard earlier in this meeting:
{known}
   Reuse those labels for the same voices; give new voices the next free label.
3. Name a speaker only when the audio makes it clear (introductions, being addressed by name) AND the name is on the attendee list: {attendees}. Otherwise leave name "".
4. For each utterance, judge the emotion from the voice itself (tone, loudness, pace), not only the words: aggression, shouting, frustration, sarcasm, laughter and so on. intensity is 0 (flat) to 1 (extreme).
5. mood: the whole clip. tension 0 (relaxed) to 1 (hostile). aggression / shouting: true only if clearly present. summary: one short sentence.
Silence, noise or no speech: return empty speakers and segments and a neutral mood.

Meeting: {title}
Agenda: {agenda}"""

MoodHandler = Callable[[dict, float, float], Awaitable[None]]
ContextFn = Callable[[], dict]


def wav_bytes(pcm: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    return out.getvalue()


async def upload(client: httpx.AsyncClient, data: bytes, mime: str, name: str) -> dict:
    """Files API resumable upload in two calls. Returns the file resource."""
    key = {"x-goog-api-key": settings.gemini_key}
    r = await client.post(
        f"{API}/upload/v1beta/files",
        headers=key | {
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(data)),
            "X-Goog-Upload-Header-Content-Type": mime,
        },
        json={"file": {"display_name": name}},
    )
    r.raise_for_status()
    url = r.headers["x-goog-upload-url"]
    r = await client.post(
        url,
        headers=key | {"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
        content=data,
    )
    r.raise_for_status()
    f = r.json()["file"]
    for _ in range(30):  # audio is usually ACTIVE at once
        if f.get("state", "ACTIVE") == "ACTIVE":
            return f
        await asyncio.sleep(1)
        f = (await client.get(f"{API}/v1beta/{f['name']}", headers=key)).json()
    raise RuntimeError(f"file {f.get('name')} stuck in {f.get('state')}")


async def analyse(pcm: bytes, context: dict, known: list[dict]) -> dict:
    """One chunk of PCM -> Gemini's transcript, emotions and mood (SCHEMA)."""
    known_text = "\n".join(
        f"   {s['label']}: {s.get('name') or 'unnamed'} - {s.get('description', '')}" for s in known
    ) or "   (none yet)"
    prompt = PROMPT.format(
        length=len(pcm) / BYTES_PER_S,
        known=known_text,
        attendees=", ".join(context.get("invitees") or []) or "(none)",
        title=context.get("title") or "Meeting",
        agenda=(context.get("agenda") or "(none)")[:2000],
    )
    key = {"x-goog-api-key": settings.gemini_key}
    async with httpx.AsyncClient(timeout=300) as client:
        f = await upload(client, wav_bytes(pcm), "audio/wav", f"meebo-{int(time.time())}")
        try:
            body = {
                "contents": [{"parts": [{"file_data": {"mime_type": "audio/wav", "file_uri": f["uri"]}}, {"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "responseSchema": SCHEMA, "temperature": 0.2},
            }
            url = f"{API}/v1beta/models/{settings.gemini_stt_model}:generateContent"
            for wait in RETRY_WAITS_S + (None,):
                try:
                    r = await client.post(url, headers=key, json=body)
                    if r.status_code not in RETRY_STATUS or wait is None:
                        break
                    why = r.status_code
                except httpx.TransportError as e:  # dropped connection on a ~1 min request
                    if wait is None:
                        raise
                    why = type(e).__name__
                log.info("gemini %s, retrying in %d s", why, wait)
                await asyncio.sleep(wait)
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            return json.loads("".join(p.get("text", "") for p in parts))
        finally:
            try:
                await client.delete(f"{API}/v1beta/{f['name']}", headers=key)  # no audio left at Google
            except httpx.HTTPError:
                pass


class GeminiChunks:
    def __init__(
        self,
        on_segment: SegmentHandler,
        on_partial: PartialHandler,
        on_merge: MergeHandler,
        on_mood: MoodHandler | None = None,
        context: ContextFn | None = None,
    ):
        self.on_segment, self.on_partial, self.on_mood = on_segment, on_partial, on_mood
        self.context = context or (lambda: {})
        self.chunk_s = min(settings.gemini_chunk_s, 60.0) if settings.demo else settings.gemini_chunk_s
        self._buf = bytearray()
        self._anchors: list[tuple[int, float]] = []  # (byte offset, wall clock) where audio resumed
        self._last_send = 0.0
        self._queue: asyncio.Queue = asyncio.Queue()
        self._worker = asyncio.create_task(self._work())
        self.speakers: dict[str, dict] = {}  # S1 -> {label, name, description}
        self.status = f"gemini {settings.gemini_stt_model}: listening"

    # ---- audio in ----
    async def send(self, pcm: bytes) -> None:
        now = time.time()
        if not self._buf or now - self._last_send > 1.0:
            self._anchors.append((len(self._buf), now - len(pcm) / BYTES_PER_S))
        self._buf += pcm
        self._last_send = now
        if len(self._buf) >= self.chunk_s * BYTES_PER_S:
            self._cut()

    async def flush(self) -> None:
        pass  # mute and pause just leave a gap; the chunk carries on

    async def close(self) -> None:
        self._cut()
        await self._queue.put(None)
        try:
            await asyncio.wait_for(self._worker, timeout=360)
        except asyncio.TimeoutError:
            log.warning("gemini: last chunk still running after 6 min, giving up")
            self._worker.cancel()

    def _cut(self) -> None:
        if len(self._buf) >= MIN_CHUNK_S * BYTES_PER_S:
            self._queue.put_nowait((bytes(self._buf), list(self._anchors)))
        self._buf.clear()
        self._anchors.clear()

    # ---- chunks out ----
    @staticmethod
    def _wall(anchors: list[tuple[int, float]], offset_s: float) -> float:
        """Clip time -> wall clock, across gaps (mute, pause) in the audio."""
        byte = int(offset_s * BYTES_PER_S)
        off, t = anchors[0]
        for a_off, a_t in anchors:
            if a_off > byte:
                break
            off, t = a_off, a_t
        return t + (byte - off) / BYTES_PER_S

    async def _work(self) -> None:
        while True:
            item = await self._queue.get()
            if item is None:
                return
            pcm, anchors = item
            self.status = f"gemini {settings.gemini_stt_model}: analysing {len(pcm) / BYTES_PER_S:.0f} s"
            await self.on_partial("[Gemini is listening back…]")
            started = time.monotonic()
            try:
                out = await analyse(pcm, self.context(), list(self.speakers.values()))
            except Exception as e:  # keep the meeting going; this chunk is lost
                log.warning("gemini chunk failed: %s", e)
                self.status = f"gemini: last chunk failed ({type(e).__name__})"
                await self.on_partial("")
                continue
            log.info("gemini: %.0f s of audio in %.0f s, %d lines", len(pcm) / BYTES_PER_S,
                     time.monotonic() - started, len(out.get("segments") or []))
            self.status = f"gemini {settings.gemini_stt_model}: listening"
            await self.on_partial("")
            await self._deliver(out, anchors, len(pcm) / BYTES_PER_S)

    async def _deliver(self, out: dict, anchors: list[tuple[int, float]], length: float) -> None:
        for s in out.get("speakers") or []:
            label = s.get("label") or ""
            if label:
                prev = self.speakers.get(label, {})
                self.speakers[label] = {**prev, **{k: v for k, v in s.items() if v}, "label": label}
        for seg in sorted(out.get("segments") or [], key=lambda x: x.get("start_s", 0)):
            text = (seg.get("text") or "").strip()
            if not text:
                continue
            spk = speaker_id(seg.get("speaker"))
            start, end = float(seg.get("start_s") or 0), float(seg.get("end_s") or 0)
            dur = max(0.3, end - start) if end > start else max(0.3, len(text.split()) / 2.8)
            await self.on_segment(Segment(
                t=self._wall(anchors, end or start),
                text=text,
                talk={spk: dur},
                runs=[(spk, text)],
                emotion=seg.get("emotion") or "neutral",
                intensity=float(seg.get("intensity") or 0),
            ))
        if self.on_mood:
            mood = dict(out.get("mood") or {})
            mood["names"] = {speaker_id(k): v["name"] for k, v in self.speakers.items() if v.get("name")}
            await self.on_mood(mood, self._wall(anchors, 0), self._wall(anchors, length))


def speaker_id(label: str | None) -> str:
    """Gemini's S1, S2 -> voice_0, voice_1. Not speaker_N: those are Scribe's live ids,
    and the two services number voices independently."""
    label = (label or "").strip().upper()
    if label.startswith("S") and label[1:].isdigit() and int(label[1:]) >= 1:
        return f"voice_{int(label[1:]) - 1}"
    return "voice_?"
