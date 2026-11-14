# Meebo: build plan

Product name: **Meebo** (locked 2026-11-13; formerly "Meeting Room Honesty Box").

A wall box beside the meeting-room door. It listens to the meeting, tracks how much each person talks and whether the talk stays on topic, speaks short warnings out loud, and asks people to rate the meeting as they leave.

We're also entering this in the ElevenLabs contest. ElevenLabs does the listening (Scribe speech-to-text with speaker separation) and the talking (text-to-speech warnings through the box's speaker).

## Hardware (Atech Big Kit only, 14-port ESP32-S3 board)

We only have the Big Kit. There is no Big Screen and no CO₂ sensor (the SCD40 isn't in the Big Kit).

| Job | Module | Chip | Notes |
|---|---|---|---|
| Air / comfort | Temp & Humidity | AHT20 | °C + RH. Sits in a vented pocket away from ESP32 heat. There is no CO₂ reading. |
| Listening | Microphone | ICS-43434 (I2S), 2 ports | Streams 16 kHz mono audio to the backend for transcription. It stops completely when Mute is on. |
| Soft keys | Button V2.0 ×2 (left key, right key) | RGB light each | Round keys with no printed labels. Their job depends on the state: START when idle, QUIT / NEXT and BACK / START at setup, Mute / Pause during the meeting (see Controls). Each key is lit in its current colour, and the label strip at the bottom of the screen names it in the same colour. They replace the distance sensor, which would sit too far from the people. |
| Verdict text | Screen (Color Display) | ST7735 160×80, 2 ports | The only display we have. Short words only ("OVERRUN", "EMAIL?"). Long lines scroll. |
| At-a-glance status | Light grid | 3×3 WS2812B | Brightness is capped at 20 %. Shows the meeting status and the time left. |
| Rating | Knob | EC11 + push + LED ring | Turn for 1–5, press to submit. The ring shows the score. |
| Voice warnings | Speaker | 2 ports, 40×40×20 | Plays ElevenLabs speech. The backend sends 16 kHz PCM chunks with `play_pcm`. Placed away from the mic, with its own grille. |
| Privacy | Left key | | Whenever audio can stream (meeting, paused), the left key is Mute: a hard stop for audio streaming, enforced on the box. The screen, the grid and the key (purple) show that it's muted. |
| Optional | Orientation | | A knob press replaces the old Done button. |

There is no PIR module in the Atech catalogue and the distance sensor is dropped, so presence comes from the buttons and the mic.

### Port map (as plugged in, 13 Nov; `firmware/project.yaml`)

The board has 14 headers. Port 8 is USB-C power and port 12 is unused. The box is used in **landscape**: the screen is a horizontal 160×80 (rotation 3). From the left, as people see it: the left key (far left), the right key (just left of the screen), the screen, then the mic (right of the screen).

| Port | Module | Instance |
|---|---|---|
| 1 | Button V2.0 (left key) | `keyL` |
| 2 | Button V2.0 (right key) | `keyR` |
| 3–4 | Screen ST7735 160×80 | `tft` |
| 5–6 | Microphone ICS-43434 | `mic` |
| 7 | Light grid 3×3 | `grid` |
| 8 | USB-C power (no firmware) | |
| 9–10 | Speaker | `spk` |
| 11 | Temp & Humidity AHT20 | `th` |
| 13–14 | Knob + LED ring | `knob` |

- **No distance sensor:** the door and presence code is gone from the firmware, the protocol and the brain.
- **The speaker and the mic share the box.** The firmware gates the uplink while the speaker plays and for 300 ms after, and for 200 ms after any key press, so neither the box's voice nor key clicks reach the transcript.
- **The CAD in `cad/` still shows the old v9 layout** and hasn't been updated to this map.

## How data flows

```
[Box: ESP32-S3] --WiFi WebSocket: 16 kHz PCM up, JSON events up--> [brain on Verda CPU VM] --> Gemini 4 Hydrogen: audio chunks -> transcript, speakers, emotion
                <--JSON screen/grid/mode messages, PCM for speaker--                        --> Gemini 4 Hydrogen LLM: drift, action items, wrap-up
   (fallback: USB serial -> brain/bridge_serial.py on a laptop -> same WebSocket)            --> ElevenLabs TTS (pcm_16000) -> box speaker
                                                                                            '-- dashboard + league table (http://<vm>:8765)
```

- **Built (13 Nov):** the brain is in `brain/` (Python, FastAPI) and the firmware in `firmware/`. The exact wire format is in [PROTOCOL.md](PROTOCOL.md).
- **Not Atech's gateway:** the box talks to our own brain over its own WebSocket. Atech's gateway can't carry a continuous audio stream. USB serial uses the same messages, so a laptop can relay when the venue WiFi won't let the ESP32 on.
- **Controls:** two round soft keys, the left key and the right key, plus the knob. The keys have no printed labels. The bottom 16 px of the screen is a label strip with two chips: the left chip is the left key, the right chip is the right key. Each chip's text is the colour the key is lit in right now. A key with no function is dark and has no chip.

  | State | Left key | Right key | Knob |
  |---|---|---|---|
  | Idle | **START**, green: opens setup | dark | Long press: ad-hoc meeting |
  | Setup 1: people | **QUIT**, red: cancel setup | **NEXT**, green | Turn: people ±1 (1–20); press: next; long press: cancel |
  | Setup 2: minutes | **BACK**, grey | **START**, green | Turn: length, 5 min per detent (5–120); press: start; long press: cancel |
  | Meeting | **MUTE**, white. When muted: **UNMUTE**, purple | **PAUSE**, amber | Tap: **action item** (last ~30 s becomes a to-do); double tap: **park it**; long press: end the meeting |
  | Paused | **QUIT**, red: end the meeting | **RESUME**, green, slow breathing | Turn: fix the headcount; long press: end the meeting |
  | Rating | **SUBMIT**, green: send the score | **SKIP**, grey: leave without a score | Turn: 1–5; press: submit |

  - **Rule:** while audio streams (Meeting), the left key is Mute. Paused streams nothing, so there it is a red **QUIT** that ends the meeting; a mute set earlier stays on. Other functions can move between keys; the privacy stop never does. Mute cuts audio on the device itself and works with no brain connected. It stays on until someone presses UNMUTE.
  - **Pause** stops the timer, the audio uplink (on the device) and speaker playback (held, not dropped) for a break. Nudges and drift warnings are held until resume.
  - **Feedback:** each press flashes the key brighter for ~120 ms. The lights stay under the 20 % brightness cap. Audio from 200 ms after a press is dropped, so clicks stay out of the transcript.
  - **Audio streams only in Meeting.** Idle, Setup, Paused and Rating send none.
- **Calendar (back in, 14 Nov):** the meeting's goal, agenda, attendees and times come from the calendar event, not from people in the room. Source: Microsoft Graph `calendarView` on the account linked to the box (device-code login, delegated `Calendars.Read`; see `brief/junction-inference-teams.md`). The event happening now, or starting within 10 min, is this room's meeting. Until Graph works, a fake event in the brain stands in, with the same fields. The event body uses a fixed shape so the LLM parse is reliable:

  ```
  Goal: Decide the Q1 budget split
  1. Status update, 5 min
  2. Budget options, 15 min
  3. Decision and owners, 10 min
  ```

## Meeting setup

The calendar gives the box the goal, agenda, attendees and times. People in the room only confirm the headcount and start.

0. **Before people arrive (brain):** about 10 min before the start, the brain picks up the event and parses the body into a goal and timed agenda items. It keeps the attendee names (accepted ones first) as the candidate list for naming speakers, and pre-generates the TTS nudges.
1. **Idle:** the screen shows temperature and humidity, and the next meeting's title and start time. The brain keeps the empty-room noise and temperature baseline.
2. **Setup, step 1 (people):** the left key (**START**, green) opens it. The screen asks "WHO'S HERE?" and shows the count, which starts at **2** every time.
   - **Knob:** right adds a person (grid flashes green), left removes one (red). 1–20. The keys never count.
   - The grid lights one LED per person, up to 9. The bottom line says "TURN TO SET".
   - **Right key (NEXT, green)** or **knob press:** on to step 2. **Left key (QUIT, red):** cancel setup.
3. **Setup, step 2 (minutes):** the top line shows the event title, so people can see the box picked the right meeting.
   - **Knob turn:** 5 min per click, 5–120. It defaults to the time left until the event's end (30 with no event).
   - **Left key (BACK, grey):** back to step 1. **Right key (START, green)** or **knob press:** start.
   - The box sends `setup_start` with the people and minutes. The timer starts at the chosen length, the headcount is the entered count, and audio starts streaming.
   - In both steps, a **knob long press** cancels setup, and so do 60 s without input. Setup runs on the box; the brain mirrors it (`setup_people`, `setup_length`) for the dashboard.
4. **Goal on screen:** after confirming, the screen shows the goal and the first agenda item with its time budget. There's no spoken opening round. If the event has no goal or agenda, the brain records "no agenda", which feeds the email verdict.
5. **The count follows the voices:** if Scribe hears more distinct speakers than the entered count, the brain raises the count to match and the screen shows the new number. It never lowers the count, because silent people still count. For a manual fix, press the right key (PAUSE) and turn the knob to set the count. That can lower it.
6. **Ad-hoc fallback:** if nobody presses anything but there are 3 min of speech from 2+ voices, a 30 min meeting starts with the count set to the number of voices. There's no event, so there's no goal: the LLM works out the topic from the first minutes.

## Meeting logic (brain)

1. **Session start/end:** starts at setup confirm (or the ad-hoc fallback). The scheduled end is the event's end, or start + the chosen length if someone changed it on the knob or there's no event. The agenda timer moves through the items by their time budgets. It ends on a knob long press, or after 10 min of silence.
2. **Overrun:** amber grid at T−5 min, "TIME" on screen at T+0, red pulsing at T+5.
3. **Air:** no CO₂ sensor, and Meebo does not estimate CO₂. If the temperature rises 2 °C or more since the meeting started, Meebo says "open a window" once.
4. **Talk time per person and mood (14 Nov: Gemini, not Scribe):** the brain sends the room audio to Gemini 4 Hydrogen every 10 min (and at the end). Gemini transcribes it, labels speakers (S1, S2… kept across chunks), names them from the attendee list, and rates each line's emotion from the voice (calm, tense, frustrated, angry, aggressive, shouting…) plus the chunk's mood (tension 0–1, aggression, shouting). Talk time, the transcript and the mood therefore update about every 11 min, not live. Aggression or shouting turns the screen to HEATED and triggers a "keep it calm" nudge. The ElevenLabs Scribe path below stays as an option (`STT_PROVIDER=scribe`). Previously: ElevenLabs Scribe transcribes the audio and labels speakers (Speaker 1, 2, 3…). The backend adds up each speaker's seconds, which gives "Speaker 1: 62 %, Speaker 2: 25 %…". It compares the number of speakers with the headcount to find people who said nothing. Use a realtime Scribe model with diarization (ElevenLabs says Scribe v3 Live has it; v2 Realtime didn't). The fallback is batch Scribe on 1–2 min chunks. **Real names:** Scribe only gives anonymous labels, so the LLM matches each label to a name from the event's attendee list, using cues in the transcript (people addressing each other by name, "I'll take that", introductions). It only picks names from the attendee list, and only when it's confident. Anyone else stays "Guest 1", "Guest 2". Voice enrolment (voiceprints matched with pyannote or SpeechBrain ECAPA) is a later option, not planned for the hackathon.
5. **On topic:** every ~3 min an LLM compares the last few minutes of transcript with the goal and the current agenda item from the calendar event. It returns on-topic / drifting / off-topic plus a one-line reason. The dashboard shows a topic timeline.
6. **Voice warnings (ElevenLabs TTS):** short, dry, at most one every ~5 min, and the grid flashes first. The box speaks a fixed script, shouted like a TV head chef (a style homage only: no real name, no cloned voice). T−5: "Right, you donuts! Five minutes. Make a bloody decision!" T+0: "TIME'S UP! FINISH THE BLOODY MEETING!" Off topic (one of): "FOCUS, YOU DONUTS! FOCUS!" / "GET TO THE POINT!" / "You're going round in circles, you absolute donuts!" One voice dominating: "SOMEONE SAY SOMETHING!" Back on topic after a drift nudge (outside the budget): "Bloody brilliant! Keep it moving!" The script is in `brain/meebo/lines.py`; the LLM only judges drift, it no longer writes lines. **The box only speaks during the meeting. It never reads a summary or verdict aloud at the end.** The backend generates each line with TTS in `pcm_16000` and streams it with `play_pcm`. Common lines are cached.
7. **Tone (v1):** sustained loudness above the room baseline plus peak bursts gives a "heated" flag. Turn-taking with moderate levels gives "collaborative". This is a heuristic, so label it that way on the dashboard.
8. **Action items at the end:** the LLM pulls action items from the transcript. If there are none, the screen asks "Action items?" and a knob press means yes. If there are no action items and there was low participation or a lot of off-topic talk, the screen shows it and the summary says it: **"Should've been an email."**
9. **Rating:** the knob opens for 2 min after the end. Average plus count go to the league table.

