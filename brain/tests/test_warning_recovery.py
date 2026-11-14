"""A failed warning transfer must not freeze updates or block reconnection."""
import asyncio
import hashlib
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from meebo.meeting import Meeting
from meebo.room import DeviceLink, Room


async def stalled(*args, **kwargs):
    await asyncio.Event().wait()


def socket(**overrides):
    methods = {"send_text": AsyncMock(), "send_bytes": AsyncMock(), "close": AsyncMock()}
    methods.update(overrides)
    return SimpleNamespace(**methods)


class WarningRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.render = AsyncMock()
        self.room.broadcast = AsyncMock()
        self.extra_tasks = []

    async def asyncTearDown(self):
        self.room.phase = "idle"
        tasks = list(self.room._tasks) + self.extra_tasks
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def test_stalled_old_close_does_not_block_new_connection(self):
        old = DeviceLink(socket(close=AsyncMock(side_effect=stalled)), "box")
        playback = asyncio.create_task(stalled())
        old._current_play = playback
        self.extra_tasks.append(playback)
        self.room.device = old
        replacement = DeviceLink(socket(), "box")

        await asyncio.wait_for(self.room.attach(replacement), .1)
        await asyncio.sleep(0)

        self.assertIs(self.room.device, replacement)
        self.assertTrue(old.closed)
        self.assertTrue(playback.cancelled())
        replacement.ws.send_text.assert_awaited()
        self.room.render.assert_awaited_once_with(force=True)
        # The previous receive loop can finish after the new one is attached.
        await self.room.detach(old)
        self.assertIs(self.room.device, replacement)

    async def test_send_deadline_marks_a_stalled_connection_closed(self):
        ws = socket(send_text=AsyncMock(side_effect=stalled))
        link = DeviceLink(ws, "box")
        with patch("meebo.room.DEVICE_IO_TIMEOUT_S", .02):
            await asyncio.wait_for(link.send({"type": "ui", "title": "ON TRACK"}), .2)
        self.assertTrue(link.closed)
        await link.send({"type": "ui", "title": "DRIFTING"})
        self.assertEqual(ws.send_text.await_count, 1)

    async def test_close_deadline_does_not_wait_for_dead_peer(self):
        link = DeviceLink(socket(close=AsyncMock(side_effect=stalled)), "box")
        with patch("meebo.room.DEVICE_CLOSE_TIMEOUT_S", .02):
            await asyncio.wait_for(link.close(), .2)
        self.assertTrue(link.closed)

    async def test_old_hello_and_events_cannot_change_current_meeting(self):
        self.room.phase = "meeting"
        self.room.meeting = Meeting(title="Meebo")
        self.room.device = DeviceLink(socket(), "box")
        old = DeviceLink(socket(), "box")
        self.room.set_paused = AsyncMock()
        self.room.muted = False
        self.room.last_level = {"rms": 25}
        await self.room.on_device_json(old, {
            "type": "hello", "muted": True, "paused": True, "cached_audio": True,
        })
        await self.room.on_device_json(old, {"type": "event", "key": "paused", "value": True})
        await self.room.on_device_json(old, {"type": "event", "key": "level", "value": {"rms": 999}})
        await self.room.on_device_json(old, {"type": "event", "key": "clip_done", "value": "old"})
        self.assertFalse(self.room.muted)
        self.assertEqual(self.room.last_level, {"rms": 25})
        self.room.set_paused.assert_not_awaited()
        self.assertTrue(old._audio_replies.empty())
        self.room.broadcast.assert_not_awaited()

    async def test_stalled_warning_tts_keeps_two_ticks_rendering_and_broadcasting(self):
        self.room.phase = "meeting"
        self.room.meeting = Meeting(title="Meebo", minutes=30)
        self.room.meeting.env = [{"temp_c": 20}]
        self.room.env = {"temp_c": 23}
        self.room.send = AsyncMock()
        self.room._kick_names = Mock()
        self.room._kick_topic = Mock()
        tts_started, two_broadcasts = asyncio.Event(), asyncio.Event()
        broadcasts = 0

        async def blocked_tts(text):
            tts_started.set()
            await asyncio.Event().wait()

        async def broadcast():
            nonlocal broadcasts
            broadcasts += 1
            if broadcasts >= 2:
                two_broadcasts.set()

        self.room.broadcast = AsyncMock(side_effect=broadcast)
        with patch("meebo.room.speak_pcm", AsyncMock(side_effect=blocked_tts)) as speak:
            ticker = asyncio.create_task(self.room.run())
            self.extra_tasks.append(ticker)
            await asyncio.wait_for(tts_started.wait(), 1.5)
            await asyncio.wait_for(two_broadcasts.wait(), 1.5)
            self.assertGreaterEqual(self.room.render.await_count, 2)
            self.assertGreaterEqual(self.room.broadcast.await_count, 2)
            self.assertEqual(speak.await_count, 1)
            self.assertEqual(len(self.room.meeting.nudges), 1)

    async def test_upload_waits_for_each_flash_ack_while_mic_still_flows(self):
        pcm = b'\x01\x00' * 3200
        clip = hashlib.sha256(pcm).hexdigest()[:32]
        ws = socket()
        link = DeviceLink(ws, 'box')
        link.info.update(cached_audio=True, audio_chunk_ack=True)
        self.room.device = link
        self.room.phase = 'meeting'
        self.room.meeting = Meeting(title='Meebo')
        self.room.stt = SimpleNamespace(send=AsyncMock())
        link._audio_replies.put_nowait(('audio_ready', clip))
        upload = asyncio.create_task(link.cache(pcm))
        self.extra_tasks.append(upload)
        await asyncio.sleep(.02)
        self.assertEqual(ws.send_bytes.await_count, 1)
        await self.room.on_device_audio(b'\x01\x00' * 1600)
        await asyncio.sleep(0)
        self.room.stt.send.assert_awaited_once()
        self.assertFalse(upload.done())
        link._audio_replies.put_nowait(('audio_chunk', clip))
        await asyncio.sleep(.02)
        self.assertEqual(ws.send_bytes.await_count, 2)
        self.assertNotIn(clip, link._cached_clips)
        link._audio_replies.put_nowait(('audio_chunk', clip))
        link._audio_replies.put_nowait(('audio_cached', clip))
        await asyncio.wait_for(upload, .2)
        self.assertIn(clip, link._cached_clips)

    async def test_missing_chunk_ack_retires_connection_without_more_audio(self):
        pcm = b'\x01\x00' * 3200
        clip = hashlib.sha256(pcm).hexdigest()[:32]
        link = DeviceLink(socket(), 'box')
        link.info.update(cached_audio=True, audio_chunk_ack=True)
        link._audio_replies.put_nowait(('audio_ready', clip))
        with patch('meebo.room.CACHE_ACK_TIMEOUT_S', .02):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(link.cache(pcm), .2)
        self.assertTrue(link.closed)
        self.assertEqual(link.ws.send_bytes.await_count, 1)
        self.assertNotIn(clip, link._cached_clips)

    async def test_playback_events_gate_mic_and_then_resume_it(self):
        link = DeviceLink(socket(), 'box')
        self.room.device = link
        self.room.phase = 'meeting'
        self.room.meeting = Meeting(title='Meebo')
        self.room.stt = SimpleNamespace(send=AsyncMock())
        with patch('meebo.room.time.time', return_value=1000):
            await self.room.on_device_json(link, {'type':'event','key':'playback','value':'start'})
            await self.room.on_device_audio(b'\x01\x00')
            self.room.stt.send.assert_not_awaited()
            await self.room.on_device_json(link, {'type':'event','key':'playback','value':'end'})
        with patch('meebo.room.time.time', return_value=1001):
            await self.room.on_device_audio(b'\x01\x00')
            await asyncio.sleep(0)
            self.room.stt.send.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
