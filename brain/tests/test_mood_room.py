import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from meebo.room import Room, BYTES_PER_S
from meebo.meeting import Meeting
from meebo.config import settings


def mood(heated):
    return {'heated': heated, 'overall': 'heated' if heated else 'calm', 'aggression': heated,
            'shouting': False, 'summary': 'Test tone'}


class MoodRoomTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.phase = 'meeting'
        self.room.meeting = Meeting(title='Junction')
        self.room.device = SimpleNamespace(closed=False)
        self.room.render = AsyncMock()
        self.room.broadcast = AsyncMock()
        self.room.nudge = AsyncMock()
        self.room._kick_topic = Mock()
        self.pcm = b'\0' * (4 * BYTES_PER_S)

    async def asyncTearDown(self):
        for task in self.room._tasks:
            task.cancel()
        await asyncio.gather(*self.room._tasks, return_exceptions=True)

    async def apply(self, heated):
        with patch('meebo.room.live_mood.score', AsyncMock(return_value=mood(heated))):
            await self.room._check_mood(self.room.meeting, self.pcm, self.room._mood_epoch, time.time())
        await asyncio.sleep(0)

    async def test_calm_clears_heated_immediately_and_old_batch_cannot_restore_it(self):
        await self.apply(True)
        self.assertEqual(self.room._screen()[0]['title'], 'HEATED')
        await self.apply(False)
        self.assertEqual(self.room._screen()[0]['title'], 'ON TRACK')
        now = time.time()
        await self.room._on_mood({'overall':'heated','aggression':True,'shouting':True}, now-60, now)
        self.assertEqual(self.room._screen()[0]['title'], 'ON TRACK')
        self.assertEqual(self.room.nudge.await_count, 1)
        self.assertEqual(self.room._voice_facts()['meeting']['mood']['overall'], 'calm')

    async def test_stale_or_failed_reading_does_not_stick(self):
        await self.apply(True)
        with patch('meebo.room.live_mood.score', AsyncMock(side_effect=TimeoutError)):
            await self.room._check_mood(self.room.meeting, self.pcm, self.room._mood_epoch, time.time())
        self.assertTrue(self.room._current_mood()['heated'])
        self.room.live_mood['expires_at'] = time.time()-1
        self.assertIsNone(self.room._current_mood())
        self.assertEqual(self.room._screen()[0]['title'], 'ON TRACK')

    async def test_pause_mute_and_disconnect_hide_current_mood(self):
        await self.apply(True)
        self.room.meeting.pause()
        self.assertIsNone(self.room._current_mood())
        self.room.meeting.resume()
        self.room.muted = True
        self.assertIsNone(self.room._current_mood())
        self.room.muted = False
        self.room.device.closed = True
        self.assertIsNone(self.room._current_mood())

    async def test_audio_reset_invalidates_inflight_result(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def slow(*args):
            entered.set()
            await release.wait()
            return mood(True)
        with patch('meebo.room.live_mood.score', side_effect=slow):
            task = asyncio.create_task(self.room._check_mood(self.room.meeting, self.pcm, self.room._mood_epoch, time.time()))
            await entered.wait()
            self.room._reset_audio_topic()
            release.set()
            await task
        self.assertIsNone(self.room.live_mood)
        self.room.nudge.assert_not_awaited()

    async def test_one_request_and_bounded_audio_never_block_microphone(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def slow(*args):
            entered.set()
            await release.wait()
            return mood(False)
        with patch('meebo.room.settings', SimpleNamespace(gemini_key='test', topic_provider='text')), patch('meebo.room.live_mood.score', side_effect=slow) as scorer:
            await asyncio.wait_for(self.room.on_device_audio(self.pcm), .1)
            await entered.wait()
            await asyncio.wait_for(self.room.on_device_audio(self.pcm), .1)
            self.assertEqual(len(self.room._mood_audio), len(self.pcm))
            self.assertEqual(scorer.call_count, 1)
            release.set()
            await self.room._mood_task

    async def test_repeated_heated_readings_only_nudge_once_per_episode(self):
        await self.apply(True)
        await self.apply(True)
        self.assertEqual(self.room.nudge.await_count, 1)
        await self.apply(False)
        await self.apply(True)
        self.assertEqual(self.room.nudge.await_count, 2)
