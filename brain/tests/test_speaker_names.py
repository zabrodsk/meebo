import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from meebo.meeting import Meeting
from meebo.speaker_names import introduction
from meebo.stt import Segment
from meebo import server


def segment(speaker, text):
    return Segment(t=1, text=text, runs=[(speaker, text)], talk={speaker: 2})


class NamesTests(unittest.TestCase):
    def setUp(self):
        self.m = Meeting(title="Meebo", invitees=["Dušan", "Tomas", "Anna"])

    def test_introductions_match_accents_and_attendees(self):
        for text, expected in [("Hi, I'm Dusan, I'll do the demo.", "Dušan"),
                               ("My name is Anna.", "Anna"), ("Já jsem Tomas.", "Tomas"),
                               ("Hi everyone, my name is Anna.", "Anna"), ("Ahoj, já jsem Dušan.", "Dušan")]:
            self.assertEqual(introduction(text, self.m.invitees), expected)

    def test_mentions_quotes_and_ambiguous_or_unknown_names_stay_unnamed(self):
        for text in ["Anna fixed it.", "Tomas, what do you think?", "I'm Anna's brother.",
                     'He said "My name is Anna."', "I'm Spider-Man.", "I'm going to ask Tomas."]:
            self.assertIsNone(introduction(text, self.m.invitees), text)
        self.assertIsNone(introduction("I'm Anna.", ["Anna Smith", "Anna Jones"]))
        self.assertEqual(introduction("I'm Anna Smith.", ["Anna Smith", "Anna Jones"]), "Anna Smith")

    def test_late_diarization_names_existing_and_future_lines(self):
        intro = segment("speaker_?", "My name is Dusan.")
        self.m.segments = [intro, segment("speaker_0", "The demo works.")]
        self.assertEqual(self.m.to_json()["transcript"][0]["speaker"], "Unknown")
        intro.runs = [("speaker_0", intro.text)]
        intro.talk = {"speaker_0": 2}
        view = self.m.to_json()
        self.assertEqual([x["speaker"] for x in view["transcript"]], ["Dušan", "Dušan"])
        self.assertEqual(view["talk_share"], {"Dušan": 1})

    def test_corrected_speaker_removes_old_assignment(self):
        intro = segment("speaker_0", "I'm Anna.")
        self.m.segments = [intro, segment("speaker_0", "Hello.")]
        self.m.to_json()
        intro.runs = [("speaker_1", intro.text)]
        self.m.to_json()
        self.assertEqual(self.m.display_name("speaker_0"), "Speaker 1")
        self.assertEqual(self.m.display_name("speaker_1"), "Anna")

    def test_reconnect_does_not_transfer_identity(self):
        self.m.segments = [segment("speaker_0", "I'm Anna."), segment("speaker_0~2", "Hello.")]
        self.m.to_json()
        self.assertEqual(self.m.display_name("speaker_0~2"), "Speaker 1b")

    def test_conflicting_introductions_need_confirmation(self):
        self.m.segments = [segment("speaker_0", "I'm Anna."), segment("speaker_0", "I'm Tomas.")]
        self.m.to_json()
        self.assertEqual(self.m.display_name("speaker_0"), "Speaker 1")
        self.m.speaker_names["speaker_0"] = "Tomas"
        self.assertEqual(self.m.to_json()["transcript"][0]["speaker"], "Tomas")

    def test_merge_preserves_manual_name_and_cannot_cycle(self):
        self.m.speaker_names["speaker_1"] = "Anna"
        self.m.merge_speakers("speaker_1", "speaker_0")
        self.m.merge_speakers("speaker_0", "speaker_1")
        self.assertEqual(self.m.display_name("speaker_1"), "Anna")
        self.m.speaker_names["speaker_2"] = "Tomas"
        self.m.merge_speakers("speaker_2", "speaker_0")
        self.assertEqual(self.m.display_name("speaker_0"), "Speaker 1")


class NameEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_assignment_clear_and_stale_requests(self):
        m = Meeting(title="Meebo", invitees=["Anna"])
        m.segments = [segment("speaker_0", "I'm Anna.")]
        room = SimpleNamespace(meeting=m, phase="meeting", broadcast=AsyncMock())
        with patch.object(server, "room", room), patch.object(server, "_check"):
            body = server.SpeakerNameBody(meeting_id=m.id, speaker_id="speaker_0", name="Tomas")
            await server.name_speaker(body, None)
            self.assertEqual(m.to_json()["transcript"][0]["speaker"], "Tomas")
            body.name = ""
            await server.name_speaker(body, None)
            self.assertEqual(m.to_json()["transcript"][0]["speaker"], "Speaker 1")
            body.meeting_id = "old-meeting"
            with self.assertRaises(HTTPException) as ctx:
                await server.name_speaker(body, None)
            self.assertEqual(ctx.exception.status_code, 409)
            body.meeting_id = m.id
            body.speaker_id = "speaker_99"
            with self.assertRaises(HTTPException) as ctx:
                await server.name_speaker(body, None)
            self.assertEqual(ctx.exception.status_code, 404)
