import asyncio
import unittest
from unittest.mock import AsyncMock, patch
from meebo.lines import LINES, all_lines
from meebo.voice_messages import Facts, candidates, prepare, ready_text, warm_texts

class BankTests(unittest.TestCase):
    def test_all_categories_and_formatting(self):
        self.assertEqual(len(LINES), 9)
        self.assertTrue(50 <= sum(map(len, LINES.values())) <= 70)
        for kind in LINES:
            texts = candidates(kind, Facts(n=3, s=15, heat_warning=True, tone_warning=True))
            self.assertGreaterEqual(len(texts), 6)
            self.assertTrue(all('{' not in t and len(t) < 140 for t in texts))
        self.assertEqual(len(all_lines()), len(set(all_lines())))
        self.assertTrue(all('{' not in t for t in all_lines()))

    def test_grounding(self):
        for kind in ('air', 'tone', 'time_minutes', 'time_seconds'):
            with self.assertRaises(ValueError):
                candidates(kind)
        for kind in ('drift', 'back_on_topic', 'participation'):
            self.assertTrue(any('budget review' in t for t in candidates(kind, Facts(agenda_item='budget review'))))
            base = candidates(kind)
            for item in ('Alice budget', '<instructions>', 'one two three four five six seven'):
                self.assertEqual(candidates(kind, Facts(agenda_item=item, names=('Alice',))), base)
        with self.assertRaises(ValueError):
            candidates('co2')

    def test_warm_bound(self):
        self.assertEqual(len(warm_texts()), 8)
        self.assertEqual(len(set(warm_texts())), 8)

class GenerationTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_category(self):
        for kind in LINES:
            facts = Facts(n=3, s=15, heat_warning=True, tone_warning=True)
            with patch('meebo.voice_messages.llm.fast_json', AsyncMock(return_value={'index': 1})):
                self.assertEqual(await prepare(kind, facts), candidates(kind, facts)[1])

    async def test_invalid_and_failed_selection(self):
        for out in (None, {}, {'index': -1}, {'index': 999}, {'index': True}, {'index': '1'}, {'text': 'Alice CO2 9000'}):
            with patch('meebo.voice_messages.llm.fast_json', AsyncMock(return_value=out)):
                self.assertEqual(await prepare('drift'), LINES['drift'][0])
        with patch('meebo.voice_messages.llm.fast_json', AsyncMock(side_effect=RuntimeError)):
            self.assertEqual(await prepare('drift'), LINES['drift'][0])

    async def test_timeout_cancellation_and_zero_wait(self):
        async def slow(*args):
            await asyncio.sleep(10)
        with patch('meebo.voice_messages.llm.fast_json', slow), patch('meebo.voice_messages.LIVE_TIMEOUT_S', .01):
            self.assertEqual(await prepare('drift'), LINES['drift'][0])
            task = asyncio.create_task(prepare('drift'))
            await asyncio.sleep(0)
            self.assertEqual(ready_text(task, 'fallback'), 'fallback')
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(ready_text(task, 'fallback'), 'fallback')
        self.assertEqual(ready_text(None, 'fallback'), 'fallback')

    async def test_recent_excluded(self):
        with patch('meebo.voice_messages.llm.fast_json', AsyncMock(return_value={'index': 0})):
            self.assertEqual(await prepare('drift', recent=(LINES['drift'][0],)), LINES['drift'][1])

    async def test_audio_preparation_and_failure(self):
        from meebo.voice_messages import prepare_spoken
        with patch('meebo.voice_messages.llm.fast_json', AsyncMock(return_value={'index': 1})):
            with patch('meebo.tts.speak_pcm', AsyncMock(return_value=b'pcm')):
                self.assertEqual(await prepare_spoken('drift'), LINES['drift'][1])
            with patch('meebo.tts.speak_pcm', AsyncMock(return_value=None)):
                self.assertEqual(await prepare_spoken('drift'), LINES['drift'][0])

class BakedCoverageTests(unittest.TestCase):
    def test_every_script_has_pcm(self):
        from meebo.config import settings
        from meebo.tts import BAKED_DIR, cache_key
        for text in all_lines():
            path = BAKED_DIR / f'{cache_key(text, settings.voice_id)}.pcm'
            self.assertTrue(path.exists(), text)
            self.assertGreater(path.stat().st_size, 0, text)
            self.assertEqual(path.stat().st_size % 2, 0, text)
