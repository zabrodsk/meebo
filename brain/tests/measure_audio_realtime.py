"""Real-time PCM replay through direct Gemini audio scoring and independent Scribe.

Run from brain: TOPIC_PROVIDER=gemini_audio .venv/bin/python tests/measure_audio_realtime.py tests/results/run.json
Requires the configured speech/classifier keys. Uses synthetic fixture audio only.
"""
import asyncio
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from meebo import audio_topic, llm
from meebo.meeting import Meeting
from meebo.room import DeviceLink, Room
from meebo.stt import ScribeLive


async def main():
    root = Path(__file__).parent
    pcm = (root / "fixtures/topic-meeting.pcm").read_bytes()
    lines = json.loads((root / "fixtures/topic-meeting.json").read_text())
    room = Room()
    room.phase = "meeting"
    room.meeting = Meeting(title="Junction Hackathon project discussions", agenda="Build and demo Meebo: firmware, connectivity, enclosure, challenges and next steps.")
    assert room._audio_topic_enabled, "Set TOPIC_PROVIDER=gemini_audio"
    start = time.time()
    events = {"partial": [], "commit": [], "checks": [], "screen": [], "dashboard": []}

    async def partial(text):
        if text:
            events["partial"].append({"at": time.time() - start, "text": text})
        await room._on_partial(text)

    async def segment(seg):
        events["commit"].append({"at": time.time() - start, "text": seg.text})
        await room._on_segment(seg)

    score = audio_topic.score
    async def measured_score(*args):
        at = time.time()
        result = await score(*args)
        events["checks"].append({"start": at - start, "at": time.time() - start,
                                 "duration_s": time.time() - at, "p": result.on_topic, "speech": result.speech, "source": "gemini_audio"})
        return result
    audio_topic.score = measured_score

    async def noop(*args, **kwargs):
        return False
    room.nudge = noop  # no speaker audio or external TTS in this latency test
    room._explain = noop

    class Sink:
        async def send_text(self, blob):
            value = json.loads(blob)
            if value.get("type") == "ui":
                events["screen"].append({"at": time.time() - start, **value})
            elif "meeting" in value:
                events["dashboard"].append({"at": time.time() - start,
                    "checked_at": room._focus_at - start if room._focus_at else None,
                    "score": value["meeting"]["focus"]})
    room.device = DeviceLink(Sink(), "isolated-test")
    room.ui_clients.add(Sink())
    stt = ScribeLive(segment, partial, room._on_merge)
    room.stt = stt
    tick = asyncio.create_task(room.run())
    try:
        # Connect before starting the audio clock, as a real box's persistent session does.
        if not await stt._connect():
            raise RuntimeError("Scribe did not connect")
        start = time.time()
        room._last_drift_at = start
        for offset in range(0, len(pcm), 3200):
            await asyncio.sleep(max(0, start + offset / 32000 - time.time()))
            await room.on_device_audio(pcm[offset:offset + 3200])
        await asyncio.sleep(2)
    finally:
        tick.cancel()
        room.phase = "idle"
        if room._topic_wakeup:
            room._topic_wakeup.cancel()
        if room._stt_sender:
            room._stt_sender.cancel()
            await asyncio.gather(room._stt_sender, return_exceptions=True)
        await stt.close()
        for task in list(room._tasks):
            task.cancel()
        if room._pusher:
            room._pusher.cancel()
        await asyncio.gather(tick, *room._tasks, return_exceptions=True)
        if llm._client:
            await llm._client.aclose()

    checks = [x for x in events["checks"] if x["speech"] >= .5]
    # Include startup and the last speech interval so a dead stream cannot look fast.
    speech_start, speech_end = lines[0]["start"], lines[-1]["end"]
    feedback_times = [speech_start] + [x["at"] for x in checks if speech_start <= x["at"] <= speech_end] + [speech_end]
    gaps = [b - a for a, b in zip(feedback_times, feedback_times[1:])]
    durations = sorted(x["duration_s"] for x in checks)
    off = next(x["start"] for x in lines if x["label"] == "off")
    back = next(x["start"] for x in lines if x["label"] == "on" and x["start"] > off)
    def delay(title, since, until):
        return next((round(x["at"] - since, 3) for x in events["screen"] if since <= x["at"] < until and x["title"] == title), None)
    # First three words from each utterance are a reproducible early-transcript landmark.
    # This is latency from utterance START, not a claimed word-to-text alignment measurement.
    import re
    norm = lambda s: " ".join(re.findall(r"\w+", s.lower()))
    landmark = []
    for line in lines:
        needle = " ".join(norm(line["text"]).split()[:3])
        hit = next((x["at"] for x in sorted(events["partial"] + events["commit"], key=lambda x: x["at"])
                    if x["at"] >= line["start"] and needle in norm(x["text"])), None)
        if hit is not None:
            landmark.append(round(hit - line["start"], 3))
    summary = {"checks": len(checks), "max_feedback_gap_s": round(max(gaps, default=0), 3),
        "classifier_median_s": round(durations[len(durations)//2], 3) if durations else None,
        "classifier_max_s": round(max(durations, default=0), 3),
        "off_topic_delay_s": delay("OFF TOPIC", off, back),
        "back_on_track_delay_s": delay("ON TRACK", back, 999),
        "first_text_s": round(min((x["at"] for x in events["partial"]), default=0) - lines[0]["start"], 3),
        "utterance_landmark_delays_s": landmark,
        "sources": sorted(set(x["source"] for x in checks))}
    summary["configured_interval_s"] = audio_topic.EVERY_S
    summary["audio_window_s"] = audio_topic.WINDOW_S
    summary["transcript_commits"] = len(events["commit"])
    summary["feedback_target_met"] = bool(checks) and summary["max_feedback_gap_s"] <= 10
    summary["transition_target_met"] = all(summary[key] is not None and summary[key] <= 10
        for key in ("off_topic_delay_s", "back_on_track_delay_s"))
    Path(sys.argv[1]).write_text(json.dumps({"summary": summary, "events": events, "lines": lines}, indent=2))
    print(json.dumps(summary, indent=2), flush=True)
    if not summary["feedback_target_met"] or not summary["transition_target_met"]:
        raise SystemExit("10-second feedback target missed; see saved events")


if __name__ == "__main__":
    asyncio.run(main())
