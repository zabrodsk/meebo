# Meebo brain

The server the box streams to. ElevenLabs Scribe v3 Live supplies partial transcripts, and Jev judges the latest words every 3 seconds without waiting for sentence endings or speaker labels. ElevenLabs TTS speaks the nudges. Gemini every 10 minutes adds emotion and a revised transcript. Direct Gemini audio scoring remains available for experiments, but live room tests gave uncertain scores for clearly unrelated football and Spider-Man talk, so `TOPIC_PROVIDER=text` is the deployed choice. The box protocol is in [../PROTOCOL.md](../PROTOCOL.md).

## Run it on a laptop

```bash
cd honesty-box/brain
uv venv --python 3.12 && uv pip install -e '.[sim,calendar]'
.venv/bin/python -m meebo.server            # dashboard on http://127.0.0.1:8765
.venv/bin/python sim_device.py              # second terminal: the laptop pretends to be the box
```

In `sim_device.py`, type keys and press Enter. Several keys in one line run in order. `z` is the left key and `x` the right key; their job depends on the state, as on the box (see Soft keys in PROTOCOL.md). `,` and `.` turn the knob left and right, `t` presses it, `d` double-presses it, `l` long-presses it, and `q` quits. A meeting set up on the box: `z` (START), `z`/`x` for people, `.` for length, `t` to start. In the meeting, `z` mutes, `x` pauses, `t` saves an action item and `l` ends it. The sim prints the label strip after every change. `--no-audio` sends silence instead of using the laptop mic and speaker.

`MEEBO_DEMO=1` shortens every wait (nudge gap, drift checks and so on) to at most 20 s. That's for the 2-minute pointless-meeting demo.

## Dashboard

