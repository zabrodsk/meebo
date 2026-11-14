# Meebo

**A Gordon Ramsay for your meetings, just politer.** Meebo is a small box on the meeting-room wall. It listens to the meeting, checks that the talk stays on the agenda, and shouts at the room when it doesn't.

![Meebo on the wall](cad/front-design/renders/final_three_quarter.png)

Built at Junction 2026 on the Atech Big Kit (ESP32-S3).

## What it does

- **Knows the meeting.** It reads the goal, agenda and attendees from the calendar event. In the room, people turn the knob to confirm the headcount and the length, then press START.
- **Listens live.** The mic streams 16 kHz audio over WiFi to the brain. ElevenLabs Scribe v3 Live transcribes it and labels each speaker. Speaker labels are matched to attendee names from what people say, so no voiceprints are stored.
- **Checks the topic every 3 seconds.** The latest words are scored against the meeting goal and the current agenda item. The screen, the 3×3 light grid and the dashboard show on topic, drifting or off topic.
- **Speaks up.** ElevenLabs TTS plays short, scripted nudges through the box speaker, in a shouty head-chef voice: "FOCUS, YOU DONUTS! FOCUS!", "SOMEONE SAY SOMETHING!", "TIME'S UP! FINISH THE BLOODY MEETING!". Nudges are capped per meeting so the box stays useful, not annoying.
- **Watches the room.** It tracks talk time per person, who barely spoke, the tone (Gemini rates emotion from the audio), time left and the temperature rise.
- **Wraps up quietly.** At the end you get action items, a 0–100 meeting score, and the verdict "Should've been an email" when it was. People rate the meeting with the knob on the way out. The dashboard ranks recurring meetings over time.
- **Privacy first.** The left key is a hard Mute that is enforced on the device, and it works with no server connected. Audio streams only during the meeting and is never stored by default.

## How it's built

```
[Box: Atech ESP32-S3]  --WiFi WebSocket: 16 kHz PCM + JSON events-->  [Brain: FastAPI on a Verda VM]
  mic, speaker, screen,  <--screen / grid / mode JSON + PCM speech--     |- ElevenLabs Scribe v3 Live (transcript, speakers)
  knob, 2 RGB keys,                                                      |- Jev (TypeSafe) topic score, OpenAI-compatible fallback
  light grid, temp & RH                                                  |- Gemini (emotion, revised transcript every 10 min)
                                                                         |- ElevenLabs TTS (pcm_16000 nudges, cached)
                                                                         '- React dashboard + league table
```

| Folder | What's in it |
|---|---|
| [`firmware/`](firmware/) | Atech project (`project.yaml`) and the `meebo` C++ library: audio uplink, PCM playback, soft keys, knob setup and rating, WiFi link with recovery |
| [`brain/`](brain/) | Python/FastAPI server: meeting state machine, STT, topic scoring, nudges, calendar (Microsoft Graph), dashboard ([`brain/dashboard`](brain/dashboard)) |
| [`PROTOCOL.md`](PROTOCOL.md) | The wire protocol between the box and the brain |
| [`cad/`](cad/) | Fully printed enclosure (CadQuery): STEP/STL in [`cad/out`](cad/out), no screws, foam or ties |
| [`brand/`](brand/) | Logo and the "Meebo Box" font made from the screen's 5×7 pixel font |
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

Built at Junction 2026.
