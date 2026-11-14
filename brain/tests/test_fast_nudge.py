"""Cached speech must play without a cache round trip; off-topic holds are bounded."""
import asyncio
from dataclasses import replace
import hashlib
import json
import time
import unittest
from unittest.mock import AsyncMock, patch

from meebo.config import settings
from meebo.meeting import Meeting
from meebo.room import DeviceLink, Room


class ClipSocket:
    """The box's cache acknowledgements and playback completion, without real I/O."""

    def __init__(self):
        self.link = None
        self.messages = []
        self.binary = []
        self.cached = set()
        self.clip = None
        self.expected = 0
        self.received = 0

    async def send_text(self, text):
        msg = json.loads(text)
        self.messages.append(msg)
        if msg["type"] == "audio_prepare":
            self.clip, self.expected, self.received = msg["id"], msg["bytes"], 0
            reply = "audio_cached" if self.clip in self.cached else "audio_ready"
            self.link._audio_replies.put_nowait((reply, self.clip))
        elif msg["type"] == "audio_play":
            reply = "clip_done" if msg["id"] in self.cached else "audio_error"
            self.link._audio_replies.put_nowait((reply, msg["id"]))

    async def send_bytes(self, data):
        self.binary.append(data)
        self.received += len(data)
        if self.received == self.expected:
            self.cached.add(self.clip)
            self.link._audio_replies.put_nowait(("audio_cached", self.clip))


class CachedNudgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pcm = b"\x01\x00" * 2000
        self.clip = hashlib.sha256(self.pcm).hexdigest()[:32]
        self.socket = ClipSocket()
        self.link = DeviceLink(self.socket, "test")
        self.socket.link = self.link
        self.link.info["cached_audio"] = True

    async def test_first_play_uploads_and_second_play_only_sends_play(self):
        await asyncio.wait_for(self.link.play(self.pcm), 1)
        self.assertEqual([m["type"] for m in self.socket.messages], ["audio_prepare", "audio_play"])
        self.assertEqual(b"".join(self.socket.binary), self.pcm)
        self.assertIn(self.clip, self.link._cached_clips)
        self.socket.messages.clear()
        self.socket.binary.clear()
        await asyncio.wait_for(self.link.play(self.pcm), 1)
        self.assertEqual(self.socket.messages, [{"type": "audio_play", "id": self.clip}])
        self.assertEqual(self.socket.binary, [])

    async def test_cache_upload_is_not_trusted_until_box_acknowledges(self):
        self.socket.send_bytes = AsyncMock()
        task = asyncio.create_task(self.link._cache_pcm(self.pcm))
        try:
            await asyncio.sleep(.02)
            self.assertTrue(self.socket.send_bytes.await_count)
            self.assertNotIn(self.clip, self.link._cached_clips)
            self.assertFalse(task.done())
            self.link._audio_replies.put_nowait(("audio_cached", self.clip))
            self.assertEqual(await asyncio.wait_for(task, .2), self.clip)
            self.assertIn(self.clip, self.link._cached_clips)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_reconnect_checks_cache_again(self):
        await self.link.cache(self.pcm)
        self.socket.messages.clear()
        self.socket.binary.clear()
        reconnected = DeviceLink(self.socket, "test")
        reconnected.info["cached_audio"] = True
        self.socket.link = reconnected
        await asyncio.wait_for(reconnected.play(self.pcm), 1)
        self.assertEqual([m["type"] for m in self.socket.messages], ["audio_prepare", "audio_play"])
        self.assertEqual(self.socket.binary, [])  # box confirms its existing file

    async def test_audio_error_invalidates_known_clip(self):
        await self.link.cache(self.pcm)
        self.link._audio_replies.put_nowait(("audio_error", self.clip))
        with self.assertRaises(RuntimeError):
            await self.link._audio_reply(self.clip, {"clip_done"}, .1)
        self.assertNotIn(self.clip, self.link._cached_clips)

    async def test_evicted_known_clip_is_uploaded_and_played_once_more(self):
        await self.link.cache(self.pcm)
        self.socket.cached.remove(self.clip)
        self.socket.messages.clear()
        self.socket.binary.clear()
        await asyncio.wait_for(self.link.play(self.pcm), 1)
        self.assertEqual([m["type"] for m in self.socket.messages],
                         ["audio_play", "audio_prepare", "audio_play"])
        self.assertEqual(b"".join(self.socket.binary), self.pcm)
        self.assertIn(self.clip, self.link._cached_clips)


class OffTopicHoldTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.meeting = Meeting(title="Meebo")
        self.room.phase = "meeting"
        self.room.render = AsyncMock()
        self.room.broadcast = AsyncMock()
        self.room.nudge = AsyncMock(return_value=True)

    async def asyncTearDown(self):
        self.room.phase = "idle"
        for value in vars(self.room).values():
            if isinstance(value, asyncio.TimerHandle):
                value.cancel()
        tasks = list(self.room._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def test_normal_hold_has_two_second_boundary(self):
        self.room._off_since = 1000.0
        with patch("meebo.room.settings", replace(settings, demo=False)):
            with patch("meebo.room.time.time", return_value=1001.99):
                await self.room._topic_nudges(self.room.meeting, "off_topic")
            self.room.nudge.assert_not_awaited()
            with patch("meebo.room.time.time", return_value=1002.0):
                await self.room._topic_nudges(self.room.meeting, "off_topic")
            self.assertEqual(self.room.nudge.await_args.args[0], "drift")

    async def test_demo_does_not_add_a_hold(self):
        self.room._off_since = 1000.0
        with patch("meebo.room.settings", replace(settings, demo=True)), \
             patch("meebo.room.time.time", return_value=1000.0):
            await self.room._topic_nudges(self.room.meeting, "off_topic")
        self.assertEqual(self.room.nudge.await_args.args[0], "drift")

    async def test_timer_fires_without_another_transcript_or_score(self):
        fired = asyncio.Event()
        async def nudge(*args, **kwargs):
            fired.set()
            return True
        self.room.nudge = AsyncMock(side_effect=nudge)
        with patch("meebo.room.settings", replace(settings, demo=False)), \
             patch("meebo.room.OFF_NUDGE_S", .05):
            await self.room._apply_topic(self.room.meeting, .1, "test", time.monotonic(), "", "")
            await asyncio.wait_for(fired.wait(), .3)
        self.assertEqual(self.room.nudge.await_count, 1)

    async def test_pause_prevents_pending_timer_from_speaking(self):
        with patch("meebo.room.settings", replace(settings, demo=False)), \
             patch("meebo.room.OFF_NUDGE_S", .04):
            await self.room._apply_topic(self.room.meeting, .1, "test", time.monotonic(), "", "")
            await asyncio.sleep(.01)
            self.room.meeting.pause()
            await asyncio.sleep(.08)
        self.room.nudge.assert_not_awaited()

    async def test_return_to_topic_prevents_pending_timer_from_speaking(self):
        with patch("meebo.room.settings", replace(settings, demo=False)), \
             patch("meebo.room.OFF_NUDGE_S", .04):
            await self.room._apply_topic(self.room.meeting, .1, "test", time.monotonic(), "", "")
            await asyncio.sleep(.01)
            self.room.meeting.focus = None  # isolate cancellation from score smoothing
            await self.room._apply_topic(self.room.meeting, .95, "test", time.monotonic(), "", "")
            await asyncio.sleep(.08)
        self.room.nudge.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
