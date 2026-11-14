"""One meeting room: the box connected to it, the meeting in progress, and the rules.

Phases: idle -> setup -> meeting (which can be paused) -> rating -> idle. The box
is a thin terminal: it streams audio and button events up, and this module decides
what its screen, lights and speaker do (PROTOCOL.md). Two things belong to the box:
mute and pause are toggled there and only reported here, and setup runs on the box
until the knob press sends setup_start; the brain mirrors it for the dashboard.
"""

import asyncio
import json
import logging
import math
import time
import wave
import hashlib
import re

from fastapi import WebSocket

from . import audio_topic, calendar_graph, insights, llm, speaker_names, voice_questions, live_mood
from .config import settings
from .lines import line, named_drift, slot
from .voice_messages import Facts, prepare_spoken, ready_text, warm_texts
from .meeting import Meeting
from .stt import Segment, make_stt
from .tts import speak_pcm

log = logging.getLogger("meebo.room")

GREEN, AMBER, RED, PURPLE, GREY, BLUE = "#22c55e", "#f59e0b", "#ef4444", "#a78bfa", "#9ca3af", "#38bdf8"
ACCENT = "#e5484d"  # Meebo's red accent (dashboard --accent too)
BYTES_PER_S = 32000  # 16 kHz * 2 bytes
CHIME = "nudge:d=16,o=6,b=180:e,g"
# The on-topic check judges the last LATEST_WORDS words said (about 10 s of talk, the live
# partial included) with up to CONTEXT_WORDS from the last CONTEXT_S before them as context.
LATEST_WORDS, CONTEXT_WORDS, CONTEXT_S = 25, 80, 150
FOCUS_TAU_S = 1.5  # follow topic changes quickly at the three-second check cadence
ON_TRACK_AT, OFF_TOPIC_BELOW = 0.6, 0.35  # score thresholds for ON TRACK / DRIFTING / OFF TOPIC
OFF_NUDGE_S = 2  # wait after OFF TOPIC detection; demo mode speaks immediately
# A named drift nudge waits this long for the tangent label, then for its live TTS, before the scripted line.
LABEL_WAIT_S, NAMED_TTS_WAIT_S = 1.5, 2.5
DRIFT_SAMPLE_S = 10  # the timeline gets a point at least this often
BROADCAST_GAP_S = 0.25  # dashboards get at most 4 states a second
DEVICE_IO_TIMEOUT_S = 2
DEVICE_CLOSE_TIMEOUT_S = 0.5
CACHE_ACK_TIMEOUT_S = 5
SETUP_TIMEOUT_S = 90  # the box gives up after 60 s without input and says so; this is the backstop
EVENT_EARLY_S = 600  # an event counts as this room's meeting from 10 min before its start
LENGTH_STEP, LENGTH_MIN, LENGTH_MAX = 5, 5, 120  # the box's knob: minutes per detent, and the range


class DeviceLink:
    """The open WebSocket to the box (or to bridge_serial.py / sim_device.py)."""

    def __init__(self, ws: WebSocket, device_id: str):
        self.ws, self.id = ws, device_id
        self.info: dict = {"id": device_id, "connected_at": time.time()}
        self._play_lock = asyncio.Lock()
        self.closed = False
        self.paused = False  # the meeting is paused: hold speech until it resumes
        self._audio_replies: asyncio.Queue = asyncio.Queue()
        self._current_play: asyncio.Task | None = None
        self._audio_epoch = 0
        self._cached_clips: set[str] = set()
        self._closing = False

    async def close(self) -> None:
        self.closed = True
        if self._current_play and self._current_play is not asyncio.current_task():
            self._current_play.cancel()
        if self._closing:
            return
        self._closing = True
        try:
            async with asyncio.timeout(DEVICE_CLOSE_TIMEOUT_S):
                await self.ws.close(code=4000, reason="device connection retired")
        except Exception:
            pass

    async def send(self, msg: dict) -> None:
        if msg.get("type") == "stop_audio":
            self._audio_epoch += 1
            if self._current_play and self._current_play is not asyncio.current_task():
                self._current_play.cancel()
        if self.closed:
            return
        try:
            async with asyncio.timeout(DEVICE_IO_TIMEOUT_S):
                await self.ws.send_text(json.dumps(msg))
        except Exception:
            await self.close()

    async def send_bytes(self, data: bytes) -> None:
        if self.closed:
            raise RuntimeError("box disconnected")
        try:
            async with asyncio.timeout(DEVICE_IO_TIMEOUT_S):
                await self.ws.send_bytes(data)
        except Exception as exc:
            await self.close()
            raise RuntimeError("box audio send failed") from exc

    def streams(self, pcm: bytes) -> bool:
        """Whether play(pcm, stream_new=True) streams: the box has no cache, or not this clip yet.
        A cache upload during a meeting timed out against the mic stream and cut the link (14 Nov)."""
        return not self.info.get("cached_audio") or hashlib.sha256(pcm).hexdigest()[:32] not in self._cached_clips

    async def play(self, pcm: bytes, stream_new: bool = False) -> None:
        """Play a clip the box has cached, else send PCM at about real time, never more than
        0.5 s ahead of the speaker. `stream_new` streams a clip the box doesn't have yet instead of uploading it."""
        epoch = self._audio_epoch
        async with self._play_lock:
            if self.closed or epoch != self._audio_epoch:
                return
            if not (self.streams(pcm) if stream_new else not self.info.get("cached_audio")):
                self._current_play = asyncio.current_task()
                try:
                    while self.paused and not self.closed:
                        await asyncio.sleep(.05)
                    started = time.monotonic()
                    for attempt in range(2):
                        clip = await self._cache_pcm(pcm)
                        if epoch != self._audio_epoch or self.closed:
                            return
                        await self.send({"type": "audio_play", "id": clip})
                        log.info("clip play %s: ready in %.0f ms, %.2f s audio", clip, (time.monotonic()-started)*1000, len(pcm)/BYTES_PER_S)
                        try:
                            await self._audio_reply(clip, {"clip_done"}, len(pcm)/BYTES_PER_S + 10)
                            break
                        except RuntimeError:
                            # Flash cache can evict an older clip. Its error removed
                            # our cache hint; upload it and retry once.
                            if attempt or epoch != self._audio_epoch or self.closed:
                                raise
                    await asyncio.sleep(.15)  # the last 128 ms may still be in I2S DMA
                except (TimeoutError, RuntimeError):
                    log.warning("cached audio did not complete on %s", self.id)
                finally:
                    self._current_play = None
                return
            t0, sent = time.monotonic(), 0.0
            for i in range(0, len(pcm), 3200):
                if self.paused:
                    held = time.monotonic()
                    while self.paused and not self.closed:
                        await asyncio.sleep(0.05)
                    t0 += time.monotonic() - held
                lead = sent - (time.monotonic() - t0)
                if lead > 0.5:
                    await asyncio.sleep(lead - 0.5)
                if self.closed or epoch != self._audio_epoch:
                    return
                try:
                    await self.send_bytes(pcm[i : i + 3200])
                except Exception:
                    self.closed = True
                    return
                sent += len(pcm[i : i + 3200]) / BYTES_PER_S

    async def _audio_reply(self, clip: str, wanted: set[str], timeout: float = 10) -> str:
        async with asyncio.timeout(timeout):
            while True:
                key, value = await self._audio_replies.get()
                if value != clip:
                    continue
                if key == "audio_error":
                    self._cached_clips.discard(clip)
                    raise RuntimeError("box rejected cached audio")
                if key in wanted:
                    return key

    async def _cache_pcm(self, pcm: bytes) -> str:
        clip = hashlib.sha256(pcm).hexdigest()[:32]
        if clip in self._cached_clips:
            return clip
        try:
            await self.send({"type": "audio_prepare", "id": clip, "bytes": len(pcm)})
            if self.closed:
                raise RuntimeError("box disconnected")
            reply = await self._audio_reply(clip, {"audio_ready", "audio_cached"}, CACHE_ACK_TIMEOUT_S)
            if reply == "audio_ready":
                for i in range(0, len(pcm), 3200):
                    await self.send_bytes(pcm[i:i+3200])
                    if self.info.get("audio_chunk_ack"):
                        # One flash write in flight, leaving room for mic and control traffic.
                        await self._audio_reply(clip, {"audio_chunk"}, CACHE_ACK_TIMEOUT_S)
                    else:
                        await asyncio.sleep(.05)  # older firmware: bounded upload rate
                await self._audio_reply(clip, {"audio_cached"}, CACHE_ACK_TIMEOUT_S)
        except (TimeoutError, RuntimeError):
            # A partial upload must be discarded before another clip is sent.
            await self.close()
            raise
        self._cached_clips.add(clip)
        return clip

    async def cache(self, pcm: bytes) -> None:
        async with self._play_lock:
            await self._cache_pcm(pcm)


