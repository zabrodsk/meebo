"""Voice questions must stay within the active meeting and never block live text."""
import asyncio
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from meebo.meeting import Meeting
from meebo.room import DeviceLink, Room
from meebo.stt import Segment


class VoiceRoomTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.room.phase = "meeting"
        self.room.meeting = Meeting(title="Junction", agenda="1. Demo plan, 5 min")
        self.room.env = {"temp_c": 21.5, "rh": 43.0, "t": time.time()}
        self.room.broadcast = AsyncMock()
        self.room.render = AsyncMock()
        self.room.send = AsyncMock()
        self.room._score_line = AsyncMock()
        self.room._kick_topic = Mock()
        self.room.stt = SimpleNamespace(flush=AsyncMock(), close=AsyncMock())
        ws = SimpleNamespace(send_text=AsyncMock(), send_bytes=AsyncMock(), close=AsyncMock())
        self.device = DeviceLink(ws, "test-box")
        self.device.info["cached_audio"] = True
        self.device.play = AsyncMock()
        self.room.device = self.device
        self.pcm = b"\x01\x00" * 1600
        self.answer = AsyncMock(return_value="The room is 21.5 degrees Celsius.")
        self.tts = AsyncMock(return_value=self.pcm)
        self.answer_patch = patch("meebo.room.voice_questions.answer", self.answer)
        self.tts_patch = patch("meebo.room.speak_pcm", self.tts)
        self.answer_patch.start()
        self.tts_patch.start()

    async def asyncTearDown(self):
        self.room.phase = "idle"
        tasks = set(self.room._tasks) | set(self.room._line_tasks)
        voice = getattr(self.room, "_voice_task", None)
        if voice:
            tasks.add(voice)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.answer_patch.stop()
        self.tts_patch.stop()

    def segment(self, text, *, age=0, speaker="speaker_0"):
        return Segment(t=time.time() - age, text=text, runs=[(speaker, text)])

    async def finish_answer(self):
        task = getattr(self.room, "_voice_task", None)
        self.assertIsNotNone(task, "A committed wake question should schedule a reply")
        await asyncio.wait_for(task, .5)

    async def test_full_question_answers_once_from_room_facts_and_streams_new_speech(self):
        await self.room._on_segment(self.segment("Hey Meebo, what's the temperature?"))
        await self.finish_answer()
        self.answer.assert_awaited_once()
        question, facts = self.answer.await_args.args
        self.assertIn("temperature", question.lower())
        self.assertEqual(facts["environment"]["temp_c"], 21.5)
        self.assertEqual(facts["environment"]["rh"], 43.0)
        self.assertEqual(facts["meeting"]["title"], "Junction")
        self.tts.assert_awaited_once_with("The room is 21.5 degrees Celsius.")
        self.device.play.assert_awaited_once_with(self.pcm, stream_new=True)
        self.assertEqual(self.room.voice_query["answer"], "The room is 21.5 degrees Celsius.")

    async def test_wake_phrase_and_question_in_separate_commits(self):
        await self.room._on_segment(self.segment("Hey Meebo."))
        await asyncio.sleep(0)
        self.answer.assert_not_awaited()
        self.tts.assert_not_awaited()
        await self.room._on_segment(self.segment("What's on the agenda?"))
        await self.finish_answer()
        self.answer.assert_awaited_once()
        self.assertIn("agenda", self.answer.await_args.args[0].lower())

    async def test_duplicate_commit_does_not_repeat_a_finished_answer(self):
        question = "Hello Meebo, what's the temperature?"
        await self.room._on_segment(self.segment(question))
        await self.finish_answer()
        self.room.speaking_until = 0  # isolate deduplication from the echo guard
        await self.room._on_segment(self.segment(question))
        await asyncio.sleep(.01)
        self.answer.assert_awaited_once()
        self.device.play.assert_awaited_once()

    async def test_standalone_wake_expires_before_unrelated_later_speech(self):
        with patch("meebo.room.time.monotonic", return_value=1000.0):
            await self.room._on_segment(self.segment("Okay Meebo."))
        with patch("meebo.room.time.monotonic", return_value=1009.0):
            await self.room._on_segment(self.segment("What's the temperature?"))
        await asyncio.sleep(.01)
        self.answer.assert_not_awaited()
        self.device.play.assert_not_awaited()

    async def test_ordinary_mention_does_not_activate(self):
        await self.room._on_segment(self.segment("We should add the phrase 'Hey Meebo' to the demo."))
        await asyncio.sleep(.01)
        self.answer.assert_not_awaited()
        self.tts.assert_not_awaited()

    async def test_idle_paused_muted_stale_and_revised_audio_do_not_activate(self):
        question = "Hey Meebo, what's the temperature?"
        cases = ("idle", "paused", "muted", "stale", "gemini")
        for case in cases:
            with self.subTest(case=case):
                self.room.phase = "idle" if case == "idle" else "meeting"
                self.room.muted = case == "muted"
                self.room.meeting.resume()
                if case == "paused":
                    self.room.meeting.pause()
                seg = self.segment(question, age=30 if case == "stale" else 0,
                                   speaker="voice_0" if case == "gemini" else "speaker_0")
                await self.room._on_segment(seg)
                await asyncio.sleep(.01)
                self.answer.assert_not_awaited()
        self.device.play.assert_not_awaited()

    async def test_slow_answer_does_not_block_transcript_or_topic_callbacks(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def delayed(*args):
            started.set()
            await release.wait()
            return "The room is 21.5 degrees Celsius."

        self.answer.side_effect = delayed
        await asyncio.wait_for(self.room._on_segment(self.segment("Hey Meebo, what's the temperature?")), .1)
        await asyncio.wait_for(started.wait(), .1)
        await asyncio.wait_for(self.room._on_segment(self.segment("The next demo step is connecting the box.")), .1)
        await asyncio.sleep(0)
        self.assertEqual(len(self.room.meeting.segments), 2)
        self.assertEqual(self.room._kick_topic.call_count, 2)
        self.assertEqual(self.room._score_line.await_count, 1)  # Meebo questions are not scored
        self.assertFalse(self.room._voice_task.done())
        release.set()
        await self.finish_answer()

    async def test_only_one_question_runs_while_an_answer_is_pending(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def delayed(*args):
            started.set()
            await release.wait()
            return "The room is 21.5 degrees Celsius."

        self.answer.side_effect = delayed
        await self.room._on_segment(self.segment("Hey Meebo, what's the temperature?"))
        await asyncio.wait_for(started.wait(), .1)
        await self.room._on_segment(self.segment("Hey Meebo, what's the humidity?"))
        await asyncio.sleep(.01)
        self.assertEqual(self.answer.await_count, 1)
        release.set()
        await self.finish_answer()

    async def test_pause_cancels_pending_answer_before_tts(self):
        started = asyncio.Event()

        async def delayed(*args):
            started.set()
            await asyncio.Event().wait()

        self.answer.side_effect = delayed
        await self.room._on_segment(self.segment("Hey Meebo, what's the temperature?"))
        await asyncio.wait_for(started.wait(), .1)
        task = self.room._voice_task
        await asyncio.wait_for(self.room.set_paused(True), .1)
        await asyncio.sleep(0)
        self.assertTrue(task.cancelled())
        self.tts.assert_not_awaited()
        self.device.play.assert_not_awaited()
        await self.room.set_paused(False)
        await asyncio.sleep(.01)
        self.tts.assert_not_awaited()

    async def test_mute_cancels_pending_answer_before_tts(self):
        started = asyncio.Event()

        async def delayed(*args):
            started.set()
            await asyncio.Event().wait()

        self.answer.side_effect = delayed
        await self.room._on_segment(self.segment("Hey Meebo, what's the temperature?"))
        await asyncio.wait_for(started.wait(), .1)
        task = self.room._voice_task
        await self.room.on_device_json(self.device, {"type": "event", "key": "muted", "value": True})
        await asyncio.sleep(0)
        self.assertTrue(self.room.muted)
        self.assertTrue(task.cancelled())
        self.tts.assert_not_awaited()
        self.device.play.assert_not_awaited()

    async def test_pause_during_playback_clears_microphone_suppression(self):
        started = asyncio.Event()

        async def playing(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()

        self.device.play.side_effect = playing
        await self.room._on_segment(self.segment("Hey Meebo, what's the temperature?"))
        await asyncio.wait_for(started.wait(), .1)
        self.assertGreater(self.room.speaking_until, time.time())
        await self.room.set_paused(True)
        await asyncio.sleep(0)
        self.assertTrue(self.room._voice_task.cancelled())
        self.assertEqual(self.room.speaking_until, 0)
        self.assertEqual(self.room._speaking_left, 0)
        self.room.send.assert_any_await({"type": "stop_audio"})

    async def test_wake_timeout_returns_status_to_ready(self):
        with patch("meebo.room.time.monotonic", return_value=1000.0):
            await self.room._on_segment(self.segment("Hey Meebo."))
        with patch("meebo.room.time.monotonic", return_value=1009.0):
            self.room._expire_voice(self.room._voice_epoch)
        self.assertEqual(self.room.voice_query["status"], "ready")
        self.assertFalse(self.room._voice_busy())

    async def test_live_partial_blocks_drift_before_commit_and_answers_once(self):
        text = "Right then hey Meebo what is the temperature?"
        self.room._off_since = time.time() - 5
        self.room._stt_pending.extend(b"microphone audio")
        await self.room._on_partial(text)
        self.assertEqual(self.room._off_since, 0)
        self.assertEqual(self.room._stt_pending, b"microphone audio")
        self.assertNotIn("temperature", " ".join(self.room._talk_tail()))
        self.assertTrue(self.room._screen()[0]["title"].startswith("LISTENING"))
        self.assertFalse(await self.room.nudge("drift", "No!", "OFF TOPIC"))
        await asyncio.sleep(1.05)
        await self.finish_answer()
        self.room.speaking_until = 0
        await self.room._on_partial("")
        seg = self.segment(text)
        await self.room._on_segment(seg)
        await asyncio.sleep(0)
        self.assertTrue(seg.assistant_query)
        self.answer.assert_awaited_once()
        self.room._score_line.assert_not_awaited()

    async def test_unfinished_partial_waits_for_complete_question(self):
        await self.room._on_partial("Hey Meebo what is the")
        self.room._answer_stable_partial(self.room.partial, self.room._voice_epoch)
        self.answer.assert_not_awaited()
        await self.room._on_partial("Hey Meebo what is the humidity?")
        self.room._answer_stable_partial(self.room.partial, self.room._voice_epoch)
        await self.finish_answer()
        self.assertIn("humidity", self.answer.await_args.args[0])

    async def test_empty_partial_without_final_does_not_lose_question(self):
        await self.room._on_partial("Hey Meebo what is the temperature?")
        await self.room._on_partial("")
        await asyncio.sleep(1.05)
        await self.finish_answer()
        self.answer.assert_awaited_once()

    async def test_split_wake_question_is_excluded_from_scoring(self):
        await self.room._on_segment(self.segment("Hey Meebo"))
        seg = self.segment("How much time is left?")
        await self.room._on_segment(seg)
        await self.finish_answer()
        self.assertTrue(seg.assistant_query)
        self.room._score_line.assert_not_awaited()
        self.assertEqual(self.room._talk_tail(), ("", ""))

    async def test_inflight_old_classification_cannot_lower_score_after_wake(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def classify(*args):
            started.set()
            await release.wait()
            return 0.0, "test"
        self.room.meeting.focus = .9
        with patch("meebo.room.llm.topic_score", side_effect=classify):
            task = asyncio.create_task(self.room._topic_check())
            await started.wait()
            await self.room._on_partial("Hey Meebo what is the temperature?")
            release.set()
            await task
        self.assertEqual(self.room.meeting.focus, .9)

    async def test_mute_cancels_live_partial_fallback(self):
        await self.room._on_partial("Hey Meebo what is the temperature?")
        await self.room.on_device_json(self.device, {"type": "event", "key": "muted", "value": True})
        self.assertIsNone(self.room._voice_partial_timer)
        await asyncio.sleep(1.05)
        self.answer.assert_not_awaited()

    async def test_normal_conversation_can_score_after_answer(self):
        await self.room._on_segment(self.segment("Hey Meebo what is the temperature?"))
        await self.finish_answer()
        self.room.speaking_until = 0
        self.room._voice_guard_until = 0
        await self.room._on_segment(self.segment("Now let's discuss football."))
        await asyncio.sleep(0)
        self.assertIn("football", self.room._talk_tail()[1])
        self.room._score_line.assert_awaited_once()

    async def test_screen_animates_voice_stage_and_keeps_clock(self):
        self.room._voice_guard_until = time.monotonic() + 20
        self.room.meeting.focus = .8
        for status, label in (("listening", "LISTENING"), ("thinking", "THINKING"),
                              ("preparing", "THINKING"), ("speaking", "ANSWERING")):
            self.room.voice_query["status"] = status
            frames = []
            for now in (1200, 1201, 1202):
                with patch("meebo.room.time.time", return_value=now):
                    ui, grid = self.room._screen()
                frames.append(ui["title"])
                self.assertTrue(ui["title"].startswith(label))
                self.assertLessEqual(len(ui["title"]), 12)
                self.assertIn("remaining_s", ui)
                self.assertNotIn("score", ui)
                self.assertEqual(grid["mode"], "pulse")
            self.assertEqual(len(set(frames)), 3)
        self.room._voice_guard_until = 0
        self.assertEqual(self.room._screen()[0]["title"], "ON TRACK")
        self.assertEqual(self.room._screen()[0]["score"], self.room.meeting.score())

    async def test_live_wake_renders_acknowledgement_immediately(self):
        await self.room._on_partial("Hey Meebo what's the temperature?")
        await asyncio.sleep(0)
        self.assertEqual(self.room.voice_query["status"], "listening")
        self.room.render.assert_awaited_with(force=True)


if __name__ == "__main__":
    unittest.main()