The dashboard is a React app in `dashboard/` built with [Arc](https://uiarc.dev) components (light theme, pale blue accent in `dashboard/src/index.css`). `cd dashboard && npm install && npm run build` writes it to `static/`, which the brain serves. `npm run dev` runs it on Vite with `/api` and `/ws` proxied to a brain on :8765. `deploy.sh` ships the built `static/`, not the source.

## Settings (`brain/.env`)

| Variable | Default | |
|---|---|---|
| `STT_PROVIDER` | `both` when ElevenLabs and Gemini keys are set | Use `both` or `scribe` for a live transcript. `both` adds Gemini emotion analysis in the background. With `TOPIC_PROVIDER=gemini_audio`, scoring is independent of this setting. `mock` is loudness only. |
| `TOPIC_PROVIDER` | `text` | Set `gemini_audio` for raw audio scoring with `gemini-decision-1` every 3 seconds. Uses `GEMINI_API_KEY`. `text` keeps Scribe → Jev scoring. |
| `MEEBO_DRIFT_EVERY_S` | 3 | Minimum interval between changed-text checks, clamped to 0.1–3 seconds. Even a one-word phrase or a same-length correction triggers a check. |
| `GEMINI_API_KEY` / `GEMINI_STT_MODEL` / `GEMINI_CHUNK_S` | the LLM key if the LLM is Gemini / `gemini-4-hydrogen` / 600 | One chunk every 10 min (60 s with `MEEBO_DEMO=1`) and one at the end. Gemini takes ~1 min per chunk, so transcript, talk time and mood update per chunk. The WAV is uploaded through the Files API and deleted right after. 429/5xx and dropped connections are retried. |
| `ELEVENLABS_API_KEY` | none | Without it, transcription falls back to a single-speaker loudness mock, and the box doesn't talk. |
| `STT_MODEL` | `scribe_v3_live` | Live diarization only works on `scribe_v3_live`. |
| `STT_LANGUAGE` | auto | e.g. `en`, `cs` |
| `ELEVENLABS_VOICE_ID` / `ELEVENLABS_TTS_MODEL` | George / `eleven_flash_v2_5` | |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | Verda Inference | Any OpenAI-compatible endpoint. Without it, drift uses keyword overlap. |
| `MEEBO_DEVICE_TOKEN` | none | When set, the box must connect to `/ws/device?token=…`, and the dashboard needs `?token=…` in its URL. Set it on the public VM. |
| `MEEBO_MAX_NUDGES` / `MEEBO_NUDGE_GAP_S` | 3 / 180 | Spoken nudges per meeting, and the minimum gap between them. Time warnings don't count. |
| `MEEBO_TEMP_OFFSET` | 0 | °C to subtract from the sensor. The AHT20 sits next to the ESP32 and reads about 3 °C high with WiFi on (13–14 Nov). RH is corrected for the same water vapour at the lower temperature. Set it from a reference thermometer. |
| `MEEBO_ROOM_M3` / `MEEBO_ACH` | 40 / 1.0 | Room volume and air changes per hour, for the CO₂ estimate. |
| `MEEBO_DEBUG_WAV=1` | off | Saves the meeting's audio to `data/debug/` for checking mic quality. Off by default for privacy. |
| `MS_CLIENT_ID` / `MS_TENANT` / `MS_CALENDAR` | off / `organizations` / your own calendar | Teams/Outlook calendar. Register a public-client Entra app, then run `.venv/bin/python -m meebo.calendar_graph login` once. When someone presses START on the box, the setup picks up the event that's on: its title and time left go to the box, and the meeting gets its agenda and attendees. Calendar meetings end 10 min after their scheduled end. `MS_CALENDAR` can point at a room mailbox. |
| `MEEBO_FAKE_EVENT=1` | off | No Graph: a made-up "Q1 budget sync" (30 min, starting on the last 5-minute mark, with a goal and three timed agenda items) is always on. For demos. |

## Deploy to the Verda VM

`deploy.env` holds `VM_HOST` and `VM_USER`. Then:

```bash
./deploy.sh        # rsync, install, systemd service "meebo-brain", restart
./deploy.sh logs
```

## What it does during a meeting

- **Meeting percentage:** the box and main dashboard badge show overall meeting quality accumulated so far, with planned-duration smoothing and the existing gentle demo uplift. Topic status and warnings stay live. Organizer and attendee averages weight each meeting by its planned minutes, so an overrun does not increase its weight. There is no fixed 30-minute scoring interval.

- **Live mood:** a separate audio check reads the last four seconds every two seconds. A fresh calm or quiet reading clears HEATED immediately; readings expire after 12 seconds if no replacement arrives. Loud, friendly joking does not count as hostility. The box, dashboard and spoken mood answers share this current reading. Longer Gemini transcripts remain historical summaries and cannot restore an old live warning. Requests have a 2.5-second deadline, one runs at a time, and pause, mute, playback and reconnect invalidate pending audio.
- **Spoken questions:** during an active meeting, say "Hey Meebo, what's the temperature?", "Hi Meebo, what's on the agenda?", or "Okay Meebo, how's the mood?" Hello and common spellings such as Mebo and Mibo also work. The live microphone also produced "Hey, Bo" and "Amiibo", which the detector accepts as direct addresses. Full-width punctuation is normalized before matching. A wake phrase on its own opens an eight-second window for the question. Wake detection reads live partials; a complete question stable for one second can answer before the final transcript. Questions addressed to Meebo are excluded from topic scoring, and pending drift warnings are cancelled on wake. Answers use the room's stored readings and meeting findings, with missing or older readings identified. No web searches or meeting commands run. The box immediately shows blue LISTENING, then THINKING and ANSWERING with cycling dots; the countdown remains visible and the score returns after the answer. Pause, mute, ending the meeting and disconnecting cancel pending answers. Transcription and scoring continue while the answer is prepared; playback uses the existing echo suppression.
- **Talk time:** Scribe words carry `speaker_id` and timings, and `speakers_merged` messages are applied.
- Live transcript uses partial text immediately. Final text appears on `committed_transcript`; later `diarized_transcript` events add speaker labels without erasing newer partials. Long unbroken talk is committed every 25 seconds for transcript segmentation, which never gates scoring. During mute, pause and the box's speech, the brain sends 100 ms of silence every 5 seconds to keep Scribe connected. Reconnected sessions use distinct speaker IDs.
- Audio topic scoring uses a rolling 6-second PCM buffer, one request every 3 seconds, and a 1.5-second smoothing time constant. Short tangents may change the score; returning to the purpose raises it again. Silence and non-speech noise do not change the score. Only one request runs at a time, with a 2.5-second deadline and the newest audio used next. A failed audio call falls back to Jev, then OpenAI and keywords, only when fresh changed transcript text is available. Mute, pause, disconnect and playback clear the buffer and invalidate pending audio results. No audio is stored by this scorer.
- In `text` mode, scoring judges the latest 25 words every 3 seconds with a 1.5-second smoother. Jev has a 1.5-second deadline and the OpenAI fallback has a 2-second deadline. Spoken nudges run separately after two seconds of OFF TOPIC status, or immediately in demo mode. This hold starts after detection, not at the first off-topic word. Confirmed cached clips play without another cache-check round trip; reconnects recheck the cache, and evicted clips upload and retry once. `/api/state` and `/ws/ui` expose `topic_feedback.checked_at`, `latency_ms`, `source`, `provider`, `interval_s` and `error` for freshness monitoring.
- **Nudges:** time left (at 25 % of the meeting or 5 min, whichever is shorter), time up, one dominant speaker past 40 % of the meeting, and stuffy air (estimated CO₂ above 1400 ppm, or a 2 °C rise). Each one pulses the grid, plays a chime, then speaks. Audio from the box is ignored while it's talking.
- **Pause:** the right key pauses on the box. The clock stops, nudges and drift warnings wait, and speech in progress is held until resume.
- **Warning recovery:** speech generation runs separately from the periodic screen/dashboard updates. Air, tone and participation clips preload while idle. With firmware 0.3.4, uploads wait for each flash-write acknowledgement; sends and connection replacement have deadlines. Microphone suppression follows actual playback start/end events, so waiting for an upload does not mute the meeting.
- **Speaker names:** explicit introductions such as "My name is Dusan" or "Já jsem Tomas" are matched to the meeting's attendee list as soon as live speaker labels arrive. Accents are ignored for matching; ambiguous first names and mere mentions remain unnamed. In the dashboard, open **Talk time → Name the speakers** to assign or correct a name, including someone outside the attendee list. A correction updates that voice's earlier transcript and talk time too. Names apply only to this meeting and are not transferred to new Scribe sessions by speaker number.
- **Names from context:** every 10 seconds, a separate text check looks for clear introductions and named handoffs followed by a substantive answer. It cites transcript turns and requires high confidence; a bare "yes", mentions of absent people and fictional names are insufficient. Manual names take priority. This check has a 4-second deadline and does not block transcription or topic scoring.
- **Demo response:** with `MEEBO_DEMO=1`, the first off-topic judgment immediately triggers one spoken warning per off-topic episode, without the usual delay, smoothing or nudge budget. Firmware 0.3.0 caches complete PCM clips on the box; the brain preloads demo lines while idle and sends a play command when needed. Quit stops speech, opens scoring immediately using names already known, and leaves final transcription and the report running separately. Pause and mute do not wait on STT network flushes.
- **End:** the box asks each identified participant by name for a 1–5 score. Submit with the knob or dashboard; it says "Submitted" and asks the next person. Unidentified people are listed as "Participant N". Each score is saved with the prompted name, and the box returns to idle after the last score. Each person has the configured rating window, starting after their spoken prompt. SKIP exits scoring. The dashboard also shows the summary, decisions, action items and draft email.
- **Kept afterwards:** the stats in `data/meetings/<id>.json`. Audio is never stored, and the transcript isn't saved (privacy default in PLAN.md).
