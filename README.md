# Meebo

**A referee for meetings.** Meebo is a small box on the meeting-room table. It listens to the meeting, keeps a live score the whole room plays to raise, and speaks up out loud when the talk leaves the agenda, while the meeting can still be fixed.

![Meebo](docs/media/hero.png)

[![Watch the Meebo demo](docs/media/thumbnail.png)](docs/media/meebo-demo.mp4)

▶ [Watch the demo video (2 min)](docs/media/meebo-demo.mp4)

Built at Junction 2026 by Team D&T (Dusan Zabrodsky and Tomas Brajer) on the Atech Big Kit (ESP32-S3).

**Print one for your office.** The [office print kit](cad/office/) includes the screw-fastened enclosure, a short corner test, a hardware list and assembly instructions. [Download the STL pack](https://raw.githubusercontent.com/zabrodsk/meebo/main/cad/office/meebo-office-print.zip).

## The problem

Eight people in a one-hour meeting cost a full working day. Companies spend about $25,000 per employee a year on meetings their own people call unnecessary (Rogelberg & Otter.ai, 2022). And when a meeting drifts, nobody wants to be the one who says: we're off track.

AI notetakers write the minutes, but their summary arrives once the meeting is over and it's too late to fix it. **Notetakers write the minutes. Meebo changes the meeting.**

## What Meebo does

| | |
|---|---|
| **Before** | Reads the goal, agenda, invitees and time slot from the calendar event. In the room, the knob confirms the headcount and length, then you start. |
| **During** | Steps in out loud when the room loses focus, and names the tangent and the agenda item that's due: *"Enough about lunch plans! Where the box and brain are. NOW!"* It calls time (*"TIME'S UP!"*), gets quiet people talking when one voice takes over 70% (*"SOMEONE SAY SOMETHING!"*), notices when it gets heated, and praises the room when it's back on topic. The knob parks a tangent or logs an action item. |
| **After** | Explains the score: what pulled it down, and one thing to change next time. Flags meetings that should've been an email. |
| **Over time** | Turns scores into a history: which recurring meetings lose the most hours, which organizers to coach, and whose calendar is full of bad meetings. |

<p>
  <img src="docs/media/prototype.jpg" alt="The real Meebo prototype at Junction" width="49%">
  <img src="docs/media/front.png" alt="Meebo front render" width="49%">
</p>

## The live score

The score is recalculated every second and shown on the box, so when it dips, the team sees it and steers back while there's still time. The organizer owns it, because running the meeting is their job. It's not a rating of the people in the room.

| Part | Points | What it measures |
|---|---|---|
| On topic | 40 | Fit to the agenda (TypeSafe Jev) |
| Balance | 20 | Did everyone in the room get a say |
| Tone | 15 | How heated it got (Gemini, from the audio) |
| On time | 15 | Finishing inside the planned slot |
| Room | 10 | Temperature and humidity |

Under 70 counts as a bad meeting. The final product adds a CO₂ sensor to the room part. The prototype doesn't have one yet.

## The dashboard

**One bad meeting is an incident. A month of them is a pattern.** The manager view shows the meeting score per week, the hours lost in bad meetings, the recurring meetings to fix first, the organizers to coach and the people stuck in low-scoring meetings. The live view shows talk time, on-topic score, mood and everything Meebo said.

<p>
  <img src="docs/media/dashboard_manager.png" alt="Manager dashboard: meetings overview" width="68%">
  <img src="docs/media/dashboard_live.png" alt="Live meeting view: talk time, on topic, mood, what Meebo said" width="30%">
</p>

**Business model:** a box per meeting room, plus a subscription for the scores and history.

## How it's built

No laptop on the table, just power and Wi-Fi.

![Exploded view of Meebo](docs/media/exploded.png)

| | |
|---|---|
| **Atech** ESP32-S3 + 9 modules | Streams the room's audio over Wi-Fi; screen, speaker, knob, RGB keys, light grid, temperature & humidity |
| **ElevenLabs Scribe** v3 Live | Who said what, ~0.7 s after they stop |
| **TypeSafe Jev** | On the agenda or not, in ~170 ms |
| **ElevenLabs voice** | Speaks the nudge from the box |
| **Google Gemini** | How heated the room got, revised transcript |
| **Verda** | The cloud brain runs on a Verda VM |
| **OpenAI Codex** | Designed the printed case and wrote much of our code |

```
[Box: Atech ESP32-S3]  --WiFi WebSocket: 16 kHz PCM + JSON events-->  [Brain: FastAPI on a Verda VM]
  mic, speaker, screen,  <--screen / grid / mode JSON + PCM speech--     |- ElevenLabs Scribe v3 Live (transcript, speakers)
  knob, 2 RGB keys,                                                      |- TypeSafe Jev topic score, OpenAI-compatible fallback
  light grid, temp & RH                                                  |- Gemini (tone/mood, revised transcript)
                                                                         |- ElevenLabs TTS (pcm_16000 nudges, cached)
                                                                         '- React dashboard: live room + manager view
```

**Privacy:** the left key is a hard Mute, enforced on the device, that works with no server connected. Audio streams only during a meeting and isn't stored by default. Speaker labels are matched to invitee names from what people say, so no voiceprints are stored.

| Folder | What's in it |
|---|---|
| [`firmware/`](firmware/) | Atech project (`project.yaml`) and the `meebo` C++ library: audio uplink, PCM playback, soft keys, knob setup and rating, Wi-Fi link with recovery |
| [`brain/`](brain/) | Python/FastAPI server: meeting state machine, STT, topic scoring, live score, nudges, mood, voice questions, calendar (Microsoft Graph), dashboard ([`brain/dashboard`](brain/dashboard)) |
| [`PROTOCOL.md`](PROTOCOL.md) | The wire protocol between the box and the brain |
| [`cad/`](cad/) | [Office enclosure and print guide](cad/office/), plus the [Junction prototype files](cad/out) |
| [`brand/`](brand/) | Logo and the "Meebo Box" font made from the screen's 5×7 pixel font |
| [`docs/media/`](docs/media/) | Renders, photos, dashboard screenshots and the demo video |
| [`PLAN.md`](PLAN.md) | The full design: hardware, port map, controls, meeting logic, privacy |

## Run it

```bash
cd brain
uv venv --python 3.12 && uv pip install -e '.[sim,calendar]'
cp .env.example .env                       # add ELEVENLABS_API_KEY, GEMINI_API_KEY, ...
.venv/bin/python -m meebo.server           # dashboard on http://127.0.0.1:8765
.venv/bin/python sim_device.py             # no hardware? the laptop pretends to be the box
```

Flash the box with the Atech CLI (`atech build . && atech upload .` in `firmware/`). See [`brain/README.md`](brain/README.md) for every setting and [`firmware/README.md`](firmware/README.md) for the firmware tests.

## Team

Team D&T at Junction 2026: Dusan Zabrodsky and Tomas Brajer.
