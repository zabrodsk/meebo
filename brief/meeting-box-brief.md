# Junction 2026: Meebo brief (team D&T, 13 Nov 2026 evening)

Product name: **Meebo** (locked 13 Nov 2026).

Goal: make meetings as efficient as possible. Working pitch angle: "Spotify Wrapped for your meetings", delivered out loud through the box's speaker.

## Hardware (confirmed working)
- Atech ESP32-S3 box: built-in mic, speaker, lights, display, 2 buttons, knob
- Temperature + humidity sensor (working). No CO2 sensor.

## Architecture
- The ESP32 streams mic audio and sensor data over Wi-Fi to a "brain" on a VM.
- The brain does live speech-to-text, runs an LLM drift/overrun check every 30–60 s against the agenda, generates ElevenLabs TTS nudges and sends them back to the speaker, and does the post-meeting analysis.
- Host: Verda VM (Junction Hackerpack credits; Best Use of Verda prize). Verda Inference API (OpenAI-compatible, https://inference.verda.com/v1, Kimi K3.1 Pro; no STT). Backup: Modal ($100 per person, code VVX-2QX-8HW). Details in junction-inference-teams.md.
- Calendar (back in, 14 Nov): the event gives the goal, agenda, attendees and times. A fake event in the brain stands in until Graph works. Microsoft Teams/Outlook via Microsoft Graph GET /me/calendarView, delegated Calendars.Read, Entra public-client app with device-code flow. Use a work/school account for Teams join links. Teams transcripts need admin consent, so skip them.
- Speech/sentiment provider: still OPEN (Gemini vs Hume vs AssemblyAI; Tomas is checking). Notes:
  - Gemini: no dedicated emotion endpoint. You prompt it and use a structured-output JSON schema with a per-segment emotion enum. Batch only; live needs the Live API.
  - Hume: purpose-built vocal emotion, batch.
  - AssemblyAI: live diarization; sentiment on recorded audio only.
  - ElevenLabs Scribe Realtime: candidate for live STT.
  - Comparison in junction-speech-sentiment-apis.md.

## Features
Before the meeting:

0. The +/− buttons set the headcount (starts at 2; + flashes green, − flashes red). The goal, agenda, attendees and length come from the calendar event; the screen shows its title so people can check it's the right meeting, and the knob can change the length. A knob press confirms. Speaker labels are matched to attendee names from the transcript. If Scribe hears more voices than the count, the count goes up automatically.

During the meeting (keep it light):
1. Agenda timer on the display (goal and timed agenda items from the calendar event)
2. Status lights: green on track, yellow drifting or near time, red over time or off topic
3. ElevenLabs spoken nudges for off topic and overrun (max 1–2 per meeting)
4. Knob double tap = "park it" (moves the tangent to the parking lot)
5. Knob tap = "action item" (captures the last ~30 s as a to-do)
6. Room comfort: temperature/humidity on the display, plus a spoken hint if the room gets stuffy or hot

After the meeting, the spoken "Meeting Wrapped":

7. Talk time per speaker, plus who barely spoke
8. Mood/tone from the sentiment analysis
9. Decisions, action items, parked topics
10. "This could've been an email" verdict, with an auto-drafted email from the transcript (hackathon PR moment; the demo ending)
11. Knob rating 1–5 on exit, plus an efficiency score and leaderboard
12. Room conditions summary (temperature/humidity over the meeting)

Suggested demo: run a deliberately pointless 2-minute meeting. The box nudges once, then the Wrapped calls it an email and shows the drafted email.

## Challenges (not selected yet; team decides later)
Atech is the core fit. Add-ons: ElevenLabs, Gemma or Nemotron, plus sponsor prizes for Verda and Modal. Arduino tracks need the UNO Q, so skip them. Full list in junction-platform-challenges-13nov.md.

## Attached files
- junction-speech-sentiment-apis.md: speech/sentiment API comparison
- junction-inference-teams.md: sponsor compute/inference + Teams Graph setup
- junction-platform-challenges-13nov.md: all challenges
- honesty-box-plna-specifikace.md: Dad's original spec (Czech)
