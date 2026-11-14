"""Voice variants must never hold a warning or survive changed meeting facts."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from meebo.lines import LINES
from meebo.meeting import Meeting
from meebo.room import Room
from meebo.voice_messages import Facts, warm_texts

class MessageRoomTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.phase = 'meeting'
        self.room.meeting = Meeting(title='Meebo', agenda='1. Demo plan, 10 min', minutes=10)
        self.room.send = AsyncMock()
        self.room.render = AsyncMock()

    async def asyncTearDown(self):
        self.room._cancel_messages()
        tasks = list(self.room._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def test_pending_variant_does_not_delay_warning(self):
        async def slow(*args):
            await asyncio.Event().wait()
        with patch('meebo.room.prepare_spoken', slow):
            self.room._prepare_message('drift', self.room._message_facts())
            task = self.room._messages['drift'][1]
            await asyncio.sleep(0)
            self.assertIn(await asyncio.wait_for(self.room._drift_line(self.room.meeting), .05), LINES['drift'])
            await asyncio.sleep(0)
            self.assertTrue(task.cancelled())

    async def test_ready_variant_used_and_not_repeated_in_next_selection(self):
        with patch('meebo.room.prepare_spoken', AsyncMock(return_value='Back to Demo plan, kitchen!')) as prepare:
            self.room._prepare_message('participation', self.room._message_facts())
            await asyncio.sleep(0)
            text = self.room._message('participation')
            self.assertEqual(text, 'Back to Demo plan, kitchen!')
            self.assertNotIn('participation', self.room._messages)
            self.room.meeting.nudges.append({'text': text})
            self.room._prepare_message('participation', self.room._message_facts())
            await asyncio.sleep(0)
            self.assertEqual(prepare.call_args.args[2], (text,))

    async def test_changed_agenda_discards_completed_variant(self):
        with patch('meebo.room.prepare_spoken', AsyncMock(return_value='stale agenda')):
            self.room._prepare_message('drift', self.room._message_facts())
            await asyncio.sleep(0)
            self.room.meeting.agenda = '1. New topic, 10 min'
            self.assertIn(self.room._message('drift'), LINES['drift'])

    async def test_pause_cancels_background_and_resume_prepares_fresh(self):
        with patch('meebo.room.prepare_spoken', AsyncMock(side_effect=lambda *a: None)):
            self.room._prepare_message('drift', Facts())
            task = self.room._messages['drift'][1]
            await self.room.set_paused(True)
            await asyncio.sleep(0)
            self.assertTrue(task.cancelled())
            self.assertEqual(self.room._messages, {})
            self.room._prepare_message('drift', Facts())
            self.assertEqual(self.room._messages, {})
            await self.room.set_paused(False)
            self.room._prepare_message('drift', Facts())
            self.assertIn('drift', self.room._messages)

    async def test_mute_during_tts_prevents_playback(self):
        play = AsyncMock()
        self.room.device = SimpleNamespace(closed=False, streams=lambda pcm: True, play=play)
        async def mute_during_tts(text):
            self.room.muted = True
            return b'\0\0' * 100
        with patch('meebo.room.speak_pcm', mute_during_tts):
            self.assertFalse(await self.room.nudge('air', 'Air warning', 'AIR', essential=True))
        await asyncio.sleep(0)
        play.assert_not_awaited()
        self.assertFalse(self.room.meeting.nudges[-1]['spoken'])

    async def test_warm_only_eight_bank_clips_and_six_names(self):
        self.room.phase = 'idle'
        link = SimpleNamespace(id='box', closed=False, cache=AsyncMock(), info={})
        self.room.device = link
        with patch.object(self.room, 'current_event', return_value={'invitees': [str(i) for i in range(12)]}), patch('meebo.room.speak_pcm', AsyncMock(return_value=b'pcm')) as speak:
            await self.room._warm_audio(link)
        self.assertEqual(speak.await_count, 14)
        self.assertEqual([c.args[0] for c in speak.call_args_list[:8]], warm_texts())
        self.assertTrue(link.info['audio_warmed'])