**Meeting score (0–100), clarified in the 14 Nov meeting:** scoring and the history it creates are central product value. Keep the live score visible so the organizer can improve the meeting while it is happening. Refresh it frequently, with a stable, slightly generous demo calibration. There is no agreed 30-minute scoring interval; five-minute refreshes in the discussion were an example, not a requirement.

Short good or bad stretches should affect the overall score in proportion to the planned meeting duration. The current implementation blends measured components with an 85% starting baseline as elapsed / planned time grows, then applies a gentle uplift. This makes a short tangent less damaging in a longer planned meeting. Immediate topic and heated warnings remain responsive. The box and main dashboard badge display the overall meeting score. The topic status remains fast; its probability is available in the detailed topic view.

Current component weights are 40% on topic, 20% participation balance, 15% tone, 15% keeping to time and 10% room comfort. Missing components are omitted and the remaining weights normalized. The knob rating is recorded separately. Organizers should be able to see which component to improve: return to the agenda, invite quieter people to speak, calm the discussion, finish on time or improve room conditions.

**Organizer and attendee intelligence:**
- Attribute the meeting's overall quality score to its organizer from the calendar invitation.
- Keep the invited participants linked to that meeting. An attendee's record describes the quality of meetings they attend; it does not establish that they caused a poor meeting.
- Let a person be viewed separately as an organizer and as an attendee, with their underlying meetings available for inspection.
- Keep meeting identity, organizer, invitees, planned and actual duration, component measurements and resulting score for analysis across hundreds of meetings. Retain the existing audio/transcript privacy policy.
- Use clearly identified synthetic meeting history for the demo, with recurring organizers, attendees and differing meeting quality. The current generator and role-based views already provide this structure.

