"""Live speech-to-text with speaker labels.

ScribeLive streams the box's PCM to ElevenLabs Scribe v3 Live (diarize=true) and
reports text at commit, then adds speaker labels to the same Segment. Topic scoring
also consumes live partials, without waiting for either event. Scribe drops a session after ~15 s without audio,
so while the room is muted, paused or the box is talking it sends a little silence
to keep the session (and its speaker ids) alive. If a session is lost anyway, the
next one's speaker ids get a "~<session>" suffix so they never land on the wrong
person. MockSTT needs no key: it turns loud stretches of
audio into "[speech]" segments from a single speaker, so the rest of the pipeline
can be exercised offline.
"""

import asyncio
import base64
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable
from urllib.parse import urlencode

import numpy as np
import websockets

from .config import settings

log = logging.getLogger("meebo.stt")

SAMPLE_RATE = 16000
WORDS_PER_SECOND = 2.8  # fallback when Scribe sends no word timings
KEEPALIVE_EVERY_S = 5.0  # Scribe closes after 15 s without client audio
KEEPALIVE_MAX_IDLE_S = 900.0  # let a session go after a 15 min pause
COMMIT_EVERY_S = 25.0  # archive segmentation only; live scoring consumes partials immediately
PREVIOUS_TEXT_CHARS = 50  # context for a reconnected session; Scribe works best under 50
# Errors after which retrying at once won't help.
FATAL_ERRORS = {"auth_error", "quota_exceeded", "unaccepted_terms", "invalid_request", "session_time_limit_exceeded"}
SILENCE_100MS = b"\x00" * (SAMPLE_RATE // 10 * 2)


@dataclass
class Segment:
    t: float  # wall clock when committed
    text: str
    # seconds spoken per raw speaker id ("speaker_0", ...) in this segment
    talk: dict[str, float] = field(default_factory=dict)
    # [(speaker_id, text)] runs, in order, for the transcript view
    runs: list[tuple[str, str]] = field(default_factory=list)
    emotion: str = ""  # Gemini only: the voice's emotion (EMOTIONS in gemini_stt.py)
    intensity: float = 0.0
    assistant_query: bool = False  # addressed to Meebo; excluded from topic scoring
    on_topic: float | None = None  # this line alone, scored after it arrives (Room._score_line), for the per-person report


SegmentHandler = Callable[[Segment], Awaitable[None]]
PartialHandler = Callable[[str], Awaitable[None]]
MergeHandler = Callable[[str, str], Awaitable[None]]


def speaker_key(raw: str | None, session: int) -> str:
    """Scribe's speaker id, made unique across sessions: speaker_0, then speaker_0~2, ..."""
    raw = raw or "speaker_?"
    return raw if session <= 1 else f"{raw}~{session}"


def segment_from_words(text: str, words: list[dict], session: int = 1) -> Segment:
    talk: dict[str, float] = {}
    runs: list[tuple[str, str]] = []
    for w in words:
        if w.get("type") not in (None, "word"):
            if runs and w.get("type") == "spacing":
                runs[-1] = (runs[-1][0], runs[-1][1] + w.get("text", ""))
            continue
        spk = speaker_key(w.get("speaker_id"), session)
        start, end = w.get("start"), w.get("end")
        dur = (end - start) if isinstance(start, (int, float)) and isinstance(end, (int, float)) else 1 / WORDS_PER_SECOND
        talk[spk] = talk.get(spk, 0.0) + max(dur, 0.0)
        if runs and runs[-1][0] == spk:
            runs[-1] = (spk, runs[-1][1] + w.get("text", ""))
        else:
            runs.append((spk, w.get("text", "")))
    if not words and text:
        spk = speaker_key(None, session)
        talk[spk] = len(text.split()) / WORDS_PER_SECOND
        runs.append((spk, text))
    return Segment(t=time.time(), text=text, talk=talk, runs=[(s, r.strip()) for s, r in runs if r.strip()])


class ScribeLive:
    """One Scribe v3 Live session. Reconnects lazily when audio arrives after a drop."""

    def __init__(self, on_segment: SegmentHandler, on_partial: PartialHandler, on_merge: MergeHandler):
        self.on_segment, self.on_partial, self.on_merge = on_segment, on_partial, on_merge
        self._ws = None
        self._reader: asyncio.Task | None = None
        self._keepalive: asyncio.Task | None = None
        self._connecting = asyncio.Lock()
        self._retry_at = 0.0
        self._session = 0  # sessions opened so far in this meeting
        self._fresh = False  # no chunk sent yet in the current session
        self._last_text = ""  # tail of the transcript, sent as previous_text after a reconnect
        self._last_audio_at = 0.0  # monotonic time of the last real audio chunk
        self._uncommitted_s = 0.0  # seconds of audio sent since the last commit
        self.status = "idle"

    def _url(self) -> str:
        q = {
            "model_id": settings.stt_model,
            "audio_format": "pcm_16000",
            "commit_strategy": "vad",
            "include_timestamps": "true",
            "diarize": "true" if settings.stt_model == "scribe_v3_live" else "false",
            # The default 1.5 s rarely happens in real talk, so nothing got committed;
            # 0.6 s commits each sentence about a second after it ends.
            "vad_silence_threshold_secs": str(settings.stt_vad_silence_s),
        }
        if settings.stt_language:
            q["language_code"] = settings.stt_language
        return "wss://api.elevenlabs.io/v1/speech-to-text/realtime?" + urlencode(q)

    async def _connect(self) -> bool:
        async with self._connecting:
            if self._ws is not None:
                return True
            if time.monotonic() < self._retry_at:
                return False
            try:
                self._ws = await websockets.connect(
                    self._url(), additional_headers={"xi-api-key": settings.elevenlabs_key}, max_size=2**22,
                    open_timeout=20, ping_interval=30, ping_timeout=60,  # venue WiFi drops packets
                )
            except Exception as e:  # network or auth failure: back off and try again later
                log.warning("scribe connect failed: %s", e)
                self.status = f"error: {e}"
                self._retry_at = time.monotonic() + 5
                return False
            self._session += 1
            self._fresh = True
            self._uncommitted_s = 0.0
            self.status = "connected" if self._session == 1 else f"connected (session {self._session})"
            self._reader = asyncio.create_task(self._read(self._ws, self._session))
            if self._keepalive is None or self._keepalive.done():
                self._keepalive = asyncio.create_task(self._keep_alive())
            return True

    async def _read(self, ws, session: int) -> None:
        # Text arrives before speaker labels. Publish it immediately, then enrich the
        # same Segment in place when diarization arrives. Never clear a newer partial
        # when an older segment's speaker labels finally arrive.
        diarized = settings.stt_model == "scribe_v3_live"
        pending: dict[int, Segment] = {}
        try:
            async for raw in ws:
                msg = json.loads(raw)
                kind = msg.get("message_type")
                if kind == "partial_transcript":
                    await self.on_partial(msg.get("text", ""))
                elif kind == "committed_transcript" and diarized:
                    self._uncommitted_s = 0.0
                    text = msg.get("text", "").strip()
                    await self.on_partial("")
                    if text:
                        seg = Segment(t=time.time(), text=text,
                                      runs=[(speaker_key(None, session), text)])
                        index = msg.get("segment_index")
                        if index is not None:
                            pending[index] = seg
                        self._last_text = text[-PREVIOUS_TEXT_CHARS:]
                        await self.on_segment(seg)
                elif kind == "diarized_transcript" or (kind == "committed_transcript_with_timestamps" and not diarized):
                    seg = segment_from_words(msg.get("text", ""), msg.get("words") or [], session)
                    prior = pending.pop(msg.get("segment_index"), None) if diarized else None
                    if prior is not None:
                        prior.talk, prior.runs = seg.talk, seg.runs
                        continue
                    self._uncommitted_s = 0.0
                    await self.on_partial("")
                    if seg.text.strip():
                        self._last_text = seg.text.strip()[-PREVIOUS_TEXT_CHARS:]
                        await self.on_segment(seg)
                elif kind == "speakers_merged":
                    await self.on_merge(speaker_key(msg["from_speaker_id"], session), speaker_key(msg["to_speaker_id"], session))
                elif kind == "session_started":
                    log.info("scribe session %s (%s)", msg.get("session_id"), msg.get("config", {}).get("model_id"))
                elif "error" in msg:
                    log.warning("scribe %s: %s", kind, msg.get("error"))
                    self.status = f"{kind}: {msg.get('error')}"
                    if kind in FATAL_ERRORS:
                        self._retry_at = time.monotonic() + 60
        except websockets.ConnectionClosed as e:
            log.info("scribe closed: %s", e)
        finally:
            if self._ws is ws:
                self._ws = None
                if self.status.startswith("connected"):
                    self.status = "idle"

    async def send(self, pcm: bytes) -> None:
        if not await self._connect():
            return
        self._last_audio_at = time.monotonic()
        self._uncommitted_s += len(pcm) / 2 / SAMPLE_RATE
        await self._send_chunk(pcm, commit=self._uncommitted_s >= COMMIT_EVERY_S)

    async def _send_chunk(self, pcm: bytes, commit: bool = False) -> None:
        msg = {
            "message_type": "input_audio_chunk",
            "audio_base_64": base64.b64encode(pcm).decode(),
            "commit": commit,
            "sample_rate": SAMPLE_RATE,
        }
        if self._fresh and self._session > 1 and self._last_text:
            msg["previous_text"] = self._last_text  # only allowed on a session's first chunk
        if commit:
            self._uncommitted_s = 0.0
        try:
            await self._ws.send(json.dumps(msg))
            self._fresh = False
        except (websockets.ConnectionClosed, AttributeError):
            self._ws = None

    async def _keep_alive(self) -> None:
        """Send 100 ms of silence every few seconds while no real audio arrives (mute, pause, box talking)."""
        while True:
            await asyncio.sleep(KEEPALIVE_EVERY_S)
            if self._ws is None:
                return
            idle = time.monotonic() - self._last_audio_at
            if idle > KEEPALIVE_MAX_IDLE_S:
                return  # a long break: let Scribe close it, the next audio opens a new session
            if idle >= KEEPALIVE_EVERY_S:
                await self._send_chunk(SILENCE_100MS)

    async def flush(self) -> None:
        """Commit whatever is buffered (end of meeting, mute)."""
        if self._ws is None:
            return
        if self._uncommitted_s:
            await self._send_chunk(b"", commit=True)

    async def close(self) -> None:
        ws, self._ws = self._ws, None
        if ws is not None:
            await ws.close()
        for task in (self._reader, self._keepalive):
            if task:
                task.cancel()
        self.status = "idle"


async def _quiet(_text: str) -> None:
    pass  # Gemini's "listening back" note would hide Scribe's live partials


class MockSTT:
    """Energy-based stand-in: every loud stretch becomes a '[speech]' segment."""

    THRESHOLD = 900  # RMS on the int16 scale

    def __init__(self, on_segment: SegmentHandler, on_partial: PartialHandler, on_merge: MergeHandler):
        self.on_segment, self.on_partial = on_segment, on_partial
        self._voiced = 0.0
        self._silent = 0.0
        self.status = "mock (no ELEVENLABS_API_KEY)"

    async def send(self, pcm: bytes) -> None:
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
        if samples.size == 0:
            return
        dur = samples.size / SAMPLE_RATE
        rms = float(np.sqrt(np.mean(samples**2)))
        if rms > self.THRESHOLD:
            self._voiced += dur
            self._silent = 0.0
            await self.on_partial("[speech…]")
        else:
            self._silent += dur
            if self._voiced and self._silent > 0.6:
                await self.flush()

    async def flush(self) -> None:
        if self._voiced:
            seg = Segment(t=time.time(), text="[speech]", talk={"speaker_0": self._voiced}, runs=[("speaker_0", "[speech]")])
            self._voiced = 0.0
            await self.on_partial("")
            await self.on_segment(seg)

    async def close(self) -> None:
        await self.flush()


class Both:
    """Scribe live (transcript and drift as people talk) plus Gemini every GEMINI_CHUNK_S
    (emotion, names, a better transcript that replaces the live one for its window)."""

    def __init__(self, live, batch):
        self.live, self.batch = live, batch

    @property
    def status(self) -> str:
        return f"live: {self.live.status} | {self.batch.status}"

    async def send(self, pcm: bytes) -> None:
        await self.live.send(pcm)
        await self.batch.send(pcm)

    async def flush(self) -> None:
        await self.live.flush()
        await self.batch.flush()

    async def close(self) -> None:
        await self.live.close()
        await self.batch.close()  # waits for Gemini's last chunk


def make_stt(on_segment: SegmentHandler, on_partial: PartialHandler, on_merge: MergeHandler, on_mood=None, context=None):
    if settings.stt in ("gemini", "both"):
        from .gemini_stt import GeminiChunks

        batch = GeminiChunks(on_segment, on_partial if settings.stt == "gemini" else _quiet, on_merge, on_mood, context)
        if settings.stt == "gemini":
            return batch
        live = ScribeLive(on_segment, on_partial, on_merge) if settings.has_stt else MockSTT(on_segment, on_partial, on_merge)
        return Both(live, batch)
    cls = ScribeLive if settings.stt == "scribe" and settings.has_stt else MockSTT
    return cls(on_segment, on_partial, on_merge)
