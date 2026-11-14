import asyncio
import base64
import io
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import wave

import httpx

from meebo import live_mood


class LiveMoodTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = patch.object(live_mood, "settings", SimpleNamespace(gemini_key="test-key"))
        self.settings.start()
        self.addCleanup(self.settings.stop)

    def client(self, speech=.99, hostility=.01, positive=.1):
        response = httpx.Response(200, json={"answers": {k: {"noul": v} for k, v in
                                 dict(speech=speech, hostility=hostility, positive=positive).items()}},
                                 request=httpx.Request("POST", live_mood.API))
        return SimpleNamespace(post=AsyncMock(return_value=response))

    async def test_hostility_and_calm_are_independent_fresh_judgments(self):
        hot = await live_mood.score(self.client(hostility=.95), b"\x01\0" * 16000)
        calm = await live_mood.score(self.client(hostility=.02), b"\x01\0" * 16000)
        self.assertTrue(hot["heated"])
        self.assertEqual(hot["overall"], "heated")
        self.assertFalse(calm["heated"])
        self.assertEqual(calm["overall"], "calm")
        self.assertFalse(hot["shouting"])
        self.assertNotIn("tension", hot)  # classifier confidence is not severity

    async def test_friendly_excitement_is_not_heated(self):
        out = await live_mood.score(self.client(hostility=.10, positive=.95), b"\0" * 64000)
        self.assertEqual(out["overall"], "positive")
        self.assertFalse(out["heated"])

    async def test_silence_is_quiet_not_calm_or_heated(self):
        out = await live_mood.score(self.client(speech=.01, hostility=.95), b"\0" * 64000)
        self.assertEqual(out["overall"], "quiet")
        self.assertFalse(out["heated"])
        self.assertIn("No clear recent speech", out["summary"])

    async def test_request_sends_inline_16khz_mono_pcm_wav(self):
        client = self.client()
        pcm = b"\x01\0" * 32000
        await live_mood.score(client, pcm)
        body = client.post.await_args.kwargs["json"]
        with wave.open(io.BytesIO(base64.b64decode(body["input"][0]["data"]))) as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (16000, 1, 2))
            self.assertEqual(wav.readframes(32000), pcm)
        self.assertEqual(set(body["questions"]), {"speech", "hostility", "positive"})
        self.assertIn("Loudness alone is not hostility", body["questions"]["hostility"]["instructions"])

    async def test_invalid_probabilities_raise_instead_of_claiming_calm(self):
        for bad in (True, "0.5", -0.1, 1.1, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                await live_mood.score(self.client(hostility=bad), b"\0" * 64000)

    async def test_missing_answers_raise(self):
        response = httpx.Response(200, json={"answers": {}}, request=httpx.Request("POST", live_mood.API))
        with self.assertRaises(KeyError):
            await live_mood.score(SimpleNamespace(post=AsyncMock(return_value=response)), b"\0" * 64000)

    async def test_timeout_cancels_request(self):
        cancelled = asyncio.Event()
        async def stalled(*args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        with patch.object(live_mood, "TIMEOUT_S", .01), self.assertRaises(TimeoutError):
            await live_mood.score(SimpleNamespace(post=stalled), b"\0" * 64000)
        self.assertTrue(cancelled.is_set())

    async def test_missing_key_does_not_send(self):
        client = self.client()
        with patch.object(live_mood, "settings", SimpleNamespace(gemini_key="")), self.assertRaises(ValueError):
            await live_mood.score(client, b"\0" * 64000)
        client.post.assert_not_awaited()
