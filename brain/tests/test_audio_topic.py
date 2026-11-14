"""Audio scoring must remain fresh when STT, APIs, or meeting state change."""
import asyncio
from dataclasses import replace
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from meebo import audio_topic, llm
from meebo.config import settings
from meebo.meeting import Meeting
from meebo.room import Room


class AudioTopicTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings_patch = patch("meebo.room.settings", replace(settings, topic_provider="gemini_audio"))
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)
        self.room = Room()
        self.room.phase = "meeting"
        self.room.meeting = Meeting(title="Build Meebo")
        self.room._explain = AsyncMock()
        self.room.nudge = AsyncMock(return_value=False)

    async def asyncTearDown(self):
        self.room.phase = "idle"
        if self.room._topic_wakeup:
            self.room._topic_wakeup.cancel()
        tasks = list(self.room._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def test_stalled_transcription_does_not_block_audio_scoring(self):
        async def stalled(pcm):
            await asyncio.Event().wait()
        self.room.stt = SimpleNamespace(send=stalled)
        with patch.object(audio_topic, "score", AsyncMock(return_value=audio_topic.Judgment(.1, .99))) as score:
            await asyncio.wait_for(self.room.on_device_audio(b"\x01\x00" * 32000), .1)
            await self.room._drift_task
            self.assertEqual(score.await_count, 1)
            self.assertEqual(self.room._topic_source, "gemini_audio")
            self.assertEqual(self.room.meeting.drift[-1]["status"], "off_topic")
            self.assertFalse(self.room._stt_sender.done())

    async def test_silence_does_not_count_as_off_topic(self):
        with patch.object(audio_topic, "score", AsyncMock(return_value=audio_topic.Judgment(.1, .1))):
            await self.room.on_device_audio(b"\0" * 64000)
            await self.room._drift_task
        self.assertIsNone(self.room.meeting.focus)
        self.assertEqual(self.room.meeting.drift, [])

    async def test_mute_or_pause_epoch_discards_inflight_result(self):
        async def judge(*args):
            self.room._reset_audio_topic()
            return audio_topic.Judgment(.1, .99)
        with patch.object(audio_topic, "score", judge):
            await self.room.on_device_audio(b"\0" * 64000)
            await self.room._drift_task
        self.assertIsNone(self.room.meeting.focus)

    async def test_audio_and_stt_queues_stay_bounded_during_stall(self):
        async def stalled(*args):
            await asyncio.Event().wait()
        self.room.stt = SimpleNamespace(send=stalled)
        with patch.object(audio_topic, "score", stalled):
            for _ in range(30):
                await self.room.on_device_audio(b"\0" * 32000)
            self.assertEqual(len(self.room._topic_audio), 6 * 32000)
            self.assertLessEqual(len(self.room._stt_pending), 2 * 32000)

    async def test_only_one_request_inflight_then_uses_newest_audio(self):
        release = asyncio.Event()
        seen = []
        async def judge(client, pcm, *args):
            seen.append(pcm[-2:])
            await release.wait()
            return audio_topic.Judgment(.9, .99)
        with patch.object(audio_topic, "score", judge), patch.object(audio_topic, "EVERY_S", .03):
            await self.room.on_device_audio(b"\x01\0" * 32000)
            await asyncio.sleep(0)
            await self.room.on_device_audio(b"\x02\0" * 1600)
            await self.room.on_device_audio(b"\x03\0" * 1600)
            self.assertEqual(len(seen), 1)
            release.set()
            await asyncio.sleep(.08)
            self.assertEqual(seen, [b"\x01\0", b"\x03\0"])

    async def test_audio_outage_falls_back_once_to_fresh_text(self):
        await self.room._on_partial("The firmware builds now")
        with patch.object(audio_topic, "score", AsyncMock(side_effect=TimeoutError)), \
             patch.object(llm, "topic_score", AsyncMock(return_value=(.9, "jev"))) as fallback:
            await self.room._audio_topic_check(b"\0" * 64000, self.room._topic_audio_epoch)
            await self.room._audio_topic_check(b"\0" * 64000, self.room._topic_audio_epoch)
            self.assertEqual(fallback.await_count, 1)
            self.assertEqual(self.room._topic_source, "jev_fallback")
            self.assertEqual(self.room._topic_error, "TimeoutError")

    async def test_old_text_is_not_fallback_evidence(self):
        self.room.partial = "the firmware works"
        self.room._topic_text_at = time.monotonic() - 30
        with patch.object(audio_topic, "score", AsyncMock(side_effect=TimeoutError)), \
             patch.object(llm, "topic_score", AsyncMock()) as fallback:
            await self.room._audio_topic_check(b"\0" * 64000, self.room._topic_audio_epoch)
            fallback.assert_not_awaited()

    async def test_request_deadline_and_invalid_probability(self):
        async def stalled(*args, **kwargs):
            await asyncio.Event().wait()
        with patch.object(audio_topic, "TIMEOUT_S", .02), \
             patch.object(audio_topic, "settings", SimpleNamespace(gemini_key="test")):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(audio_topic.score(SimpleNamespace(post=stalled), b"\0" * 64000, "Build", "", []), .1)
        for value in (float("nan"), float("inf"), -1, 1.1, True, "0.5"):
            with self.assertRaises(ValueError):
                audio_topic.probability(value)


if __name__ == "__main__":
    unittest.main()