**Confirmed cross-meeting weighting:** both organizer and attendee averages use planned minutes: sum(meeting score × planned minutes) / sum(planned minutes). A planned 60-minute meeting counts twice as much as a 30-minute meeting. Actual overruns affect the meeting score and time statistics, but do not increase its weight.


**After the meeting (silent):** the summary goes to the screen (short verdict) and the dashboard: talk time per person, who barely spoke, on-topic timeline, action items, the verdict and the rating. Nothing is spoken.

## Privacy (decide before the first demo)
- The box streams meeting audio to the backend, and the backend sends it to Google (Gemini) in 10-minute WAV chunks, deleted from Google's Files API right after each analysis. Rooms in the EU need a clear notice on the door, and ideally consent from the people being recorded: "This room transcribes meetings to measure talk time and topic. Press Mute to stop."
- The Mute button stops streaming completely, and the box shows it's muted.
- Suggested default: the audio itself is never stored. Transcripts are kept only until the meeting is scored, then deleted. Only per-speaker percentages, the topic timeline and action items are kept. **Open:** confirm this, or choose to keep transcripts.
- Real names come from the attendee list matched against the transcript, so no voiceprints are stored. If voice enrolment is added later, a voiceprint counts as biometric data under GDPR (special category) and needs explicit opt-in consent, a way to delete it, and nothing stored beyond the embedding.