class Room:
    def __init__(self) -> None:
        self.device: DeviceLink | None = None
        self.muted = False
        self.phase = "idle"
        self.meeting: Meeting | None = None
        self.rating_until = 0.0
        self._rating_busy = False
        self._rating_task: asyncio.Task | None = None
        self._names_task: asyncio.Task | None = None
        self._rules_task: asyncio.Task | None = None
        self._names_checked_at = 0.0
        self._names_fingerprint = ""
        self.setup: dict = {"people": 2, "minutes": 30, "at": 0.0}
        self._speaking_left = 0.0  # what was left of a nudge when the meeting paused
        self.partial = ""
        self.stt = None
        self.speaking_until = 0.0
        self.last_level: dict = {}
        self.env: dict = {}  # corrected for the board's heat (MEEBO_TEMP_OFFSET)
        self.env_raw: dict = {}  # as the sensor reports it
        self.history: list[dict] = self._load_history()
        self.calendar: list[dict] = []  # upcoming events, filled by calendar_graph.run
        self.ui_clients: set[WebSocket] = set()
        self._ui_locks: dict[WebSocket, asyncio.Lock] = {}
        self._ui_dirty = False
        self._ui_blob = ""
        self._pushed_at = 0.0
        self._pusher: asyncio.Task | None = None
        self._sent_ui: dict[str, str] = {}
        self._drift_task: asyncio.Task | None = None
        self._last_drift_at = 0.0
        self._last_topic_text = ""
        self._topic_text_at = 0.0
        self._topic_wakeup: asyncio.TimerHandle | None = None
        self._topic_nudge_task: asyncio.Task | None = None
        self._topic_latency_ms: int | None = None
        self._topic_source: str | None = None
        self._topic_error: str | None = None
        self._topic_audio = bytearray()
        self._topic_audio_at = 0.0
        self._topic_audio_bytes = 0
        self._topic_audio_checked = 0
        self._topic_audio_epoch = 0
        self._mood_audio = bytearray()
        self._mood_audio_at = 0.0
        self._mood_epoch = 0
        self._mood_checked_at = 0.0
        self._mood_task: asyncio.Task | None = None
        self.live_mood: dict | None = None
        self._mood_error: str | None = None
        self._stt_pending = bytearray()
        self._stt_sender: asyncio.Task | None = None
        self._focus_at = 0.0
        self._off_since = 0.0
        self._off_nudge_timer: asyncio.TimerHandle | None = None
        self._explain_task: asyncio.Task | None = None  # labels the latest status change (_explain)
        self._fired: set[str] = set()
        self._wav: wave.Wave_write | None = None
        self._tasks: set[asyncio.Task] = set()
        self._line_tasks: set[asyncio.Task] = set()
        self._messages: dict[str, tuple[Facts, asyncio.Task]] = {}
        self._line_slots = asyncio.Semaphore(4)  # Gemini delivers a chunk's lines at once
        self._voice_task: asyncio.Task | None = None
        self._voice_epoch = 0
        self._voice_partial_timer: asyncio.TimerHandle | None = None
        self._voice_partial_is_query = False
        self._voice_partial_answered = False
        self._voice_guard_until = 0.0
        self._voice_topic_after = 0.0
        self._voice_armed_until = 0.0
        self._voice_last = ("", 0.0)
        self.voice_query: dict = {"status": "ready", "question": "", "answer": ""}

    def spawn(self, coro) -> asyncio.Task:
        """Run slow work (LLM, TTS) without stalling the device's audio stream."""
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # ------------------------------------------------------------------ device
    async def attach(self, link: DeviceLink) -> None:
        old = self.device
        self._cancel_voice()
        self.device = link
        if old and old is not link:
            old.closed = True
            if old._current_play:
                old._current_play.cancel()
            self.spawn(old.close())
        self._reset_audio_topic()
        self._sent_ui.clear()
        log.info("device %s connected", link.id)
        await link.send({"type": "volume", "value": settings.speaker_volume})
        await self.render(force=True)

    async def detach(self, link: DeviceLink) -> None:
        link.closed = True
        if self.device is link:
            self._cancel_voice()
            self.device = None
            self._reset_audio_topic()
            log.info("device %s disconnected", link.id)

    async def on_device_json(self, link: DeviceLink, msg: dict) -> None:
        if getattr(link, "closed", False) or (self.device is not None and self.device is not link):
            return
        kind = msg.get("type")
        if kind == "hello":
            link.info.update({k: msg.get(k) for k in ("fw", "transport", "device", "cached_audio", "audio_chunk_ack")})
            self.muted = bool(msg.get("muted", False))
            # The box owns pause: adopt what it says, then tell it which mode we are in
            # (it may have rebooted, or missed a mode message while it was offline).
            await self.set_paused(bool(msg.get("paused", False)))
            link.paused = bool(self.phase == "meeting" and self.meeting and self.meeting.paused)
            mode = self._mode_msg()
            if mode:
                await link.send(mode)
            if link.info.get("cached_audio"):
                self.spawn(self._warm_audio(link))
            return
        if kind != "event":
            return
        key, value = msg.get("key"), msg.get("value")
        link.info["last_event_at"] = time.time()
        if key == "level":
            self.last_level = value or {}
            if self.meeting and isinstance(value, dict):
                self.meeting.levels.append((time.time(), int(value.get("rms", 0)), int(value.get("peak", 0))))
        elif key in ("temp_c", "rh", "chip_c"):
            self.env_raw[key] = value
            self.env.update(self._corrected_env())
            self.env["raw"] = dict(self.env_raw)
            self.env["t"] = time.time()
            if self.meeting and key == "rh":
                self.meeting.env.append(dict(self.env))
        elif key == "muted":
            self.muted = bool(value)
            if self.muted and self._cancel_voice():
                await self.send({"type": "stop_audio"})
            self._reset_audio_topic()
            if self.muted and self.stt:
                self.spawn(self._flush_stt(self.stt))
        elif key == "heartbeat":
            link.info["heartbeat"] = value
        elif key == "setup_people":
            n = max(1, int(value))
            if self.phase == "meeting" and self.meeting:
                self.meeting.people = n  # headcount fixed with the knob while paused
            elif self.phase in ("idle", "setup"):
                self._setup(people=n)
        elif key == "setup_length" and self.phase in ("idle", "setup"):
            self._setup(minutes=int(value))
        elif key == "setup_start":
            v = value if isinstance(value, dict) else {}
            people = max(1, int(v.get("people", self.setup["people"])))
            minutes = max(1, int(v.get("minutes", self.setup["minutes"])))
            ev = self.current_event()
            if ev:
                self.spawn(self.start_meeting(ev["title"], ev["agenda"], minutes, ev["invitees"], source="calendar", people=people,
                                                     organizer=ev.get("organizer") or ""))
            else:
                self.spawn(self.start_meeting("Meeting", minutes=minutes, people=people, source="setup"))
        elif key == "setup_cancel" and self.phase == "setup":
            self.phase = "idle"
        elif key == "paused":
            await self.set_paused(bool(value))
        elif key == "rating_skip" and self.phase == "rating":
            self._cancel_rating()
            await self.send({"type": "stop_audio"})
            self.phase = "idle"
            await self.send({"type": "mode", "mode": "idle"})
        elif key == "meeting_end":
            if self.phase == "meeting":
                self.spawn(self.end_meeting())
            else:
                await link.send(self._mode_msg() or {"type": "mode", "mode": "idle"})
        elif key == "knob_long":
            self.spawn(self.end_meeting() if self.phase == "meeting" else self.start_meeting("Ad-hoc meeting", minutes=30, source="adhoc"))
        elif key == "knob_tap" and self.phase == "meeting":
            self.spawn(self.add_action_item())
        elif key == "knob_double" and self.phase == "meeting":
            self.spawn(self.park_topic())
        elif key == "rating":
            await self.add_rating(int(value))
        elif key == "playback":
            link.info["playback"] = value
            self.speaking_until = time.time() + (20 if value == "start" else .35)
            self._reset_audio_topic()
        elif key in ("audio_ready", "audio_chunk", "audio_cached", "audio_error", "clip_done"):
            link._audio_replies.put_nowait((key, value))
            link.info["audio_event"] = {"event": key, "id": value, "at": time.time()}
        await self.broadcast()

    async def _warm_audio(self, link: DeviceLink) -> None:
        event = self.current_event()
        names = (event or {}).get("invitees", [])[:6]
        texts = warm_texts()
        texts += [f"{name}, score, please." for name in names]
        for text in texts:
            if self.device is not link or link.closed or self.phase != "idle":
                return
            pcm = await speak_pcm(text)
            if pcm:
                try:
                    await link.cache(pcm)
                except (TimeoutError, RuntimeError):
                    log.warning("audio pre-cache failed")
                    return
        link.info["audio_warmed"] = True
        log.info("demo voice cache ready on %s", link.id)

    async def on_device_audio(self, pcm: bytes) -> None:
        if self.phase != "meeting" or self.muted or (self.meeting and self.meeting.paused):
            return  # the box sends nothing then anyway; this is belt and braces
        if time.time() < self.speaking_until:
            return  # never transcribe the box's own voice
        if self._wav:
            self._wav.writeframes(pcm)
        if settings.gemini_key:
            if self._mood_audio_at and time.monotonic() - self._mood_audio_at > 1.5:
                self._mood_audio.clear()
                self._mood_epoch += 1
            self._mood_audio_at = time.monotonic()
            self._mood_audio.extend(pcm)
            del self._mood_audio[:-int(live_mood.WINDOW_S * BYTES_PER_S)]
            self._kick_mood()
        if self._audio_topic_enabled:
            now = time.monotonic()
            if self._topic_audio_at and now - self._topic_audio_at > 1.5:
                self._reset_audio_topic()
            self._topic_audio_at = now
            self._topic_audio.extend(pcm)
            del self._topic_audio[:-int(audio_topic.WINDOW_S * BYTES_PER_S)]
            self._topic_audio_bytes += len(pcm)
            self._kick_topic()
        if self.stt:
            # A Scribe reconnect can take 20 s. Keep it off the device receive loop,
            # with at most 2 s of queued audio, so Gemini still gets fresh microphone data.
            self._stt_pending.extend(pcm)
            del self._stt_pending[:-2 * BYTES_PER_S]
            if self._stt_sender is None or self._stt_sender.done():
                self._stt_sender = asyncio.create_task(self._send_stt())
                self._tasks.add(self._stt_sender)
                self._stt_sender.add_done_callback(self._tasks.discard)

    async def _send_stt(self) -> None:
        stt = self.stt
        while self._stt_pending and stt is self.stt:
            pcm = bytes(self._stt_pending)
            self._stt_pending.clear()
            try:
                await stt.send(pcm)
            except Exception as exc:
                log.warning("STT audio delivery failed: %s", type(exc).__name__)

    @property
    def _audio_topic_enabled(self) -> bool:
        return getattr(settings, "topic_provider", "text") == "gemini_audio"

    def _reset_audio_topic(self, *, keep_stt: bool = False) -> None:
        self._topic_audio.clear()
        self._topic_audio_at = 0.0
        self._topic_audio_bytes = self._topic_audio_checked = 0
        self._topic_audio_epoch += 1  # invalidate calls spanning mute, pause or playback
        self._mood_audio.clear()
        self._mood_audio_at = 0.0
        self._mood_epoch += 1
        if not keep_stt:
            self._stt_pending.clear()

    # ------------------------------------------------------------------ STT callbacks
    async def _on_segment(self, seg: Segment) -> None:
        if not self.meeting:
            return
        self.meeting.segments.append(seg)
        revised = any(spk.startswith("voice_") for spk in [*seg.talk, *(k for k, _ in seg.runs)])
        seg.assistant_query = (voice_questions.extract_wake(seg.text) is not None
                               or (not revised and (self._voice_partial_is_query
                                   or time.monotonic() < self._voice_armed_until)))
        if not revised:
            if self._voice_partial_timer:
                self._voice_partial_timer.cancel()
                self._voice_partial_timer = None
            if not self._voice_partial_answered:
                self._hear_voice(seg)
            self._voice_partial_is_query = self._voice_partial_answered = False
        if not seg.assistant_query:
            task = asyncio.create_task(self._score_line(self.meeting, seg))
            self._line_tasks.add(task)
            task.add_done_callback(self._line_tasks.discard)
        if time.time() - seg.t < 10:
            self._topic_text_at = time.monotonic()
        self._kick_topic()
        await self.broadcast()

    async def _score_line(self, m: Meeting, seg: Segment) -> None:
        """Is this one line on the agenda? For the per-person report: the live score reads a window
        of everyone's talk, so it can't say whose tangent it was."""
        latest = "\n".join(f"{m.display_name(spk)}: {text}" for spk, text in seg.runs if text != "[speech]")
        if not latest:
            return
        earlier = [s for s in m.segments if s.t <= seg.t and s is not seg][-4:]
        context = "\n".join(f"{m.display_name(spk)}: {text}" for s in earlier for spk, text in s.runs)
        try:
            async with self._line_slots:
                seg.on_topic, _ = await llm.topic_score(m.title, m.agenda, [x["text"] for x in m.parked], context, latest)
        except Exception:
            log.exception("line topic check failed")
            return
        await self.broadcast()

    async def _on_partial(self, text: str) -> None:
        if text.strip() and text != self.partial:
            self._topic_text_at = time.monotonic()
        changed = text != self.partial
        self.partial = text
        m = self.meeting
        if (text.strip() and m and self.phase == "meeting" and not m.paused and not self.muted
                and time.time() >= self.speaking_until and not self._voice_partial_answered
                and not (self._voice_task and not self._voice_task.done())):
            wake = voice_questions.extract_wake(text)
            if wake is not None or time.monotonic() < self._voice_armed_until or self._voice_partial_is_query:
                if not self._voice_partial_is_query:
                    self.voice_query = {"status": "listening", "question": "", "answer": "", "at": time.time()}
                    self.spawn(self.render(force=True))
                self._voice_partial_is_query = True
                self._hold_voice_question()
                if wake == "":
                    self._hear_voice(Segment(t=time.time(), text=text))
                elif changed:
                    if self._voice_partial_timer:
                        self._voice_partial_timer.cancel()
                    # Final commits normally win. A stable live question is the fallback
                    # when Scribe keeps the sentence open despite a pause in speech.
                    self._voice_partial_timer = asyncio.get_running_loop().call_later(
                        1.0, self._answer_stable_partial, text, self._voice_epoch)
        self._kick_topic()
        await self.broadcast()

    # ------------------------------------------------------------------ spoken questions
    def _hold_voice_question(self) -> None:
        self._cancel_messages()
        self._voice_guard_until = time.monotonic() + 10
        self._voice_topic_after = time.time()
        self._off_since = 0.0
        if self._off_nudge_timer:
            self._off_nudge_timer.cancel()
            self._off_nudge_timer = None
        if self._topic_nudge_task and not self._topic_nudge_task.done():
            self._topic_nudge_task.cancel()
        self._reset_audio_topic(keep_stt=True)

    def _answer_stable_partial(self, text: str, epoch: int) -> None:
        self._voice_partial_timer = None
        if self._voice_epoch != epoch or self.partial not in ("", text) or not self._voice_partial_is_query:
            return
        question = voice_questions.extract_wake(text)
        question = text if question is None else question
        if not voice_questions.complete_question(question):
            return
        self._hear_voice(Segment(t=time.time(), text=text))
        self._voice_partial_answered = self._voice_task is not None and not self._voice_task.done()

    def _voice_busy(self) -> bool:
        return (self._voice_task is not None and not self._voice_task.done()) or time.monotonic() < self._voice_armed_until

    def _cancel_voice(self) -> bool:
        self._cancel_messages()
        busy = self._voice_busy()
        self._voice_epoch += 1
        if self._voice_partial_timer:
            self._voice_partial_timer.cancel()
            self._voice_partial_timer = None
        self._voice_partial_is_query = self._voice_partial_answered = False
        self._voice_guard_until = 0.0
        self._voice_armed_until = 0.0
        if self._voice_task and not self._voice_task.done():
            self._voice_task.cancel()
        if busy:
            self.voice_query = {**self.voice_query, "status": "cancelled"}
            self.speaking_until = 0.0
            self._speaking_left = 0.0
        return busy

    def _expire_voice(self, epoch: int) -> None:
        if (epoch == self._voice_epoch and self.voice_query.get("status") == "listening"
                and time.monotonic() >= self._voice_armed_until):
            self._voice_armed_until = 0.0
            self.voice_query["status"] = "ready"
            self.spawn(self.broadcast())

    def _hear_voice(self, seg: Segment) -> None:
        m = self.meeting
        if (not m or self.phase != "meeting" or m.paused or self.muted
                or time.time() < self.speaking_until or not 0 <= time.time() - seg.t < 10
                or any(s.startswith("voice_") for s in [*seg.talk, *(spk for spk, _ in seg.runs)])):
            return
        if self._voice_task and not self._voice_task.done():
            return  # never queue answers behind an earlier spoken response
        now = time.monotonic()
        question = voice_questions.extract_wake(seg.text)
        if question is None:
            if now >= self._voice_armed_until:
                return
            question = seg.text.strip()
        self._hold_voice_question()
        if not question.strip(" .,!?:;"):
            self._voice_armed_until = now + 8
            self.voice_query = {"status": "listening", "question": "", "answer": "", "at": time.time()}
            asyncio.get_running_loop().call_later(8, self._expire_voice, self._voice_epoch)
            self.spawn(self.render(force=True))
            return
        self._voice_armed_until = 0.0
        question = question[:500].strip()
        key = re.sub(r"\W+", " ", question.lower()).strip()
        if key == self._voice_last[0] and now - self._voice_last[1] < 5:
            return
        self._voice_last = (key, now)
        self._voice_epoch += 1
        self.voice_query = {"status": "thinking", "question": question, "answer": "", "at": time.time()}
        self.spawn(self.render(force=True))
        self._voice_task = self.spawn(self._answer_voice(m, self.device, question, self._voice_epoch))

    def _voice_facts(self) -> dict:
        now = time.time()
        m = self.meeting if self.phase == "meeting" else None
        facts = {"now": now, "phase": self.phase,
                 "environment": {"temp_c": self.env.get("temp_c"), "rh": self.env.get("rh"),
                                 "age_s": max(0, now - self.env["t"]) if self.env.get("t") else None},
                 "meeting": None}
        if m:
            latest = m.drift[-1] if m.drift else {}
            mood = self._current_mood()
            facts["meeting"] = {
                "title": m.title, "agenda": m.agenda, "agenda_items": [item for item, _ in m.agenda_items()],
                "current_agenda": m.agenda_now(latest.get("agenda_item", "")),
                "remaining_s": m.remaining_s(now), "focus": round(m.focus * 100) if m.focus is not None else None,
                "status": latest.get("status"), "topic_reason": latest.get("reason"),
                "topic_age_s": max(0, now - self._focus_at) if self._focus_at else None,
                "mood": {"overall": mood.get("overall"), "summary": mood.get("summary"),
                         "age_s": max(0, now - mood["t1"]) if mood.get("t1") else None} if mood else None,
                "actions": [x["text"] for x in m.actions if x.get("text") and x["text"] != "…"],
                "parked": [x["text"] for x in m.parked if x.get("text")], "talk_share": m.talk_share(),
            }
        return facts

    async def _answer_voice(self, m: Meeting, device: DeviceLink | None, question: str, epoch: int) -> None:
        def current():
            return (epoch == self._voice_epoch and self.meeting is m and self.phase == "meeting"
                    and not m.paused and not self.muted and self.device is device
                    and device is not None and not device.closed)
        try:
            if not current():
                self.voice_query["status"] = "unavailable"
                return
            await self.broadcast()
            answer = await voice_questions.answer(question, self._voice_facts())
            if not current():
                return
            self.voice_query.update(answer=answer, status="preparing")
            await self.broadcast()
            pcm = await asyncio.wait_for(speak_pcm(answer), 8)
            if not current():
                return
            if not pcm:
                self.voice_query["status"] = "audio_unavailable"
                return
            self.voice_query["status"] = "speaking"
            await self.render(force=True)
            if not current():
                return
            if device.streams(pcm):
                self.speaking_until = time.time() + len(pcm) / BYTES_PER_S + 1.0
            self._reset_audio_topic()
            await device.play(pcm, stream_new=True)
            if current():
                self.voice_query["status"] = "answered"
                log.info("voice question answered in %.0f ms", (time.time() - self.voice_query["at"]) * 1000)
        except asyncio.CancelledError:
            raise
        except Exception:
            if epoch == self._voice_epoch:
                self.voice_query["status"] = "error"
            log.exception("voice question failed")
        finally:
            if epoch == self._voice_epoch:
                self._voice_guard_until = time.monotonic() + 1
                self._voice_topic_after = time.time()
            await self.broadcast()

    def _stt_context(self) -> dict:
        m = self.meeting
        return {"title": m.title, "agenda": m.agenda, "invitees": m.invitees} if m else {}

    def _current_mood(self) -> dict | None:
        m = self.meeting
        if (not m or self.phase != "meeting" or m.paused or self.muted
                or not self.device or self.device.closed):
            return None
        return self.live_mood if self.live_mood and time.time() < self.live_mood["expires_at"] else None

    def _kick_mood(self) -> None:
        m = self.meeting
        if (not settings.gemini_key or not m or self.phase != "meeting" or m.paused or self.muted
                or time.time() < self.speaking_until or self._voice_busy()
                or time.monotonic() < self._voice_guard_until):
            return
        if self._mood_task and not self._mood_task.done():
            return
        now = time.monotonic()
        if (now - self._mood_checked_at < live_mood.EVERY_S
                or now - self._mood_audio_at > 1.5
                or len(self._mood_audio) < live_mood.MIN_AUDIO_S * BYTES_PER_S):
            return
        self._mood_checked_at = now
        self._mood_task = self.spawn(self._check_mood(m, bytes(self._mood_audio), self._mood_epoch, time.time()))

    async def _check_mood(self, m: Meeting, pcm: bytes, epoch: int, captured_at: float) -> None:
        started = time.monotonic()
        try:
            result = await live_mood.score(llm._http(), pcm)
        except Exception as exc:
            if self.meeting is m and epoch == self._mood_epoch:
                self._mood_error = type(exc).__name__
                log.warning("live mood check failed: %s", self._mood_error)
            return
        if (self.meeting is not m or epoch != self._mood_epoch or self.phase != "meeting"
                or m.paused or self.muted or time.time() < self.speaking_until):
            return
        was_heated = bool(self.live_mood and self.live_mood.get("heated"))
        self.live_mood = {**result, "t0": captured_at - len(pcm) / BYTES_PER_S, "t1": captured_at,
                          "expires_at": captured_at + live_mood.STALE_S,
                          "latency_ms": round((time.monotonic() - started) * 1000), "source": "live_audio"}
        self._mood_error = None
        await self.render(force=True)
        await self.broadcast()
        if result.get("heated") and not was_heated:
            self.spawn(self.nudge("tone", line("tone"), "HEATED", RED))

    async def _on_mood(self, mood: dict, t0: float, t1: float) -> None:
        """Keep the chunk's historical mood and names; live audio owns current warnings."""
        m = self.meeting
        if not m:
            return
        names = mood.pop("names", {}) or {}
        allowed = {n.lower(): n for n in m.invitees}
        for spk, name in names.items():
            if name.lower() in allowed:
                m.speaker_names.setdefault(spk, allowed[name.lower()])
        m.moods.append({"t0": t0, "t1": t1, **mood})
        # Gemini's transcript of this window replaces Scribe's live one (if it failed, the live one stays).
        is_gemini = lambda s: any(k.startswith("voice_") for k in s.talk)
        # The meeting's last chunk covers everything to the end; live lines can lag a minute
        # behind after a reconnect, so then drop every live line from t0 on.
        end = float("inf") if self.phase != "meeting" else t1 + 2
        if any(is_gemini(s) and t0 - 2 <= s.t <= t1 + 2 for s in m.segments):
            m.segments = [s for s in m.segments
                          if is_gemini(s) or not (t0 - 2 <= s.t <= end)]
            m.segments.sort(key=lambda s: s.t)
        log.info("mood: %s tension=%s aggression=%s shouting=%s", mood.get("overall"), mood.get("tension"),
                 mood.get("aggression"), mood.get("shouting"))
        await self.render(force=True)
        await self.broadcast()

    async def _on_merge(self, src: str, dst: str) -> None:
        if self.meeting and src != dst:
            self.meeting.merge_speakers(src, dst)
            await self.broadcast()

    async def _infer_names(self, m: Meeting) -> None:
        m.refresh_speaker_names()
        turns = [{"speaker_id": m.resolve(spk), "text": text}
                 for seg in m.segments for spk, text in seg.runs if "?" not in spk][-40:]
        fingerprint = json.dumps([m.id, turns], ensure_ascii=False)
        if not turns or fingerprint == self._names_fingerprint:
            return
        self._names_fingerprint = fingerprint
        known = {spk: m.assigned_name(spk) for spk in m.speaker_ids() if m.assigned_name(spk) or spk in m.speaker_names}
        if all(t["speaker_id"] in known for t in turns):
            return
        names = await speaker_names.infer_context(turns, m.invitees, known)
        if self.meeting is not m or self.phase not in ("meeting", "rating"):
            return
        for spk, name in names.items():
            spk = m.resolve(spk)
            if spk not in m.speaker_names and not m.assigned_name(spk):
                m.context_names[spk] = name
        await self.broadcast()

    def _kick_names(self) -> None:
        if not self.meeting or time.monotonic() - self._names_checked_at < 10:
            return
        if self._names_task and not self._names_task.done():
            return
        self._names_checked_at = time.monotonic()
        self._names_task = asyncio.create_task(self._infer_names(self.meeting))
        self._tasks.add(self._names_task)
        self._names_task.add_done_callback(self._tasks.discard)

    # ------------------------------------------------------------------ meeting lifecycle
    def _corrected_env(self) -> dict:
        """Room temperature and RH from the sensor's, which the board warms.

        The air at the sensor holds the same water vapour as the room, so RH scales
        by the ratio of saturation pressures (Magnus) at the two temperatures.
        """
        t, rh, chip = self.env_raw.get("temp_c"), self.env_raw.get("rh"), self.env_raw.get("chip_c")
        off = settings.temp_offset_c
        if settings.temp_k and isinstance(t, (int, float)) and isinstance(chip, (int, float)):
            # The board warms the sensor roughly in proportion to how much hotter the
            # ESP32 die is than the sensor, so the correction follows WiFi and load.
            off = min(15.0, max(0.0, settings.temp_k * (chip - t)))
        out = {}
        if isinstance(t, (int, float)):
            out["temp_c"] = round(t - off, 1)
        if isinstance(rh, (int, float)):
            out["rh"] = rh
            if isinstance(t, (int, float)) and off > 0:
                es = lambda c: 6.112 * math.exp(17.62 * c / (243.12 + c))
                out["rh"] = round(min(100.0, rh * es(t) / es(t - off)), 1)
        return out

    def current_event(self, now: float | None = None) -> dict | None:
        """The calendar event this room is in now, or the one starting within 10 min."""
        now = now or time.time()
        return next((e for e in self.calendar if e["start"] - EVENT_EARLY_S <= now < e["end"]), None)

    def _setup(self, **values) -> None:
        if self.phase != "setup":
            self.setup = {"people": 2, "minutes": 30}
            ev = self.current_event()
            if ev:
                # Tell the box which meeting this is, and default the length to the time
                # left until the event's end, on the knob's 5-minute grid.
                left = (ev["end"] - max(time.time(), ev["start"])) / 60
                minutes = max(LENGTH_MIN, min(LENGTH_MAX, LENGTH_STEP * round(left / LENGTH_STEP)))
                self.setup.update(minutes=minutes, title=ev["title"])
                self.spawn(self.send({"type": "setup", "title": ev["title"], "minutes": minutes}))
        self.phase = "setup"
        self.setup.update(values, at=time.time())

    def _mode_msg(self) -> dict | None:
        """The mode the box should be in. None in setup, which the box runs itself."""
        if self.phase == "meeting" and self.meeting:
            msg = {"type": "mode", "mode": "paused" if self.meeting.paused else "meeting"}
            if self.meeting.headcount() >= 1:
                msg["people"] = self.meeting.headcount()
            return msg
        if self.phase == "rating":
            return {"type": "mode", "mode": "rating"}
        if self.phase == "setup":
            return None
        return {"type": "mode", "mode": "idle"}

    async def set_paused(self, paused: bool) -> None:
        """Pause or resume: the clock, nudges and speech hold; the box stops the mic itself."""
        m = self.meeting
        if not m or self.phase != "meeting" or m.paused == paused:
            return
        now = time.time()
        self._reset_audio_topic()
        if paused:
            if self._cancel_voice():
                await self.send({"type": "stop_audio"})
            m.pause(now)
            self._speaking_left = max(0.0, self.speaking_until - now)
            if self.stt:
                self.spawn(self._flush_stt(self.stt))
        else:
            took = m.resume(now)
            if self._speaking_left:
                self.speaking_until = now + self._speaking_left
            self._speaking_left = 0.0
            self._last_drift_at += took  # don't run a drift check the moment talk resumes
        if self.device:
            self.device.paused = paused
        log.info("meeting %s", "paused" if paused else "resumed")
        await self.render(force=True)

    async def _flush_stt(self, stt) -> None:
        try:
            await asyncio.wait_for(stt.flush(), 1)
        except Exception as exc:
            log.warning("background STT flush: %s", type(exc).__name__)

    async def start_meeting(self, title: str, agenda: str = "", minutes: float = 30, invitees=None, source="manual", started_at=None, people: int = 0,
                            organizer: str = "") -> Meeting:
        if self.phase == "meeting":
            await self.end_meeting()
        if self._rules_task and not self._rules_task.done():
            self._rules_task.cancel()
        self._cancel_rating()
        self._cancel_voice()
        self._voice_last = ("", 0.0)
        self._voice_topic_after = 0.0
        self.live_mood = None
        self._mood_checked_at = 0.0
        self._mood_error = None
        self.voice_query = {"status": "ready", "question": "", "answer": ""}
        self.meeting = Meeting(title=title or "Meeting", agenda=agenda, minutes=minutes, invitees=invitees or [], source=source, people=people,
                               organizer=organizer)
        if started_at:
            self.meeting.started_at = started_at  # calendar meetings count down to their real end
        self.phase = "meeting"
        self.partial = ""
        self._fired.clear()
        self._last_drift_at = time.time()
        self._last_topic_text = ""
        self._topic_text_at = 0.0
        self._focus_at = 0.0
        self._topic_latency_ms = None
        self._topic_source = None
        self._topic_error = None
        self._reset_audio_topic()
        self._off_since = 0.0
        if self._off_nudge_timer:
            self._off_nudge_timer.cancel()
            self._off_nudge_timer = None
        self.stt = make_stt(self._on_segment, self._on_partial, self._on_merge, self._on_mood, self._stt_context)
        if settings.debug_wav:
            path = settings.data_dir / "debug" / f"{self.meeting.id}.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            self._wav = wave.open(str(path), "wb")
            self._wav.setnchannels(1)
            self._wav.setsampwidth(2)
            self._wav.setframerate(16000)
        if self.device:
            self.device.paused = False
        log.info("meeting started: %s (%s min, %s people, %s)", self.meeting.title, minutes, people or "?", source)
        await self.send(self._mode_msg())
        await self.send({"type": "toast", "text": "STARTED", "color": GREEN, "ms": 1500})
        await self.render(force=True)
        return self.meeting

    async def end_meeting(self) -> None:
        m = self.meeting
        if not m or self.phase != "meeting":
            return
        self._cancel_voice()
        if self._rules_task and not self._rules_task.done():
            self._rules_task.cancel()
        if self._off_nudge_timer:
            self._off_nudge_timer.cancel()
            self._off_nudge_timer = None
        m.resume()  # ending while paused closes the pause
        if self.device:
            self.device.paused = False
        m.ended_at = time.time()
        self.phase = "rating"
        self._rating_busy = True
        if self._stt_sender and not self._stt_sender.done():
            self._stt_sender.cancel()
        self._reset_audio_topic()
        await self.send({"type": "stop_audio"})
        self.speaking_until = 0
        self.rating_until = time.time() + settings.rating_window_s
        # Straight to rating, so the keys show SKIP (not START) while the wrap-up is written.
        await self.send({"type": "mode", "mode": "rating"})
        self._rating_busy = True
        await self.send({"type": "rating", "prompt": "ONE MOMENT"})
        self._rating_task = asyncio.create_task(self._prepare_ratings(m))
        self._tasks.add(self._rating_task)
        self._rating_task.add_done_callback(self._tasks.discard)
        await self.render(force=True)
        if self.stt:
            await self.stt.flush()
            await asyncio.sleep(1.5)  # let the last committed segment arrive
            await self.stt.close()
            self.stt = None
        if self._wav:
            self._wav.close()
            self._wav = None
        m.wrap = await llm.wrap_up(m.title, m.agenda, m.transcript(), m.stats_text())
        if self._line_tasks:  # the last lines' scores belong in the saved report
            await asyncio.wait(list(self._line_tasks), timeout=10)
        self._save(m)
        log.info("meeting ended: %s, email=%s", m.title, (m.wrap or {}).get("should_have_been_email"))
        # The verdict remains on screen; the rating task speaks each person's prompt.
        if self.meeting is m and self.phase == "rating" and not self._rating_busy:
            await self.send(self._rating_msg(m))
        await self.render(force=True)
        await self.broadcast()

    async def add_action_item(self) -> None:
        m = self.meeting
        entry = {"t": time.time(), "text": "…", "source": "button"}
        m.actions.append(entry)
        await self.broadcast()
        entry["text"] = await llm.summarize_action(m.transcript(since=time.time() - 30))
        await self.broadcast()

    async def park_topic(self) -> None:
        m = self.meeting
        entry = {"t": time.time(), "text": "…"}
        m.parked.append(entry)
        await self.broadcast()
        entry["text"] = await llm.summarize_parked(m.transcript(since=time.time() - 60))
        await self.broadcast()

    @staticmethod
    def _raters(m: Meeting) -> int:
        """One rating per person in the room: the headcount (entered on the box, or more voices heard)."""
        return len(m.rating_people) or max(1, m.headcount())

    def _rating_msg(self, m: Meeting) -> dict:
        n = self._raters(m)
        if len(m.ratings) < len(m.rating_people):
            return {"type": "rating", "prompt": f"{m.rating_people[len(m.ratings)]}, SCORE"}
        return {"type": "rating", "prompt": f"RATE {len(m.ratings) + 1}/{n}" if n > 1 else "RATE IT"}

    def _cancel_rating(self) -> None:
        if self._rating_task and not self._rating_task.done():
            self._rating_task.cancel()
        self._rating_busy = False

    async def _prepare_ratings(self, m: Meeting) -> None:
        # Quit must acknowledge immediately. Use names learned during the meeting;
        # never hold the controls while another name-inference request finishes.
        if self.meeting is not m or self.phase != "rating":
            return
        m.refresh_speaker_names()
        names = list(dict.fromkeys(m.assigned_name(spk) for spk in m.speaker_ids() if m.assigned_name(spk)))
        count = max(len(names), m.headcount(), 1)
        m.rating_people = names + [f"Participant {i + 1}" for i in range(len(names), count)]
        await self._rating_turn(m)

    async def _rating_say(self, text: str, m: Meeting) -> None:
        if self.muted:
            return
        pcm = await speak_pcm(text)
        device = self.device
        if self.meeting is m and self.phase == "rating" and not self.muted and pcm and device and not device.closed:
            await device.play(pcm)
            if not device.info.get("cached_audio"):
                await asyncio.sleep(0.7)

    async def _rating_turn(self, m: Meeting, submitted: bool = False) -> None:
        try:
            if self.meeting is not m or self.phase != "rating":
                return
            if submitted:
                await self.send({"type": "toast", "text": "Submitted", "color": GREEN, "ms": 1500})
                await self._rating_say("Submitted.", m)
            if self.meeting is not m or self.phase != "rating":
                return
            if len(m.ratings) >= self._raters(m):
                self.phase = "idle"
                await self.send({"type": "mode", "mode": "idle"})
                await self.render(force=True)
            else:
                await self.send(self._rating_msg(m))
                await self._rating_say(f"{m.rating_people[len(m.ratings)]}, score, please.", m)
                self.rating_until = time.time() + settings.rating_window_s
        finally:
            if self.meeting is m:
                self._rating_busy = False
                await self.broadcast()

    async def add_rating(self, value: int) -> bool:
        m = self.meeting
        if not m or self.phase != "rating" or self._rating_busy or not 1 <= value <= 5:
            return False
        self._rating_busy = True
        if not m.rating_people:
            m.rating_people = [f"Participant {i + 1}" for i in range(self._raters(m))]
        m.named_ratings.append({"name": m.rating_people[len(m.ratings)], "score": value})
        m.ratings.append(value)
        self._save(m)
        self._rating_task = asyncio.create_task(self._rating_turn(m, submitted=True))
        self._tasks.add(self._rating_task)
        self._rating_task.add_done_callback(self._tasks.discard)
        await self.broadcast()
        return True

    # ------------------------------------------------------------------ nudges
    def _cancel_messages(self) -> None:
        for _, task in self._messages.values():
            if not task.done():
                task.cancel()
        self._messages.clear()

    def _message_facts(self, **fields) -> Facts:
        m = self.meeting
        return Facts(agenda_item=m.agenda_now() if m else "",
                     names=tuple([*m.invitees, *m.speaker_names.values()]) if m else (), **fields)

    def _prepare_message(self, kind: str, facts: Facts) -> None:
        m = self.meeting
        if (not m or self.phase != "meeting" or m.paused or self.muted
                or self._voice_busy() or time.monotonic() < self._voice_guard_until):
            return
        old = self._messages.get(kind)
        if old and old[0] == facts:
            return
        if old and not old[1].done():
            old[1].cancel()
        recent = tuple(n["text"] for n in m.nudges[-8:])
        self._messages[kind] = (facts, self.spawn(prepare_spoken(kind, facts, recent)))

    def _message(self, kind: str, **fields) -> str:
        """Consume prepared audio without adding a wait to the warning deadline."""
        fallback = line(kind, **fields)
        old = self._messages.pop(kind, None)
        if old is None:
            return fallback
        facts, task = old
        text = ready_text(task, fallback) if facts == self._message_facts(**fields) else fallback
        if not task.done():
            task.cancel()
        return text

    def _prepare_messages(self, remaining: float, warning: float) -> None:
        facts = self._message_facts()
        for kind in ("drift", "back_on_topic", "participation"):
            self._prepare_message(kind, facts)
        if "time_warning" not in self._fired and 0 < remaining <= warning + 5:
            n = round(remaining / 60)
            if n >= 2:
                self._prepare_message("time_minutes", self._message_facts(n=n))
            elif n == 1:
                self._prepare_message("time_one", facts)
            else:
                self._prepare_message("time_seconds", self._message_facts(s=max(5, 5 * round(remaining / 5))))
        if "time_up" not in self._fired and remaining <= 5:
            self._prepare_message("time_up", facts)

    async def nudge(self, kind: str, text: str, headline: str, color: str = AMBER, essential: bool = False) -> bool:
        """Speak one short line. `essential` (time warnings, praise after a drift nudge) skips the per-meeting budget."""
        m = self.meeting
        now = time.time()
        if not m or self.phase != "meeting" or m.paused or self._voice_busy() or time.monotonic() < self._voice_guard_until:
            return False  # held: the rules run again after resume
        demo_drift = settings.demo and kind == "drift"
        budgeted = [n for n in m.nudges if n["kind"] not in ("time", "praise")]
        if not essential and not demo_drift:
            if len(budgeted) >= settings.max_nudges:
                return False
            if m.nudges and now - m.nudges[-1]["t"] < settings.gap(settings.nudge_gap_s):
                return False
        if now < self.speaking_until and not demo_drift:
            return False
        if demo_drift and now < self.speaking_until:
            await self.send({"type": "stop_audio"})
        entry = {"t": now, "kind": kind, "text": text, "spoken": not self.muted}
        m.nudges.append(entry)
        log.info("nudge %s: %s", kind, text)
        await self.send({"type": "toast", "text": headline, "color": color, "ms": 4000})
        await self.send({"type": "grid", "mode": "pulse", "color": color})
        if self.muted:
            return True  # muted rooms get the light and the screen, no voice
        # No RTTTL chime first: the box's tone task and its speech playback write the same
        # I2S port, and the box dropped its link (or rebooted) right at the chime (14 Nov).
        if settings.chime:
            await self.send({"type": "tone", "rtttl": CHIME})
        pcm = await speak_pcm(text)
        if (self.meeting is not m or self.phase != "meeting" or m.paused or self.muted or self._voice_busy()
                or time.monotonic() < self._voice_guard_until):
            entry["spoken"] = False
            return False
        device = self.device  # it can drop while TTS runs
        if pcm and device and not device.closed:
            if settings.chime:
                await asyncio.sleep(0.5)
                if (self.meeting is not m or self.phase != "meeting" or m.paused or self.muted
                        or self.device is not device or device.closed or self._voice_busy()
                        or time.monotonic() < self._voice_guard_until):
                    entry["spoken"] = False
                    return False
            if device.streams(pcm):
                self.speaking_until = time.time() + len(pcm) / BYTES_PER_S + 1.0
            self._reset_audio_topic()
            self.spawn(device.play(pcm, stream_new=True))
        else:
            entry["spoken"] = False
            log.info("nudge %s not spoken: %s", kind, "box offline" if pcm else "no audio")
        self._sent_ui.pop("grid", None)
        return True

    async def say(self, text: str) -> None:
        """Dashboard test button: speak without touching meeting state."""
        pcm = await speak_pcm(text)
        if pcm and self.device:
            if not self.device.info.get("cached_audio"):
                self.speaking_until = time.time() + len(pcm) / BYTES_PER_S + 1.0
            self._reset_audio_topic()
            await self.device.play(pcm)

    def _time_warning_s(self) -> float:
        return min(300.0, self.meeting.minutes * 60 * 0.25)

    async def _check_rules(self) -> None:
        if self._voice_busy():
            self._kick_topic()
            return
        m, now = self.meeting, time.time()
        rem = m.remaining_s(now)
        warn = self._time_warning_s()
        self._prepare_messages(rem, warn)
        if 0 < rem <= warn and "time_warning" not in self._fired:
            self._fired.add("time_warning")
            n = round(rem / 60)
            spoken = (self._message("time_minutes", n=n) if n >= 2 else self._message("time_one") if n == 1
                      else self._message("time_seconds", s=max(5, 5 * round(rem / 5))))
            await self.nudge("time", spoken, "TIME SOON", AMBER, essential=True)
        elif rem <= 0 and "time_up" not in self._fired:
            self._fired.add("time_up")
            await self.nudge("time", self._message("time_up"), "TIME", RED, essential=True)

        share = m.talk_share()
        talked = sum(m.talk_seconds().values())
        if (
            "participation" not in self._fired
            and m.elapsed_s(now) > m.minutes * 60 * 0.4
            and talked > settings.gap(120)
            and share
            and max(share.values()) > 0.7
            and (len(share) >= 2 or m.headcount() >= 2)
        ):
            if await self.nudge("participation", self._message("participation"), "OTHERS?", AMBER):
                self._fired.add("participation")

        start_temp = m.env[0].get("temp_c") if m.env else None
        temp = self.env.get("temp_c")
        stuffy = start_temp is not None and temp is not None and temp - start_temp >= 2.0
        if stuffy and "air" not in self._fired:
            if await self.nudge("air", line("air"), "AIR", AMBER):
                self._fired.add("air")

        self._kick_topic()

    # ------------------------------------------------------------------ on topic?
    def _kick_topic(self) -> None:
        """Schedule raw audio every 3 s, or changed live text in legacy text mode.

        A timer handles the last update in a burst, even if no further STT event arrives.
        Keep only the newest input while a call runs; never queue old transcript checks.
        """
        m, now = self.meeting, time.time()
        if self._voice_busy() or time.monotonic() < self._voice_guard_until:
            return
        if not m or self.phase != "meeting" or m.paused or self.muted or now < self.speaking_until or (self._drift_task and not self._drift_task.done()):
            return
        if self._audio_topic_enabled:
            if (len(self._topic_audio) < audio_topic.MIN_AUDIO_S * BYTES_PER_S
                    or self._topic_audio_bytes == self._topic_audio_checked
                    or time.monotonic() - self._topic_audio_at > 1.5):
                return
            wait = self._last_drift_at + audio_topic.EVERY_S - now
            if wait > 0:
                if self._topic_wakeup is None:
                    self._topic_wakeup = asyncio.get_running_loop().call_later(wait, self._wake_topic)
                return
            self._last_drift_at = now
            self._topic_audio_checked = self._topic_audio_bytes
            self._drift_task = asyncio.create_task(self._audio_topic_check(bytes(self._topic_audio), self._topic_audio_epoch))
            self._tasks.add(self._drift_task)
            self._drift_task.add_done_callback(self._topic_finished)
            return
        _, latest = self._talk_tail()
        # Ignore speaker-label enrichment and changes in segment boundaries.
        text = " ".join(" ".join(row.partition(": ")[2] for row in latest.splitlines()).split())
        if not text or text == self._last_topic_text:
            return
        wait = self._last_drift_at + min(max(settings.drift_every_s, 0.1), 3.0) - now
        if wait > 0:
            if self._topic_wakeup is None:
                self._topic_wakeup = asyncio.get_running_loop().call_later(wait, self._wake_topic)
            return
        self._last_drift_at = now
        self._last_topic_text = text
        self._drift_task = asyncio.create_task(self._topic_check())
        self._tasks.add(self._drift_task)
        self._drift_task.add_done_callback(self._topic_finished)

    def _wake_topic(self) -> None:
        self._topic_wakeup = None
        self._kick_topic()

    def _topic_finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        if task.exception():
            log.error("topic check failed", exc_info=task.exception())
        self._kick_topic()

    def _talk_tail(self) -> tuple[str, str]:
        """(context, latest): the last LATEST_WORDS words said, live partial included, and up to
        CONTEXT_WORDS before them. Counted in words because Scribe may hold a fast exchange for
        15 s before committing it, and a committed segment's time is when it was committed."""
        m = self.meeting
        since = max(time.time() - CONTEXT_S, self._voice_topic_after)
        runs = [(m.display_name(spk), text.split()) for seg in m.segments
                if seg.t >= since and not seg.assistant_query
                and voice_questions.extract_wake(seg.text) is None for spk, text in seg.runs]
        if self.partial.strip() and not self._voice_partial_is_query and voice_questions.extract_wake(self.partial) is None:
            runs.append(("(speaking now)", self.partial.split()))

        def take(n: int) -> str:
            out = []
            while runs and n > 0:
                name, words = runs.pop()
                k = min(n, len(words))
                out.insert(0, f"{name}: {' '.join(words[-k:])}")
                if k < len(words):
                    runs.append((name, words[:-k]))
                n -= k
            return "\n".join(out)

        latest = take(LATEST_WORDS)
        return take(CONTEXT_WORDS), latest

    async def _topic_check(self) -> None:
        m = self.meeting
        context, latest = self._talk_tail()
        started = time.monotonic()
        voice_at = self._voice_topic_after
        p, source = await llm.topic_score(m.title, m.agenda, [x["text"] for x in m.parked], context, latest)
        if voice_at == self._voice_topic_after:
            await self._apply_topic(m, p, source, started, context, latest)

    async def _audio_topic_check(self, pcm: bytes, epoch: int) -> None:
        m = self.meeting
        started = time.monotonic()
        context, latest = self._talk_tail()
        if time.monotonic() - self._topic_text_at > 10:
            context, latest = "", ""
        try:
            result = await audio_topic.score(llm._http(), pcm, m.title, m.agenda, [x["text"] for x in m.parked])
            if epoch != self._topic_audio_epoch or self.meeting is not m:
                return
            self._topic_error = None
            if result.speech < 0.5:
                return  # silence/noise is not evidence of going off topic
            p, source = result.on_topic, "gemini_audio"
        except Exception as exc:
            if epoch != self._topic_audio_epoch or self.meeting is not m:
                return
            self._topic_error = type(exc).__name__
            log.warning("Gemini audio topic check failed: %s", self._topic_error)
            # Only fall back to new, recent text; never re-score a frozen transcript.
            text = " ".join(latest.split())
            if not text or text == self._last_topic_text:
                return
            self._last_topic_text = text
            p, fallback = await llm.topic_score(m.title, m.agenda, [x["text"] for x in m.parked], context, latest)
            source = f"{fallback}_fallback"
        if epoch != self._topic_audio_epoch:
            return
        await self._apply_topic(m, p, source, started, context, latest, audio_topic.SMOOTHING_S)

    async def _apply_topic(self, m: Meeting, p: float, source: str, started: float,
                           context: str, latest: str, tau: float = FOCUS_TAU_S) -> None:
        if (self.meeting is not m or self.phase != "meeting" or m.paused or self.muted
                or self._voice_busy() or time.monotonic() < self._voice_guard_until):
            return
        self._topic_latency_ms = round((time.monotonic() - started) * 1000)
        self._topic_source = source
        now = time.time()
        if m.focus is None:
            m.focus = p
        else:
            dt = now - self._focus_at
            m.focus_s += m.focus * min(dt, 30)  # a long silence counts for 30 s at most
            m.focus_span_s += min(dt, 30)
            m.focus = p if settings.demo else m.focus + (p - m.focus) * (1 - math.exp(-dt / tau))
        self._focus_at = now
        status = "on_topic" if m.focus >= ON_TRACK_AT else "drifting" if m.focus >= OFF_TOPIC_BELOW else "off_topic"
        last = m.drift[-1] if m.drift else None
        changed = not last or last["status"] != status
        if changed or now - last["t"] >= DRIFT_SAMPLE_S:
            entry = {"t": now, "status": status, "score": round(m.focus * 100), "p": round(p, 2), "by": source,
                     "topic": "" if changed else last.get("topic", ""), "reason": "" if changed else last.get("reason", "")}
            m.drift.append(entry)
            if changed:
                log.info("topic: %s (score %d, p %.2f by %s)", status, entry["score"], p, source)
                self._explain_task = self.spawn(self._explain(m, entry, context, latest)) if latest.strip() else None
        was_off = bool(self._off_since)
        self._off_since = (self._off_since or now) if status == "off_topic" else 0.0
        if status != "off_topic" and self._off_nudge_timer:
            self._off_nudge_timer.cancel()
            self._off_nudge_timer = None
        elif status == "off_topic" and not was_off and not settings.demo:
            # Do not wait for the next transcript/classifier event to speak.
            self._off_nudge_timer = asyncio.get_running_loop().call_later(OFF_NUDGE_S, self._wake_off_nudge, m)
        # Visual feedback and subsequent checks never wait for speech synthesis.
        await self.render()
        await self.broadcast()
        if self._topic_nudge_task is None or self._topic_nudge_task.done():
            self._topic_nudge_task = asyncio.create_task(self._topic_nudges(m, status))
            self._tasks.add(self._topic_nudge_task)
            self._topic_nudge_task.add_done_callback(self._tasks.discard)

    def _wake_off_nudge(self, m: Meeting) -> None:
        self._off_nudge_timer = None
        if self.meeting is m and self.phase == "meeting" and not m.paused and self._off_since:
            self.spawn(self._topic_nudges(m, "off_topic"))

    async def _topic_nudges(self, m: Meeting, status: str) -> None:
        if (self.meeting is not m or self.phase != "meeting" or m.paused
                or self._voice_busy() or time.monotonic() < self._voice_guard_until):
            return
        now = time.time()
        if status == "on_topic" and "drift" in self._fired:
            self._fired.discard("drift")  # back on track: the next drift may be nudged again
            await self.nudge("praise", self._message("back_on_topic"), "ON TRACK", GREEN, essential=True)
        if self._off_since and now - self._off_since >= (0 if settings.demo else OFF_NUDGE_S) and "drift" not in self._fired:
            # The deadline and a classifier result may arrive together.
            self._fired.add("drift")
            try:
                text = await self._drift_line(m)
                if not self._off_since or self.meeting is not m:
                    self._fired.discard("drift")  # back on topic while the line was rendered
                elif not await self.nudge("drift", text, "OFF TOPIC", RED):
                    self._fired.discard("drift")
            except BaseException:
                self._fired.discard("drift")
                raise

    async def _explain(self, m: Meeting, entry: dict, context: str, latest: str) -> dict:
        """Name what the room is on about, for the dashboard and the drift nudge. The score never waits for this."""
        out = await llm.check_drift(m.title, m.agenda, [p["text"] for p in m.parked], context, latest)
        entry["topic"], entry["reason"] = out.get("topic", ""), out.get("reason", "")
        await self.broadcast()
        return out

    async def _drift_line(self, m: Meeting) -> str:
        """The drift nudge naming the tangent and the agenda item that's up, rendered live.
        The scripted line when the label or its audio isn't ready in time, or fails slot()."""
        task = self._explain_task
        if not settings.named_drift or task is None:
            return self._message("drift")
        await asyncio.wait({task}, timeout=LABEL_WAIT_S)
        if not task.done() or task.cancelled() or task.exception():
            log.info("named drift: no tangent label within %.1f s", LABEL_WAIT_S)
            return self._message("drift")
        out = task.result() or {}
        names = [*m.invitees, *m.speaker_names.values()]
        banned = {w.lower() for name in names for w in re.findall(r"\w{3,}", name)}
        tangent = slot(out.get("tangent", ""), 3, banned)
        if not tangent:
            return self._message("drift")
        text = named_drift(tangent, slot(m.agenda_now(out.get("agenda_item", "")), 6, banned))
        try:
            pcm = await asyncio.wait_for(speak_pcm(text), NAMED_TTS_WAIT_S)  # cached: nudge() reads it back
        except TimeoutError:
            pcm = None
        if not pcm:
            log.info("named drift: no audio within %.1f s for %r", NAMED_TTS_WAIT_S, text)
            return self._message("drift")
        return text

    # ------------------------------------------------------------------ rendering
    async def send(self, msg: dict) -> None:
        if self.device:
            await self.device.send(msg)

    async def _send_once(self, slot: str, msg: dict, force: bool) -> None:
        """Only resend a ui/grid message when it changed."""
        blob = json.dumps(msg, sort_keys=True)
        if force or self._sent_ui.get(slot) != blob:
            self._sent_ui[slot] = blob
            await self.send(msg)

    def _screen(self) -> tuple[dict, dict]:
        now = time.time()
        if self.phase == "meeting" and self.meeting.paused:
            m = self.meeting
            mins, secs = divmod(int(abs(m.remaining_s(now))), 60)
            line = f"{mins}:{secs:02d} left" if m.remaining_s(now) >= 0 else f"+{mins}:{secs:02d} over"
            ui = {"type": "ui", "title": "PAUSED", "line": line, "color": AMBER, "remaining_s": int(m.remaining_s(now))}
            return ui, {"type": "grid", "mode": "solid", "color": AMBER}
        if self.phase == "meeting":
            m = self.meeting
            rem = m.remaining_s(now)
            status = m.drift[-1]["status"] if m.drift else "on_topic"
            title, color = {"on_topic": ("ON TRACK", GREEN), "drifting": ("DRIFTING", AMBER), "off_topic": ("OFF TOPIC", RED)}[status]
            last = self._current_mood()
            if last and last.get("heated"):
                title, color = "HEATED", RED
            mins, secs = divmod(int(abs(rem)), 60)
            line = f"{mins}:{secs:02d} left" if rem >= 0 else f"+{mins}:{secs:02d} over"
            if rem < 0:
                title, color = "TIME", RED
                grid = {"type": "grid", "mode": "pulse" if -rem > settings.gap(300) else "solid", "color": RED}
            else:
                grid = {"type": "grid", "mode": "bar", "color": color, "value": round(max(0.0, rem) / (m.minutes * 60), 2)}
            answering = self._voice_busy() or time.monotonic() < self._voice_guard_until
            if answering:
                stage = self.voice_query.get("status")
                label = {"listening": "LISTENING", "thinking": "THINKING", "preparing": "THINKING",
                         "speaking": "ANSWERING", "answered": "DONE",
                         "error": "TRY AGAIN", "audio_unavailable": "TRY AGAIN"}.get(stage, "LISTENING")
                dots = "." * (1 + int(now) % 3) if label in ("LISTENING", "THINKING", "ANSWERING") else ""
                title, color = label + dots, BLUE
                grid = {"type": "grid", "mode": "pulse", "color": BLUE}
            # remaining_s lets the box keep counting down by itself if the link drops.
            ui = {"type": "ui", "title": title, "line": line, "color": color, "remaining_s": int(rem)}
            score = m.score(now)
            if score is not None and not answering:
                ui["score"] = score  # overall meeting quality; topic status above stays responsive
            return ui, grid
        if self.phase == "rating":
            wrap = self.meeting.wrap if self.meeting else None
            if wrap is None:
                return {"type": "ui", "title": "WRAPPING", "line": "thinking about it…", "color": PURPLE}, {"type": "grid", "mode": "pulse", "color": PURPLE}
            if wrap.get("should_have_been_email"):
                title, color = "EMAIL?", AMBER
            else:
                title, color = "WRAPPED", PURPLE
            score = self.meeting.score() if self.meeting else None
            line = "turn + press to rate" + (f" · {score}/100" if score is not None else "")
            return {"type": "ui", "title": title, "line": line, "color": color}, {"type": "grid", "mode": "solid", "color": PURPLE}
        if self.phase == "setup":
            n = self.setup["people"]
            line = f"{n} {'person' if n == 1 else 'people'} · {self.setup['minutes']} min"
            return {"type": "ui", "title": "SETUP", "line": line, "color": ACCENT}, {"type": "grid", "mode": "off"}
        temp = self.env.get("temp_c")
        ev = self.current_event(now) or next((e for e in self.calendar if e["start"] > now), None)
        line = f"{ev['title']} {time.strftime('%H:%M', time.localtime(ev['start']))}" if ev else "room free"
        line += f" · {temp:.1f}°C" if isinstance(temp, (int, float)) else ""
        return {"type": "ui", "title": "MEEBO", "line": line, "color": ACCENT}, {"type": "grid", "mode": "off"}

    async def render(self, force: bool = False) -> None:
        if not self.device:
            return
        ui, grid = self._screen()
        await self._send_once("ui", ui, force)
        if time.time() >= self.speaking_until:  # don't stomp on the nudge pulse while talking
            await self._send_once("grid", grid, force)

    # ------------------------------------------------------------------ dashboard
    def state(self) -> dict:
        m = self.meeting
        return {
            "phase": self.phase,
            "device": (self.device.info | {"connected": not self.device.closed}) if self.device else {"connected": False},
            "muted": self.muted,
            "paused": bool(m and self.phase == "meeting" and m.paused),
            "setup": {k: v for k, v in self.setup.items() if k != "at"} if self.phase == "setup" else None,
            "level": self.last_level,
            "env": self.env,
            "partial": self.partial,
            "voice_query": dict(self.voice_query),
            "stt": getattr(self.stt, "status", "idle"),
            "topic_feedback": {"checked_at": self._focus_at or None,
                               "latency_ms": self._topic_latency_ms, "source": self._topic_source,
                               "provider": getattr(settings, "topic_provider", "text"),
                               "interval_s": audio_topic.EVERY_S if self._audio_topic_enabled else settings.drift_every_s,
                               "error": self._topic_error},
            "llm": settings.llm_model if settings.has_llm else None,
            "tts": bool(settings.elevenlabs_key),
            "demo": settings.demo,
            "rating_until": self.rating_until if self.phase == "rating" else None,
            "rating_busy": self._rating_busy,
            "meeting": {**m.to_json(), "live_mood": self._current_mood(),
                        "mood_feedback": {"interval_s": live_mood.EVERY_S, "window_s": live_mood.WINDOW_S,
                                          "error": self._mood_error}} if m else None,
            "history": self.history[-20:],
            "leaderboard": self.leaderboard(),
            "calendar": self.calendar,
            "calendar_source": calendar_graph.source(),
            "teams": self._teams_state(),
        }

    def _teams_state(self) -> dict:
        """The mock Teams connection, today's full agenda while connected, and which event the box shows."""
        t = calendar_graph.teams_status()
        now = time.time()
        ev = self.current_event(now) or next((e for e in self.calendar if e["start"] > now), None)
        t["events"] = calendar_graph.teams_events() if t["connected"] else []
        t["on_box"] = ev["id"] if ev else None
        return t

    async def broadcast(self) -> None:
        """Push the state to every dashboard. Called from many places, Scribe partials several
        times a second, so pushes are coalesced: at most one per BROADCAST_GAP_S, always the
        newest state. Returns at once."""
        self._ui_dirty = True
        if self.ui_clients and (self._pusher is None or self._pusher.done()):
            self._pusher = asyncio.create_task(self._push_loop())

    async def _push_loop(self) -> None:
        while self._ui_dirty and self.ui_clients:
            wait = self._pushed_at + BROADCAST_GAP_S - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._ui_dirty = False
            self._pushed_at = time.monotonic()
            self._ui_blob = json.dumps(self.state())
            for ws in list(self.ui_clients):
                lock = self._ui_locks.setdefault(ws, asyncio.Lock())
                if not lock.locked():
                    self.spawn(self._push_to(ws, lock))

    async def _push_to(self, ws: WebSocket, lock: asyncio.Lock) -> None:
        """One send at a time per client; if the state changed while it was sending, the newest
        goes right after. A client that fails or stalls is closed, not just forgotten: its page
        then reconnects instead of freezing on old data."""
        async with lock:
            sent = None
            while sent is not self._ui_blob and ws in self.ui_clients:
                sent = self._ui_blob
                try:
                    await asyncio.wait_for(ws.send_text(sent), timeout=5)
                except Exception:
                    self.ui_clients.discard(ws)
                    self._ui_locks.pop(ws, None)
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    return

    # ------------------------------------------------------------------ persistence
    def _save(self, m: Meeting) -> None:
        folder = settings.data_dir / "meetings"
        folder.mkdir(parents=True, exist_ok=True)
        data = m.archive()
        (folder / f"{m.id}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
        self.history = [h for h in self.history if h["id"] != m.id] + [self._summary(data)]

    @staticmethod
    def _summary(d: dict) -> dict:
        wrap = d.get("wrap") or {}
        return {
            "ended_at": d.get("ended_at"),
            "headcount": d.get("headcount"),
            "on_topic_share": d.get("on_topic_share"),
            "organizer": d.get("organizer") or "",
            "invitees": d.get("invitees") or [],
            "score_parts": d.get("score_parts") or {},
            "tone": d.get("tone"),
            "summary": wrap.get("summary"),
            "speaker_stats": d.get("speaker_stats") or [],
            "id": d["id"],
            "title": d["title"],
            "started_at": d["started_at"],
            "minutes_planned": d["minutes"],
            "minutes_actual": round(d["elapsed_s"] / 60, 1),
            "score": d.get("score"),
            "ratings": d.get("ratings") or [],
            "email": wrap.get("should_have_been_email"),
        }

    def leaderboard(self) -> list[dict]:
        """People across the kept meetings, best average rating first. Only named people:
        "Speaker 2" in one meeting is not the same person as in the next."""
        people: dict[str, dict] = {}
        for h in self.history:
            stats = [x for x in h.get("speaker_stats") or [] if x.get("named")]
            for i, x in enumerate(stats):
                p = people.setdefault(x["name"].casefold(), {"name": x["name"], "meetings": 0, "ratings": [], "on_topic": [],
                                                             "talk_s": 0.0, "best": 0})
                p["meetings"] += 1
                p["ratings"].append(x["rating"])
                if x.get("on_topic") is not None:
                    p["on_topic"].append(x["on_topic"])
                p["talk_s"] += x.get("talk_s") or 0
                p["best"] += i == 0 and len(stats) > 1
        avg = lambda xs: sum(xs) / len(xs) if xs else None
        out = [{"name": p["name"], "meetings": p["meetings"], "rating": round(avg(p["ratings"])), "last": p["ratings"][-1],
                "on_topic": avg(p["on_topic"]), "talk_min": round(p["talk_s"] / 60, 1), "best": p["best"]}
               for p in people.values()]
        return sorted(out, key=lambda p: (-p["rating"], -p["meetings"]))

    def insights(self, days: int = 28) -> dict:
        """The manager's overview over the last `days` (insights.py)."""
        return insights.overview(self.history, days)

    def _load_history(self) -> list[dict]:
        if settings.mock_history:  # demo meetings in memory; archives from before per-person stats stay hidden
            from . import mock_history

            return mock_history.history()
        folder = settings.data_dir / "meetings"
        out = []
        for p in sorted(folder.glob("*.json")) if folder.exists() else []:
            try:
                out.append(self._summary(json.loads(p.read_text())))
            except (ValueError, KeyError):
                continue
        return out

    # ------------------------------------------------------------------ clock
    async def _run_rules(self) -> None:
        try:
            await self._check_rules()
        except Exception:
            log.exception("meeting rules failed")

    async def run(self) -> None:
        while True:
            await asyncio.sleep(1)
            try:
                if self.phase == "meeting" and self.meeting:
                    if not self.meeting.paused:
                        self._kick_names()
                        if self._rules_task is None or self._rules_task.done():
                            self._rules_task = asyncio.create_task(self._run_rules())
                            self._tasks.add(self._rules_task)
                            self._rules_task.add_done_callback(self._tasks.discard)
                elif self.phase == "rating" and not self._rating_busy and time.time() > self.rating_until:
                    self.phase = "idle"
                    await self.send({"type": "mode", "mode": "idle"})
                elif self.phase == "setup" and time.time() - self.setup.get("at", 0) > SETUP_TIMEOUT_S:
                    self.phase = "idle"
                await self.render()
                await self.broadcast()
            except Exception:
                log.exception("tick failed")
