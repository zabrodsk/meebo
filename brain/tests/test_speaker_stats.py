import time
import unittest

from meebo import insights
from meebo.meeting import Meeting
from meebo.room import Room
from meebo.stt import Segment


def line(t, spk, text, emotion="", on_topic=None):
    return Segment(t=t, text=text, talk={spk: len(text.split()) / 2.8}, runs=[(spk, text)], emotion=emotion, on_topic=on_topic)


class SpeakerStatsTests(unittest.TestCase):
    def setUp(self):
        self.m = Meeting(title="Budget", people=3)
        self.m.segments = [
            line(10, "speaker_0", "The Q1 budget needs another forty thousand for the launch", "positive", .95),
            line(20, "speaker_1", "Did anyone watch the football last night, what a game", "laughing", .05),
            line(30, "speaker_0", "Back to the budget, I propose we cut travel to fund it", "calm", .9),
            line(40, "speaker_2", "Fine", "angry", .6),
        ]
        self.m.speaker_names = {"speaker_0": "Dusan", "speaker_1": "Tomas"}

    def test_on_topic_is_word_weighted_over_a_persons_lines(self):
        stats = {x["name"]: x for x in self.m.speaker_stats()}
        self.assertAlmostEqual(stats["Dusan"]["on_topic"], .925, places=2)
        self.assertAlmostEqual(stats["Tomas"]["on_topic"], .05)
        self.assertIsNone(Meeting(title="x", segments=[line(5, "speaker_0", "hi")]).speaker_stats()[0]["on_topic"])

    def test_ranking_and_reasons(self):
        stats = self.m.speaker_stats()
        self.assertEqual([x["name"] for x in stats][0], "Dusan")
        self.assertEqual(stats[0]["tag"], "Most value")
        self.assertIn("on the agenda", stats[0]["why"])
        tomas = next(x for x in stats if x["name"] == "Tomas")
        self.assertEqual(tomas["tag"], "Drifted off")
        third = next(x for x in stats if x["name"] == "Speaker 3")
        self.assertFalse(third["named"])
        self.assertEqual(third["tag"], "Heated")

    def test_leaderboard_counts_named_people_across_meetings(self):
        room = Room()
        stats = self.m.speaker_stats()
        room.history = [{"speaker_stats": stats}, {"speaker_stats": stats}]
        board = room.leaderboard()
        self.assertEqual([p["name"] for p in board], ["Dusan", "Tomas"])
        self.assertEqual(board[0]["meetings"], 2)
        self.assertEqual(board[0]["best"], 2)


if __name__ == "__main__":
    unittest.main()


class MeetingScoreTests(unittest.TestCase):
    def meeting(self, minutes_in, planned=30, on_topic=.2):
        m = Meeting(title="Budget", minutes=planned, people=2, started_at=1000)
        m.segments = [line(1001, "speaker_0", "We need more boxes", on_topic=on_topic)]
        m.focus_s, m.focus_span_s = on_topic * 60, 60
        m.ended_at = 1000 + minutes_in * 60
        return m

    def test_a_short_tangent_moves_the_score_by_its_share_of_the_planned_time(self):
        early, late = self.meeting(3), self.meeting(30)
        self.assertGreater(early.score_parts()["on_topic"], .7)  # 3 of 30 minutes seen: mostly the prior
        self.assertAlmostEqual(late.score_parts()["on_topic"], .2)
        self.assertGreater(early.score(), late.score())

    def test_running_over_costs(self):
        self.assertEqual(self.meeting(30).on_time(), 1.0)
        self.assertAlmostEqual(self.meeting(36).on_time(), .6)
        self.assertEqual(self.meeting(60).on_time(), 0.0)

    def test_the_organizer_owns_the_score_and_attendees_carry_it(self):
        now = 100 * 86400
        base = {"title": "Status", "minutes_actual": 30, "minutes_planned": 30}
        bad = {"on_topic": .8, "balance": .8, "tone": .8, "on_time": .2}
        history = [{**base, "id": "a", "started_at": now - 3600, "score": 50, "organizer": "Petr Novák", "invitees": ["Ondra", "Petr"], "score_parts": bad},
                   {**base, "id": "b", "started_at": now - 7200, "score": 60, "organizer": "Petr", "invitees": ["ondra", "Eva"], "score_parts": bad},
                   {**base, "id": "c", "started_at": now - 9000, "title": "Design", "score": 90, "organizer": "Eva", "invitees": ["Ondřej", "Klára"],
                    "score_parts": {"on_topic": .9, "balance": .9, "tone": .9, "on_time": 1}}]
        o = insights.overview(history, days=7, now=now)
        people = {p["key"]: p for p in o["people"]}
        self.assertEqual((people["petr"]["organized"], people["petr"]["org_score"], people["petr"]["org_weakness"]), (2, 55, "Runs over"))
        self.assertEqual((people["ondra"]["attended"], people["ondra"]["att_score"], people["ondra"]["lost_hours"]), (2, 55, 1.0))
        self.assertEqual(o["meetings"][0]["attendees"], ["ondra"])  # Petr organized it, so he isn't an attendee
        self.assertEqual(o["series"][0]["title"], "Status")
        self.assertEqual(o["series"][0]["weakness"], "Runs over")
        self.assertEqual(o["kpis"]["bad"], 2)
