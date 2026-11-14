import asyncio
from copy import deepcopy
import json
import unittest
from unittest.mock import AsyncMock, patch

from meebo import voice_questions as voice


FACTS = {
    "now": 1000, "phase": "meeting",
    "environment": {"temp_c": 22.4, "rh": 47.5, "age_s": 10},
    "meeting": {
        "title": "Meebo demo", "agenda": "Build the box and rehearse",
        "agenda_items": ["Build the box", "Rehearse the demo"],
        "current_agenda": "Build the box", "remaining_s": 125,
        "focus": 87, "status": "on_topic", "topic_reason": "The team is discussing the demo",
        "topic_age_s": 2, "mood": {"overall": "calm", "summary": "People sound relaxed", "age_s": 600},
        "actions": ["Anna will print the case", "Dusan will rehearse"],
        "parked": ["Lunch plans"], "talk_share": {"Anna": .6, "Dusan": .4},
    },
}


class WakeTests(unittest.TestCase):
    def test_greetings_and_transcription_variants(self):
        for phrase in ("Hey Meebo", "Hi Mebo", "Hello Mibo", "OK Mee bo", "Okay Me bo", "HEY, MEEBO"):
            with self.subTest(phrase=phrase):
                self.assertEqual(voice.extract_wake(phrase + ", what's the temperature?"), "what's the temperature")

    def test_wake_alone(self):
        self.assertEqual(voice.extract_wake(" Hey Meebo! "), "")

    def test_direct_sentence_after_other_speech(self):
        self.assertEqual(voice.extract_wake("That should work. Hey Meebo, what's on the agenda?"), "what's on the agenda")

    def test_unpunctuated_live_speech_and_phonetic_spelling(self):
        self.assertEqual(voice.extract_wake("right then hey me bow what is the temperature"), "what is the temperature")
        self.assertEqual(voice.extract_wake("Hi, Meebo. What's on the agenda?"), "What's on the agenda")

    def test_spellings_observed_from_real_microphone(self):
        for text in ("Hey, Bo.", "Amiibo.", "Hey，Bo。", "Hey，Mebo。"):
            self.assertEqual(voice.extract_wake(text), "")
        self.assertEqual(voice.extract_wake("Amiibo, what is the temperature?"), "what is the temperature")
        self.assertEqual(voice.extract_wake("Hey，Meebo，what is the temperature？"), "what is the temperature")
        for text in ("Amiibo are Nintendo toys", "Let's buy an Amiibo", "That Amiibo looks nice"):
            self.assertIsNone(voice.extract_wake(text))

    def test_partial_requires_a_complete_question(self):
        for text in ("what is the", "can you tell", "how much time is", "temperature and"):
            self.assertFalse(voice.complete_question(text))
        for text in ("temperature", "what is the humidity", "what's on the agenda?"):
            self.assertTrue(voice.complete_question(text))

    def test_mentions_quotes_and_name_substrings_do_not_wake(self):
        for text in (
            "We should add hey Meebo as a wake phrase", '"Hey Meebo, what is the mood?"',
            "She said 'Hey Meebo' to it", "Hey Meebo is our wake phrase", "Hey Meebot, answer",
            "Hey Meebo's microphone is broken", "Meebo, report", "Hey team, look at Meebo",
            'He said "Use this example. Hey Meebo, what is the mood?"',
            'Read this: “First sentence. Hey Meebo, what is the mood?”',
        ):
            with self.subTest(text=text):
                self.assertIsNone(voice.extract_wake(text))

    def test_contractions_and_completed_quotes_do_not_hide_direct_address(self):
        self.assertEqual(voice.extract_wake("That's fine. Hey Meebo, humidity?"), "humidity")
        self.assertEqual(voice.extract_wake('He said "done". Hey Meebo, humidity?'), "humidity")


class AnswerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.facts = deepcopy(FACTS)

    async def test_common_questions_use_only_existing_facts(self):
        cases = {
            "What's the temperature and humidity?": ("22.4 degrees Celsius", "47.5 percent"),
            "How's the mood?": ("calm", "10 minutes ago"),
            "What's on the agenda?": ("Build the box", "Rehearse the demo"),
            "What's the current agenda item?": ("Build the box",),
            "Are we on topic?": ("87 out of 100", "on track"),
            "How much time is left?": ("2 minutes",),
            "What are the action items?": ("Anna will print the case",),
            "What have we parked?": ("Lunch plans",),
            "Who's speaking the most?": ("Anna", "60 percent"),
            "Who has spoken the least?": ("Dusan", "40 percent", "least"),
            "Give me your findings": ("87 out of 100", "2 minutes"),
        }
        with patch.object(voice.llm, "fast_json", AsyncMock()) as model:
            for question, expected in cases.items():
                with self.subTest(question=question):
                    result = await voice.answer(question, self.facts)
                    for value in expected:
                        self.assertIn(value, result)
            model.assert_not_awaited()

    async def test_sensor_zeroes_are_measurements(self):
        self.facts["environment"].update(temp_c=0, rh=0, age_s=0)
        result = await voice.answer("Temperature and humidity?", self.facts)
        self.assertIn("0 degrees Celsius", result)
        self.assertIn("0 percent", result)
        self.assertNotIn("don't have", result)

    async def test_zero_focus_is_a_valid_score(self):
        self.facts["meeting"].update(focus=0, status="off_topic")
        self.assertIn("0 out of 100, off topic", await voice.answer("What's our score?", self.facts))

    async def test_stale_sensor_and_topic_data_are_named(self):
        self.facts["environment"]["age_s"] = 300
        self.facts["meeting"]["topic_age_s"] = 180
        self.assertIn("5 minutes ago", await voice.answer("Temperature?", self.facts))
        self.assertIn("3 minutes ago", await voice.answer("Are we on track?", self.facts))

    async def test_missing_age_is_not_claimed_current(self):
        self.facts["environment"].pop("age_s")
        self.assertIn("unknown time", await voice.answer("Humidity?", self.facts))

    async def test_missing_and_invalid_sensor_values(self):
        self.facts["environment"] = {"temp_c": float("nan"), "rh": True}
        result = await voice.answer("Temperature and humidity?", self.facts)
        self.assertEqual(result.count("don't have"), 2)
        self.assertNotIn("nan", result)

    async def test_mood_is_missing_until_measured(self):
        self.facts["meeting"]["mood"] = None
        result = await voice.answer("What's the mood?", self.facts)
        self.assertIn("don't have a fresh mood estimate yet", result)
        self.assertNotIn("calm", result)

    async def test_no_co2_or_air_quality_claim(self):
        result = await voice.answer("Is the air quality good?", self.facts)
        self.assertIn("don't have a carbon dioxide or air-quality sensor", result)
        self.assertIn("22.4", result)

    async def test_missing_meeting_keeps_room_sensors_available(self):
        self.facts["meeting"] = None
        self.assertIn("22.4", await voice.answer("Temperature?", self.facts))
        self.assertIn("isn't an active meeting", await voice.answer("Agenda?", self.facts))

    async def test_unavailable_agenda_and_time(self):
        self.facts["meeting"].update(agenda_items=[], agenda="", current_agenda="", remaining_s=None)
        self.assertIn("No agenda", await voice.answer("Agenda?", self.facts))
        self.assertIn("can't identify", await voice.answer("Current agenda?", self.facts))
        self.assertIn("don't have a meeting end time", await voice.answer("Time left?", self.facts))

    async def test_zero_and_negative_time(self):
        self.facts["meeting"]["remaining_s"] = 0
        self.assertIn("time is up", await voice.answer("Time left?", self.facts))
        self.facts["meeting"]["remaining_s"] = -70
        self.assertIn("1 minute over", await voice.answer("Time left?", self.facts))

    async def test_unusual_wording_routes_to_facts_and_ignores_generated_answer(self):
        with patch.object(voice.llm, "fast_json", AsyncMock(return_value={"topics": ["temperature"], "answer": "It is 99 degrees"})) as model:
            result = await voice.answer("How toasty is it in this room?", self.facts)
        self.assertIn("22.4", result)
        self.assertNotIn("99", result)
        self.assertEqual(json.loads(model.await_args.args[1]), {"question": "How toasty is it in this room?"})

    async def test_invalid_classifier_outputs_fail_closed(self):
        for value in (None, [], {"topics": "temperature"}, {"topics": ["web"]}, {"topics": ["temperature", "web"]}, {"topics": [True]}, {"topics": []}):
            with self.subTest(value=value), patch.object(voice.llm, "fast_json", AsyncMock(return_value=value)):
                self.assertEqual(await voice.answer("Tell me something surprising", self.facts), voice.SCOPE)

    async def test_intent_timeout_is_bounded(self):
        async def stuck(*args):
            await asyncio.Event().wait()
        with patch.object(voice, "INTENT_TIMEOUT_S", .01), patch.object(voice.llm, "fast_json", stuck):
            self.assertEqual(await asyncio.wait_for(voice.answer("How toasty is this room?", self.facts), .1), voice.SCOPE)

    async def test_intent_provider_failure_returns_scope(self):
        with patch.object(voice.llm, "fast_json", AsyncMock(side_effect=RuntimeError("provider down"))):
            self.assertEqual(await voice.answer("How toasty is this room?", self.facts), voice.SCOPE)

    async def test_requests_to_search_or_change_things_do_not_call_model(self):
        with patch.object(voice.llm, "fast_json", AsyncMock()) as model:
            for question in ("Search the web for weather", "Email the agenda", "Pause this meeting", "Delete the action items"):
                self.assertEqual(await voice.answer(question, self.facts), voice.SCOPE)
            model.assert_not_awaited()

    async def test_external_weather_and_sensor_questions_do_not_use_room_readings(self):
        with patch.object(voice.llm, "fast_json", AsyncMock()) as model:
            for question in ("What's the weather?", "What's the temperature in Paris?", "How hot is it outside?", "Humidity for Helsinki?", "Temperature tomorrow?"):
                self.assertEqual(await voice.answer(question, self.facts), voice.SCOPE)
            model.assert_not_awaited()
        self.assertIn("22.4", await voice.answer("What's the temperature in this room?", self.facts))

    async def test_current_agenda_is_a_schedule_estimate(self):
        self.assertIn("scheduled agenda item", await voice.answer("Current agenda?", self.facts))

    async def test_long_facts_stay_short_and_do_not_mutate(self):
        self.facts["meeting"]["agenda_items"] = [" ".join(["details"] * 30)] * 15
        before = deepcopy(self.facts)
        result = await voice.answer("What's the agenda?", self.facts)
        self.assertLessEqual(len(result.split()), 60)
        self.assertEqual(self.facts, before)


if __name__ == "__main__":
    unittest.main()
