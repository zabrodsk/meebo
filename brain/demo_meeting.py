"""Play a scripted meeting into a running brain, so the manager tab has people, ratings and a leaderboard.

    .venv/bin/python demo_meeting.py [launch|budget|standup|all] [--brain http://127.0.0.1:8765] [--token T] [--gap 3.5]

Lines go in through /api/inject with the emotion Gemini would have heard, so the live on-topic
check (Jev), the nudges and the wrap-up all run for real. Run it next to sim_device.py --no-audio
(or the real box) and watch the Internal tab while it plays. "all" plays the three in a row.
"""

import argparse
import time

import httpx

# (speaker, text, emotion, intensity). Speakers are named after their first line.
MEETINGS = {
    "launch": {
        "title": "Launch sync", "minutes": 15, "agenda": "1. Launch checklist\n2. Who demos on stage",
        "names": {"speaker_0": "Dušan", "speaker_1": "Tomáš", "speaker_2": "Anna"},
        "lines": [
            ("speaker_0", "Let's go through the launch checklist first, firmware is flashed on both boxes.", "calm", .3),
            ("speaker_2", "The landing page is live and the signup form works, I tested it this morning.", "positive", .5),
            ("speaker_1", "Did anyone watch the hockey last night? What a finish in overtime.", "excited", .7),
            ("speaker_1", "And the pizza place downstairs has a new menu, we should go after this.", "laughing", .6),
            ("speaker_0", "Back to the checklist. The open item is the speaker volume on the stage box.", "neutral", .3),
            ("speaker_2", "I can measure the volume in the hall at four and set it from the dashboard.", "positive", .4),
            ("speaker_0", "Great. For the demo, I'll run the box and you narrate the manager view.", "calm", .3),
            ("speaker_1", "Honestly the hockey game was the best thing this week.", "excited", .5),
            ("speaker_2", "So we agree: I do the volume check, Dušan runs the box, Tomáš preps the slides.", "positive", .4),
            ("speaker_0", "Agreed. Slides by five, rehearsal at six, launch checklist is done.", "positive", .5),
        ],
    },
    "budget": {
        "title": "Budget for Q1", "minutes": 20, "agenda": "1. Q1 hardware budget\n2. Cloud costs",
        "names": {"speaker_0": "Petr", "speaker_1": "Anna", "speaker_2": "Tomáš"},
        "lines": [
            ("speaker_0", "We need forty more boxes for the pilot, that is the whole hardware budget for Q1.", "tense", .5),
            ("speaker_0", "And I am not cutting the enclosure quality again, we did that last quarter.", "frustrated", .6),
            ("speaker_1", "Forty boxes at sixty euros is two thousand four hundred, that fits if cloud stays flat.", "calm", .3),
            ("speaker_0", "It will not stay flat, the Gemini bill doubled, everyone keeps ignoring that.", "angry", .7),
            ("speaker_2", "Speaking of bills, my landlord raised the rent again, it's crazy in Prague.", "sad", .4),
            ("speaker_1", "We can cap Gemini to one chunk every ten minutes, that halves the cloud cost.", "positive", .4),
            ("speaker_0", "Fine, but I want that written down, I keep repeating myself in these meetings.", "frustrated", .6),
            ("speaker_1", "Then the plan: forty boxes, Gemini capped, we review cloud cost in February.", "positive", .5),
            ("speaker_0", "Okay. Forty boxes, capped Gemini. Let's close the budget.", "neutral", .3),
        ],
    },
    "standup": {
        "title": "Demo standup", "minutes": 10, "agenda": "1. Demo readiness\n2. Blockers",
        "names": {"speaker_0": "Dušan", "speaker_1": "Tomáš", "speaker_2": "Anna", "speaker_3": "Petr"},
        "lines": [
            ("speaker_1", "Demo readiness: the manager tab is built and the sim meeting fills it.", "positive", .5),
            ("speaker_0", "The box reconnects after a WiFi drop in under five seconds now.", "calm", .3),
            ("speaker_2", "Blocker: the stage has no ethernet, we need the hotspot as a backup.", "neutral", .3),
            ("speaker_3", "I can bring my phone as the hotspot, it has unlimited data.", "positive", .4),
            ("speaker_1", "Then readiness is green once the hotspot is tested with the box.", "positive", .4),
            ("speaker_3", "Did you see the new keyboard I bought? Mechanical, very loud switches.", "excited", .6),
            ("speaker_2", "Let's test the hotspot right after this, before the doors open.", "calm", .3),
            ("speaker_0", "Good. No other blockers, we're ready for the demo.", "positive", .5),
        ],
    },
}


def play(c: httpx.Client, q: dict, key: str, gap: float) -> None:
    script = MEETINGS[key]
    print(f"== {script['title']}")
    c.post("/api/meeting/start", params=q, json={k: script[k] for k in ("title", "agenda", "minutes")}
           | {"invitees": list(dict.fromkeys(script["names"].values()))}).raise_for_status()
    mid = c.get("/api/state", params=q).json()["meeting"]["id"]
    named = set()
    for spk, text, emotion, intensity in script["lines"]:
        c.post("/api/inject", params=q, json={"text": text, "speaker": spk, "emotion": emotion, "intensity": intensity}).raise_for_status()
        if spk not in named:
            named.add(spk)
            c.post("/api/meeting/speaker", params=q, json={"meeting_id": mid, "speaker_id": spk, "name": script["names"][spk]})
        print(f"  {script['names'][spk]}: {text}")
        time.sleep(gap)  # a fresh on-topic check per line (MEEBO_DRIFT_EVERY_S is 3 s)
    c.post("/api/meeting/end", params=q).raise_for_status()
    # The wrap-up (LLM) is written after the meeting ends; wait for it before the next one starts.
    for _ in range(60):
        h = c.get("/api/state", params=q).json()["history"]
        if h and h[-1]["id"] == mid:
            break
        time.sleep(1)
    m = c.get("/api/state", params=q).json()["meeting"] or {}
    for x in m.get("speaker_stats") or []:
        print(f"  -> {x['name']:<8} {x['rating']:>3}  {x['tag']:<12} {x['why']}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("meeting", nargs="?", default="launch", choices=[*MEETINGS, "all"])
    p.add_argument("--brain", default="http://127.0.0.1:8765")
    p.add_argument("--token", default="")
    p.add_argument("--gap", type=float, default=3.5, help="seconds between lines")
    a = p.parse_args()
    q = {"token": a.token} if a.token else {}
    with httpx.Client(base_url=a.brain, timeout=30) as c:
        for key in MEETINGS if a.meeting == "all" else [a.meeting]:
            play(c, q, key, a.gap)


if __name__ == "__main__":
    main()
