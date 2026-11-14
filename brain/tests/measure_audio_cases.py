"""Paired held-out text/audio checks, including demo traps and Czech.

Generates synthetic fixture speech through the existing ElevenLabs account, caches PCM,
then compares direct audio decisions with the existing text scorer on the exact script.
The text baseline has perfect transcription, so this measures classification, not STT.
"""
import asyncio
import json
from pathlib import Path
import sys
import time

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audio_topic_candidate as audio_topic
from meebo import llm
from meebo.config import settings
from measure_audio_topic import TITLE, AGENDA


async def main():
    root = Path(__file__).parent
    cases = json.loads((root / "fixtures/audio-topic-cases.json").read_text())
    folder = root / "fixtures/audio-topic-cases"
    folder.mkdir(exist_ok=True)
    results = []
    async with httpx.AsyncClient(timeout=30) as client:
        for case in cases:
            path = folder / (case["id"] + ".pcm")
            if not path.exists():
                response = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{settings.voice_id or 'JBFqnCBsd6RMkjVDRZzb'}",
                    params={"output_format": "pcm_16000"},
                    headers={"xi-api-key": settings.elevenlabs_key},
                    json={"text": case["text"], "model_id": settings.tts_model},
                )
                response.raise_for_status()
                path.write_bytes(response.content)
            for repeat in range(2):
                started = time.monotonic()
                judgment = await audio_topic.score(client, path.read_bytes(), TITLE, AGENDA, [])
                elapsed = time.monotonic() - started
                p, source = await llm.topic_score(TITLE, AGENDA, [], "", case["text"])
                expected = case["label"] == "on"
                results.append({**case, "repeat": repeat, "audio_p": judgment.on_topic,
                    "speech": judgment.speech, "audio_s": elapsed, "text_p": p, "text_source": source,
                    "audio_correct": (judgment.on_topic >= .5) == expected,
                    "text_correct": (p >= .5) == expected})
            print(case["id"], "done", flush=True)
    summary = {"total": len(results), "audio_correct": sum(x["audio_correct"] for x in results),
               "text_correct": sum(x["text_correct"] for x in results)}
    Path(sys.argv[1]).write_text(json.dumps({"summary": summary, "question": audio_topic.QUESTION, "results": results}, indent=2))
    print(json.dumps(summary), flush=True)
    if llm._client:
        await llm._client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
