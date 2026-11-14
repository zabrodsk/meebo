"""Targeted live-classifier check for unrelated media versus legitimate demo examples.

Uses invented text only. Run from brain with an output JSON filename.
"""
import asyncio
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from meebo import llm

CASES = [
    ("movie", "off", "", "Spider-Man is my favourite superhero. Have you seen the new movie? I like the scene where he swings between the buildings."),
    ("football", "off", "", "I was watching the football match last night. It was pretty cool, to be honest. I love football."),
    ("continuation", "off", "We were talking about Spider-Man and his movies, unrelated to the hackathon.", "Yeah, it is so good. I loved that ending. What did you think?"),
    ("actor", "off", "Which actor played Spider-Man best?", "I prefer Tobey Maguire. Andrew Garfield was good too. Who do you like better?"),
    ("demo_example", "on", "We need to rehearse the Meebo demo for the judges.", "Let's use a Spider-Man conversation to test whether Meebo detects an unrelated topic. Measure how quickly the box changes colour, then return to the hardware discussion."),
    ("firmware", "on", "", "The Wi-Fi disconnects when the speaker plays a warning. Let's check the firmware and power supply before the demo."),
    ("enclosure", "on", "", "The second enclosure print finishes in an hour. We should sand the knob hole so we can assemble the Meebo box."),
    ("logistics", "on", "", "Who presents our Meebo demo to the judges? You can do the pitch and I will operate the box and dashboard."),
]


async def main():
    results = []
    for name, expected, context, latest in CASES:
        started = time.monotonic()
        p, source = await llm.topic_score("Junction Hackathon project discussions",
            "Agree what Meebo builds and demos: firmware, connectivity, enclosure, demo plan, challenges and next steps.",
            [], context, latest)
        status = "on" if p >= .6 else "off" if p < .35 else "drifting"
        results.append({"case": name, "expected": expected, "status": status, "score": round(p*100, 1),
            "correct": status == expected, "source": source, "latency_ms": round((time.monotonic()-started)*1000)})
    Path(sys.argv[1]).write_text(json.dumps({"results": results}, indent=2))
    print(json.dumps(results, indent=2))
    if llm._client:
        await llm._client.aclose()
    if not all(x["correct"] for x in results):
        raise SystemExit("A targeted classification failed")


if __name__ == "__main__":
    asyncio.run(main())
