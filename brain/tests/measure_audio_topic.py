"""Synthetic audio evaluation. Run from brain, preferably on the deployment VM.

python tests/measure_audio_topic.py tests/results/gemini-audio.json
No transcript is sent to Gemini. Rolling results simulate the existing score smoother;
they are not a substitute for the subsequent real-time Room replay.
"""
import asyncio
import json
import math
from pathlib import Path
import statistics
import sys
import time

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audio_topic_candidate as audio_topic

TITLE = "Junction Hackathon project discussions"
AGENDA = "Build and demo Meebo: firmware, connectivity, enclosure, challenges and next steps."


async def main():
    root = Path(__file__).parent
    pcm = (root / "fixtures/topic-meeting.pcm").read_bytes()
    lines = json.loads((root / "fixtures/topic-meeting.json").read_text())
    output = {"model": audio_topic.MODEL, "question": audio_topic.QUESTION, "snippets": [], "rolling": [], "errors": []}
    async with httpx.AsyncClient(timeout=audio_topic.TIMEOUT_S) as client:
        async def judge(start, end):
            t = time.monotonic()
            try:
                result = await audio_topic.score(client, pcm[int(start*32000)//2*2:int(end*32000)//2*2], TITLE, AGENDA, [])
                return {"start": start, "end": end, "duration_s": round(time.monotonic()-t, 4),
                        "p": result.on_topic, "speech": result.speech}
            except Exception as exc:
                output["errors"].append({"start": start, "end": end, "error": type(exc).__name__,
                    "http_status": exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None})
                return None

        for repeat in range(2):
            for line in lines:
                result = await judge(line["start"], line["end"])
                if result:
                    # A brief aside is off-topic content; the temporal smoother decides
                    # whether it should change the room's status.
                    output["snippets"].append({**result, "repeat": repeat, "text": line["text"],
                        "label": line["label"], "correct": (result["p"] >= .5) == (line["label"] == "on")})
            print(f"snippet repeat {repeat+1} complete", flush=True)
        for window in (8, 10):
            focus, last = None, None
            events = []
            for end in range(4, int(lines[-1]["end"])+1, 2):
                result = await judge(max(0, end-window), end)
                if not result or result["speech"] < .5:
                    continue
                at = end + result["duration_s"]
                focus = result["p"] if focus is None else focus + (result["p"]-focus)*(1-math.exp(-(at-last)/3))
                last = at
                events.append({**result, "at": at, "focus": focus,
                    "status": "on_topic" if focus >= .6 else "drifting" if focus >= .35 else "off_topic"})
            off = next(x["start"] for x in lines if x["label"] == "off")
            back = next(x["start"] for x in lines if x["label"] == "on" and x["start"] > off)
            delay = lambda status, since, until: next((round(x["at"]-since, 3) for x in events if since <= x["at"] < until and x["status"] == status), None)
            output["rolling"].append({"window_s": window, "events": events,
                "off_topic_delay_s": delay("off_topic", off, back),
                "back_on_track_delay_s": delay("on_topic", back, 999),
                "aside_min_focus": min((x["focus"] for x in events if 27 <= x["at"] < 41.66), default=None)})
            print(f"rolling window {window}s complete", flush=True)
    snippets = output["snippets"]
    durations = sorted(x["duration_s"] for x in snippets)
    output["summary"] = {"correct": sum(x["correct"] for x in snippets), "total": len(snippets),
        "errors": len(output["errors"]), "median_request_s": statistics.median(durations) if durations else None,
        "p95_request_s": durations[math.ceil(len(durations)*.95)-1] if durations else None}
    Path(sys.argv[1]).write_text(json.dumps(output, indent=2))
    print(json.dumps({"summary": output["summary"], "rolling": [{k:v for k,v in r.items() if k != "events"} for r in output["rolling"]]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
