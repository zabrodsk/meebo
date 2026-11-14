import asyncio
import json
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from meebo.room import DeviceLink, Room
from meebo.meeting import Meeting
from meebo.config import settings


class CachedAudioTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_clip_before_play_and_cache_hit_sends_no_audio(self):
        pcm = b'\x01\0' * 4000
        class Socket:
            cached = False
            received = b''
            plays = 0
            async def send_text(ws, text):
                msg = json.loads(text)
                if msg['type'] == 'audio_prepare':
                    ws.clip = msg['id']
                    link._audio_replies.put_nowait(('audio_cached' if ws.cached else 'audio_ready', ws.clip))
                elif msg['type'] == 'audio_play':
                    assert ws.received == pcm
                    ws.plays += 1
                    link._audio_replies.put_nowait(('clip_done', ws.clip))
            async def send_bytes(ws, chunk):
                ws.received += chunk
                if ws.received == pcm:
                    ws.cached = True
                    link._audio_replies.put_nowait(('audio_cached', ws.clip))
        ws = Socket()
        link = DeviceLink(ws, 'test')
        link.info['cached_audio'] = True
        await asyncio.wait_for(link.play(pcm), 1)
        await asyncio.wait_for(link.play(pcm), 1)
        self.assertEqual(ws.plays, 2)
        self.assertEqual(ws.received, pcm)

    async def test_quit_cancels_pending_playback(self):
        link = DeviceLink(SimpleNamespace(send_text=AsyncMock()), 'test')
        link.info['cached_audio'] = True
        link._cache_pcm = AsyncMock(side_effect=lambda _: asyncio.sleep(100))
        async def blocked(_):
            await asyncio.Event().wait()
        link._cache_pcm = blocked
        task = asyncio.create_task(link.play(b'\0\0'))
        await asyncio.sleep(0)
        await link.send({'type':'stop_audio'})
        with self.assertRaises(asyncio.CancelledError):
            await task


class DemoControlsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.meeting = Meeting(title='Demo')
        self.room.phase = 'meeting'
        self.room.send = AsyncMock()
        self.room.render = AsyncMock()
        self.room.broadcast = AsyncMock()
        self.room._save = Mock()
        self.room._rating_say = AsyncMock()

    async def asyncTearDown(self):
        self.room._cancel_rating()
        for task in list(self.room._tasks): task.cancel()
        await asyncio.gather(*self.room._tasks, return_exceptions=True)

    async def test_first_off_topic_result_nudges_immediately(self):
        self.room.nudge = AsyncMock(return_value=True)
        self.room.meeting.focus = .95
        self.room._focus_at = time.time()
        with patch('meebo.room.settings', replace(settings, demo=True)):
            await self.room._apply_topic(self.room.meeting, .2, 'test', time.monotonic(), '', '')
            await self.room._topic_nudge_task
        self.assertEqual(self.room.meeting.drift[-1]['status'], 'off_topic')
        self.assertEqual(self.room.nudge.await_args.args[0], 'drift')

    async def test_pause_does_not_wait_for_slow_transcription(self):
        async def blocked(): await asyncio.Event().wait()
        self.room.stt = SimpleNamespace(flush=blocked)
        await asyncio.wait_for(self.room.set_paused(True), .05)
        self.assertTrue(self.room.meeting.paused)

    async def test_quit_opens_rating_before_stalled_stt_finishes(self):
        async def blocked(): await asyncio.Event().wait()
        self.room.stt = SimpleNamespace(flush=blocked, close=blocked)
        task = asyncio.create_task(self.room.end_meeting())
        await asyncio.sleep(.02)
        self.assertEqual(self.room.phase, 'rating')
        self.room.send.assert_any_await({'type':'stop_audio'})
        self.room.send.assert_any_await({'type':'mode','mode':'rating'})
        self.assertFalse(self.room._rating_busy)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def test_retried_quit_never_starts_a_meeting(self):
        self.room.phase = 'idle'
        self.room.start_meeting = AsyncMock()
        link = SimpleNamespace(info={}, send=AsyncMock())
        await self.room.on_device_json(link, {'type':'event','key':'meeting_end','value':1})
        self.room.start_meeting.assert_not_awaited()
        link.send.assert_awaited_once_with({'type':'mode','mode':'idle'})
