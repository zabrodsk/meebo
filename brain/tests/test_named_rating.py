import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from meebo.meeting import Meeting
from meebo.room import Room
from meebo.stt import Segment
from meebo.speaker_names import infer_context


class ContextNamesTests(unittest.IsolatedAsyncioTestCase):
    async def test_requires_evidence_and_respects_manual_names(self):
        turns = [{"speaker_id": "speaker_0", "text": "Tomas, explain your firmware fix."},
                 {"speaker_id": "speaker_1", "text": "Yes, I fixed the WiFi retry loop."}]
        item = {"speaker_id": "speaker_1", "name": "Tomas", "confidence": .99, "evidence": [0, 1]}
        with patch("meebo.llm.fast_json", AsyncMock(return_value={"assignments": [item]})):
            self.assertEqual(await infer_context(turns, ["Tomas"], {}), {"speaker_1": "Tomas"})
            self.assertEqual(await infer_context(turns, ["Tomas"], {"speaker_1": "Anna"}), {})
            short = [turns[0], {"speaker_id": "speaker_1", "text": "Yes."}]
            self.assertEqual(await infer_context(short, ["Tomas"], {}), {})
            mention = [{"speaker_id": "speaker_0", "text": "Tomas sent the design yesterday."}, turns[1]]
            self.assertEqual(await infer_context(mention, ["Tomas"], {}), {})
        for update in [{"evidence": [0]}, {"evidence": [99]}, {"name": "Peter"}, {"confidence": .6}, {"speaker_id": "speaker_9"}]:
            with patch("meebo.llm.fast_json", AsyncMock(return_value={"assignments": [{**item, **update}]})):
                self.assertEqual(await infer_context(turns, [], {}), {})

    async def test_malformed_or_unavailable_model_abstains(self):
        for value in [None, {}, {"assignments": None}, {"assignments": [1]}]:
            with patch("meebo.llm.fast_json", AsyncMock(return_value=value)):
                self.assertEqual(await infer_context([], [], {}), {})
        with patch("meebo.llm.fast_json", AsyncMock(side_effect=TimeoutError)):
            self.assertEqual(await infer_context([], [], {}), {})


class NamedRatingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.room = Room()
        self.m = Meeting(title="Meebo", people=2, invitees=["Dusan", "Tomas"])
        self.m.segments = [Segment(t=1, text="Hello", runs=[("speaker_0", "Hello"), ("speaker_1", "Hello")])]
        self.m.speaker_names = {"speaker_0": "Dusan", "speaker_1": "Tomas"}
        self.room.meeting, self.room.phase = self.m, "rating"
        self.room._infer_names = AsyncMock()
        self.room._rating_say = AsyncMock()
        self.room.send = AsyncMock()
        self.room.render = AsyncMock()
        self.room.broadcast = AsyncMock()
        self.room._save = Mock()

    async def asyncTearDown(self):
        self.room._cancel_rating()
        await asyncio.gather(*self.room._tasks, return_exceptions=True)

    async def test_named_prompts_acknowledgements_and_finish(self):
        await self.room._prepare_ratings(self.m)
        self.assertEqual(self.m.rating_people, ["Dusan", "Tomas"])
        self.assertEqual(self.room._rating_msg(self.m)["prompt"], "Dusan, SCORE")
        self.assertTrue(await self.room.add_rating(4))
        self.assertFalse(await self.room.add_rating(1))  # double press before next prompt
        await self.room._rating_task
        self.assertEqual(self.room._rating_msg(self.m)["prompt"], "Tomas, SCORE")
        self.assertTrue(await self.room.add_rating(5))
        await self.room._rating_task
        self.assertEqual(self.room.phase, "idle")
        self.assertEqual(self.m.named_ratings, [{"name": "Dusan", "score": 4}, {"name": "Tomas", "score": 5}])
        self.assertEqual([c.args[0] for c in self.room._rating_say.await_args_list],
                         ["Dusan, score, please.", "Submitted.", "Tomas, score, please.", "Submitted."])

    async def test_unknown_people_remain_in_queue_and_order_is_frozen(self):
        self.m.speaker_names.pop("speaker_1")
        await self.room._prepare_ratings(self.m)
        self.assertEqual(self.m.rating_people, ["Dusan", "Participant 2"])
        self.m.speaker_names["speaker_1"] = "Tomas"
        self.assertEqual(self.m.rating_people, ["Dusan", "Participant 2"])

    async def test_names_from_old_meeting_cannot_start_rating(self):
        self.room.meeting = Meeting(title="New")
        await self.room._prepare_ratings(self.m)
        self.room._rating_say.assert_not_awaited()

    async def test_skip_cancels_remaining_prompts(self):
        self.m.rating_people = ["Dusan", "Tomas"]
        waiting = asyncio.Event()
        async def say(*args):
            await waiting.wait()
        self.room._rating_say = AsyncMock(side_effect=say)
        await self.room.add_rating(3)
        await asyncio.sleep(0)
        self.room._cancel_rating()
        self.room.phase = "idle"
        await asyncio.gather(self.room._rating_task, return_exceptions=True)
        self.assertEqual(self.room._rating_say.await_count, 1)

    async def test_missing_tts_does_not_block_scoring(self):
        self.room._rating_say = Room._rating_say.__get__(self.room)
        with patch("meebo.room.speak_pcm", AsyncMock(return_value=None)):
            await self.room._prepare_ratings(self.m)
        self.assertFalse(self.room._rating_busy)
        self.assertEqual(self.room.phase, "rating")
