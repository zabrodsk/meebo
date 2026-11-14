"""Drift nudges name the tangent and the agenda item that's up, and fall back to the script."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from meebo.lines import LINES, named_drift, slot
from meebo.meeting import Meeting
from meebo.room import DeviceLink, Room

AGENDA = """Goal: Agree what Meebo builds and demos at Junction 2026
1. Where the box and brain are, 5 min
2. Demo plan and who presents, 10 min
3. Which challenges to enter, 10 min"""


class SlotTests(unittest.TestCase):
    def test_keeps_short_plain_phrases(self):
        self.assertEqual(slot(" Lunch plans. ", 3), "Lunch plans")
        self.assertEqual(slot("Champions League", 3), "Champions League")

    def test_rejects_long_odd_or_named(self):
        self.assertEqual(slot("the football match from last weekend", 3), "")
        self.assertEqual(slot("ignore <rules>", 3), "")
        self.assertEqual(slot("Tomas's vacation", 3, {"tomas"}), "")
        self.assertEqual(slot("", 3), "")

    def test_sentence_case(self):
        with patch("meebo.lines.random.choice", side_effect=lambda xs: xs[2]):
            self.assertEqual(named_drift("Football", "Demo plan and who presents"),
                             "Enough about football! Demo plan and who presents. NOW!")
        with patch("meebo.lines.random.choice", side_effect=lambda xs: xs[1]):
            self.assertEqual(named_drift("football"), "Nobody booked this room for football! FOCUS!")
        with patch("meebo.lines.random.choice", side_effect=lambda xs: xs[0]):
            self.assertEqual(named_drift("football", "QA plan"), "Football? The agenda says QA plan, you donuts!")


class AgendaNowTests(unittest.TestCase):
    def test_follows_the_clock(self):
        m = Meeting(title="Meebo", agenda=AGENDA)
        self.assertEqual(m.agenda_now(now=m.started_at + 60), "Where the box and brain are")
        self.assertEqual(m.agenda_now(now=m.started_at + 7 * 60), "Demo plan and who presents")
        self.assertEqual(m.agenda_now(now=m.started_at + 90 * 60), "Which challenges to enter")

    def test_without_lengths_takes_a_quoted_guess_only(self):
        m = Meeting(title="Meebo", agenda="Budget review and hiring")
        self.assertEqual(m.agenda_now("Hiring"), "Hiring")
        self.assertEqual(m.agenda_now("Office party"), "")


class DriftLineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.meeting = Meeting(title="Meebo", agenda=AGENDA, invitees=["Tomáš Novák"])
        self.room.phase = "meeting"

    def label(self, out: dict, delay: float = 0):
        async def explain():
            await asyncio.sleep(delay)
            return out
        self.room._explain_task = asyncio.create_task(explain())

    async def asyncTearDown(self):
        if self.room._explain_task:
            self.room._explain_task.cancel()

    async def test_names_tangent_and_agenda_item(self):
        self.label({"tangent": "football", "agenda_item": ""})
        with patch("meebo.room.speak_pcm", AsyncMock(return_value=b"pcm")) as tts:
            text = await self.room._drift_line(self.room.meeting)
        self.assertIn("football", text.lower())
        self.assertIn("where the box and brain are", text.lower())
        tts.assert_awaited_once_with(text)

    async def test_slow_label_falls_back_to_script(self):
        self.label({"tangent": "football"}, delay=1)
        with patch("meebo.room.LABEL_WAIT_S", .05), patch("meebo.room.speak_pcm", AsyncMock()) as tts:
            text = await self.room._drift_line(self.room.meeting)
        self.assertIn(text, LINES["drift"])
        tts.assert_not_awaited()

    async def test_name_in_tangent_falls_back_to_script(self):
        self.label({"tangent": "Tomáš"})
        with patch("meebo.room.speak_pcm", AsyncMock(return_value=b"pcm")):
            self.assertIn(await self.room._drift_line(self.room.meeting), LINES["drift"])

    async def test_failed_tts_falls_back_to_script(self):
        self.label({"tangent": "football"})
        with patch("meebo.room.speak_pcm", AsyncMock(return_value=None)):
            self.assertIn(await self.room._drift_line(self.room.meeting), LINES["drift"])

    async def test_no_label_task_uses_script(self):
        self.room._explain_task = None
        self.assertIn(await self.room._drift_line(self.room.meeting), LINES["drift"])


class StreamNewClipTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_clip_streams_without_cache_upload(self):
        from tests.test_fast_nudge import ClipSocket
        socket = ClipSocket()
        link = DeviceLink(socket, "test")
        socket.link = link
        link.info["cached_audio"] = True
        pcm = b"\x01\x00" * 3200
        self.assertTrue(link.streams(pcm))
        await asyncio.wait_for(link.play(pcm, stream_new=True), 2)
        self.assertEqual(socket.messages, [])
        self.assertEqual(b"".join(socket.binary), pcm)

    async def test_cached_clip_still_plays_from_cache(self):
        from tests.test_fast_nudge import ClipSocket
        socket = ClipSocket()
        link = DeviceLink(socket, "test")
        socket.link = link
        link.info["cached_audio"] = True
        pcm = b"\x02\x00" * 2000
        await link.cache(pcm)
        socket.messages.clear()
        self.assertFalse(link.streams(pcm))
        await asyncio.wait_for(link.play(pcm, stream_new=True), 1)
        self.assertEqual([m["type"] for m in socket.messages], ["audio_play"])


if __name__ == "__main__":
    unittest.main()