## Build order
1. **Board bring-up (½ day):** flash via atech.dev/editor or `pip install atech`. Confirm each module streams events to the gateway.
2. **On-device features (1 day):** audio streaming over WebSocket, Mute, `play_pcm` playback, soft keys with RGB lights and on-screen labels (left/right key: START when idle, QUIT/NEXT and BACK/START at setup, Mute/Pause in the meeting, Skip at rating), two-step setup (knob people, then knob minutes), knob rating UI. Check that the speaker doesn't confuse the mic (pause transcription while the box is talking).
3. **Brain (1–2 days):** WS ingestion, session state machine, actions back to the box (built 13 Nov in `brain/`). Setup mode and pause are built (14 Nov). Still to do: calendar event (fake event first, then Graph), agenda parsing, naming speakers from the attendee list, count raised from voices pushed back to the box.
3b. **Calendar (½ day):** fake event in the brain, then Graph device-code login and `calendarView`; parse the body into goal and agenda; map speaker labels to attendee names.
3c. **ElevenLabs (1 day):** Scribe realtime with speaker labels, LLM topic check, TTS voice and warning lines, rate limiting. Pick a voice that suits the box's character.
4. **Dashboard (1 day):** live room view and the league table.
5. **Case (in parallel):** print, fit, adjust clearances (see `cad/`).

## Beta features
- **Teams bridge (draft, off by default):** in a hybrid meeting Meebo joins the Teams call as a visible bot (self-hosted Attendee) to time remote people by name, keep remote voices out of the room headcount, and post nudges and Wrapped to the meeting chat. Spec: [beta/teams-bridge.md](beta/teams-bridge.md).

## Open questions for you
- Wall by the door (current design) or table centrepiece? Headcount no longer depends on placement, so the mic decides it.
- ElevenLabs contest rules and deadline (the Grok research hasn't been added here yet). Is there a required product, such as Agents, Scribe or TTS?
- How long should transcripts be kept? (Real names: from the attendee list, no voiceprints.)
