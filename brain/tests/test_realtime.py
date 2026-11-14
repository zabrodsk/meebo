"""Regressions for fresh topic feedback without waiting for sentence/speaker finalization."""
import asyncio
import json
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from meebo import llm
from meebo.config import settings
from meebo.meeting import Meeting
from meebo.room import Room
from meebo.stt import ScribeLive


class RealtimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        provider = patch("meebo.room.settings", replace(settings, topic_provider="text"))
        provider.start()
        self.addCleanup(provider.stop)
        self.room = Room()
        self.room.phase = "meeting"
        self.room.meeting = Meeting(title="Junction Hackathon", agenda="Build the Meebo box")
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

    async def test_fast_commit_and_late_speakers_do_not_erase_new_speech(self):
        room = self.room
        room._kick_topic = lambda: None
        events = [
            {"message_type": "partial_transcript", "text": "the box works"},
            {"message_type": "committed_transcript", "segment_index": 0, "text": "the box works"},
            {"message_type": "partial_transcript", "text": "football tonight"},
            {"message_type": "diarized_transcript", "segment_index": 0, "text": "the box works",
             "words": [{"text": "the box works", "speaker_id": "speaker_0", "start": 0, "end": 1}]},
        ]
        class Stream:
            async def __aiter__(self):
                for index, event in enumerate(events):
                    if index == 2:
                        assert len(room.meeting.segments) == 1  # no speaker event yet
                        assert not room.partial
                    yield json.dumps(event)
        stt = ScribeLive(room._on_segment, room._on_partial, room._on_merge)
        with patch("meebo.stt.settings", SimpleNamespace(stt_model="scribe_v3_live")):
            await stt._read(Stream(), 1)
        self.assertEqual(room.partial, "football tonight")
        self.assertEqual(len(room.meeting.segments), 1)
        self.assertEqual(room.meeting.segments[0].talk, {"speaker_0": 1})
        self.assertEqual(room._talk_tail()[1].count("the box works"), 1)

    async def test_one_word_gets_a_score(self):
        with patch.object(llm, "topic_score", AsyncMock(return_value=(0.9, "test"))) as score:
            await self.room._on_partial("firmware")
            await self.room._drift_task
            self.assertEqual(score.await_count, 1)
            self.assertEqual(self.room.meeting.focus, 0.9)

    async def test_same_length_correction_gets_checked(self):
        with patch.object(llm, "topic_score", AsyncMock(return_value=(0.9, "test"))) as score:
            await self.room._on_partial("build the box")
            await self.room._drift_task
            self.room._last_drift_at = 0
            await self.room._on_partial("watch the football")
            await self.room._drift_task
            self.assertEqual(score.await_count, 2)
            self.assertIn("watch the football", score.call_args.args[-1])

    async def test_final_partial_is_checked_without_another_event(self):
        with patch("meebo.room.settings", replace(settings, drift_every_s=0.1, demo=False)), \
             patch.object(llm, "topic_score", AsyncMock(return_value=(0.9, "test"))) as score:
            self.room._last_drift_at = time.time()
            await self.room._on_partial("football")
            await asyncio.sleep(0.15)
            self.assertEqual(score.await_count, 1)

    async def test_changes_during_inflight_check_use_newest_text(self):
        started, release = asyncio.Event(), asyncio.Event()
        seen = []
        async def score(*args):
            seen.append(args[-1])
            started.set()
            await release.wait()
            return 0.9, "test"
        with patch("meebo.room.settings", replace(settings, drift_every_s=0.1, demo=False)), patch.object(llm, "topic_score", score):
            await self.room._on_partial("first words")
            await started.wait()
            await self.room._on_partial("intermediate words")
            await self.room._on_partial("newest words")
            release.set()
            await asyncio.sleep(0.2)
            self.assertEqual(len(seen), 2)
            self.assertIn("newest words", seen[-1])

    async def test_slow_nudge_does_not_block_feedback(self):
        self.room._fired.add("drift")
        started = asyncio.Event()
        async def nudge(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()
        self.room.nudge = nudge
        self.room.partial = "build the firmware"
        with patch.object(llm, "topic_score", AsyncMock(return_value=(0.9, "test"))):
            await asyncio.wait_for(self.room._topic_check(), timeout=0.2)
            await asyncio.wait_for(started.wait(), timeout=0.2)
            self.assertIsNotNone(self.room.state()["topic_feedback"]["checked_at"])
            self.assertFalse(self.room._topic_nudge_task.done())

    async def test_pause_discards_inflight_result(self):
        async def score(*args):
            self.room.meeting.pause()
            return 0.9, "test"
        self.room.partial = "build the firmware"
        with patch.object(llm, "topic_score", score):
            await self.room._topic_check()
        self.assertIsNone(self.room.meeting.focus)

    async def test_both_provider_stalls_are_bounded(self):
        async def stalled(*args, **kwargs):
            await asyncio.Event().wait()
        fake = SimpleNamespace(typesafe_key="test", topic_model="test", has_drift_llm=True,
                               drift_llm_model="test", drift_llm_base_url="https://example.test", drift_llm_key="test")
        with patch.object(llm, "settings", fake), \
             patch.object(llm, "_http", return_value=SimpleNamespace(post=stalled)), \
             patch.object(llm, "TOPIC_JEV_TIMEOUT_S", 0.02), \
             patch.object(llm, "TOPIC_LABEL_TIMEOUT_S", 0.02):
            result = await asyncio.wait_for(llm.topic_score("firmware", "", [], "", "firmware"), timeout=0.2)
        self.assertEqual(result[1], "keywords")


if __name__ == "__main__":
    unittest.main()
