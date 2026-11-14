# Beta: Meebo joins the Teams call (self-hosted Attendee)

Status: **draft, beta, off by default** (`MEEBO_TEAMS_BOT=1` turns it on). Written 14 Nov 2026.

## Why

In a hybrid meeting the box only hears the room, which causes four problems:

- Remote people come out of the room speaker as one blurred voice.
- That voice inflates the headcount through the "more voices than the count" rule.
- Remote people never see the lights or the timer.
- They don't know a box is transcribing them.

In this beta, Meebo joins the Teams meeting as a visible participant. It gets each remote person's audio with their Teams name, and it gives remote people a way to see and use Meebo.

The bot runs on our own VM with [Attendee](https://github.com/attendee-labs/attendee). It's a headless Chrome that joins as a guest, and it costs nothing per hour. Recall.ai is the paid fallback if Attendee proves too fragile; the brain-side code would look almost the same.

## What a meeting looks like with the beta on

1. **Setup confirm** (`setup_start`). If the current calendar event has a `join_url`, the brain asks Attendee to send a bot named **"Meebo (beta)"** into the call. The box shows `JOINING TEAMS`, and the dashboard shows the bot's state.
2. **Lobby.** Most tenants hold guests in the lobby. The screen line reads `admit Meebo in Teams`. If nobody admits it within 10 min, the bot gives up and the meeting carries on room-only. The box never waits on the bot.
3. **In the call.** The bot posts one chat message:
   > Meebo is in this meeting to measure talk time and keep to the agenda. Remove "Meebo (beta)" to stop it listening to you. Type /action, /park or /rate 1-5.
4. **During the meeting:**
   - The box screen shows the room count plus the online count, for example `4+3`.
   - Remote talk time appears on the dashboard under each person's Teams name.
   - Nudges are still spoken by the box. The room's Teams mic carries them to remote people, and the bot also posts the nudge as one line of chat.
5. **End.** On a knob long press or QUIT:
   - The bot posts the Wrapped summary (talk share, action items, the email verdict, and a dashboard link) to the meeting chat, then leaves.
   - `/rate` works in chat during the rating window.

## Architecture

```
[Box] --PCM + events--> [brain :8765] <--wss audio (per participant, 16 kHz)-- [Attendee bot: headless Chrome in the Teams call]
                             |        <--https webhooks (speech, join/leave, chat, state)--'
                             '--REST: create bot, send_chat_message, output_image, leave--> [Attendee :8000]
          Caddy on the VM: https://95-216-229-232.sslip.io -> brain (Attendee requires https/wss callbacks)
```

Everything runs on the same Verda VM. Attendee (app, Celery worker, scheduler, Postgres and Redis) runs from its docker compose file on `127.0.0.1:8000`. The brain reaches it locally. Attendee calls the brain back through Caddy, because it accepts only `https://` webhooks and `wss://` audio URLs. sslip.io plus Caddy's automatic Let's Encrypt certificate avoids buying a domain.

## Brain changes

There's one new module, `brain/meebo/teams_bridge.py`. The box firmware and PROTOCOL.md don't change: the brain already writes the screen text, so the online count and lobby hints are new `ui` lines.

### Config (`brain/.env`)

| Var | Meaning |
|---|---|
| `MEEBO_TEAMS_BOT` | `1` turns the beta on |
| `ATTENDEE_URL` | `http://127.0.0.1:8000` |
| `ATTENDEE_API_KEY` | from Attendee's "API Keys" page |
| `ATTENDEE_WEBHOOK_SECRET` | the project's webhook signing secret, to check `X-Webhook-Signature` (HMAC-SHA256) |
| `MEEBO_PUBLIC_URL` | `https://95-216-229-232.sslip.io`, the base for the webhook and audio URLs given to Attendee |
| `MEEBO_TEAMS_ROOM_NAMES` | comma list of Teams display names that are the room itself (the room laptop or the Teams Room account), e.g. `Meeting Room 2,Dusan's MacBook` |

### Creating the bot

`POST {ATTENDEE_URL}/api/v1/bots`, header `Authorization: Token <key>`:

```json
{
  "meeting_url": "<event.join_url>",
  "bot_name": "Meebo (beta)",
  "bot_image": {"type": "image/png", "data": "<face PNG, base64>"},
  "metadata": {"device": "meebo-e6a4", "meeting": "<meeting id>"},
  "recording_settings": {"format": "none", "record_participant_speech_start_stop_events": true},
  "transcription_settings": {"enabled": false},
  "websocket_settings": {"per_participant_audio": {"url": "wss://<public>/ws/attendee?token=…", "sample_rate": 16000}},
  "webhooks": [{"url": "https://<public>/attendee/webhook",
                "triggers": ["bot.state_change", "participant_events.join_leave",
                             "participant_events.speech_start_stop", "chat_messages.update"]}],
  "automatic_leave_settings": {"waiting_room_timeout_seconds": 600, "silence_timeout_seconds": 600}
}
```

Transcription stays ours: Attendee's built-in transcription is off, and we run Scribe on the audio. Recording is `none`, so Attendee keeps no audio or video.

### Remote audio and talk time

Attendee sends `realtime_audio.per_participant` messages: base64 16-bit PCM plus a `participant_uuid`. On Teams this is **not** true separation. Attendee splits the one mixed Teams track by dominant speaker, about 2 s late. Overlapping speech is lost, and audio with no dominant speaker is dropped. That's acceptable for talk time, and the beta should say so on the dashboard.

- **One remote Scribe session.** All remote chunks go into a second `ScribeLive` with diarization **off**. Teams already knows who's talking.
- **Attribution by stream offset.** For every chunk, the bridge records `(byte offset in the remote stream, participant_uuid)`. When Scribe commits words with `start`/`end`, each word is mapped to the participant whose chunk covers that offset. No wall-clock alignment is needed. The result is an ordinary `Segment` with speaker ids `teams:<participant_uuid>`, so `talk_seconds`, `talk_share`, `balance` and the transcript work unchanged.
- **Names.** The display name comes from the participant's join event. It's matched to the attendee list the same way `speaker_names` normalizes names. Matched attendees leave the candidate list for naming room voices.
- **The room is not a remote person.** The room's own Teams client shows up as a participant. Its audio is the room mic again, so the bridge drops every participant in `MEEBO_TEAMS_ROOM_NAMES`. Later: guess the room participant automatically from its `speech_start`/`speech_stop` events lining up with the box's `level` peaks.
- **Speech events are a cross-check.** `speech_start_stop` webhooks give per-person speaking intervals even when the audio websocket hiccups. If the audio path fails, talk time falls back to these intervals with no transcript.

### Echo: remote voices in the room mic

The box mic also hears remote people through the room speaker. Without a fix they count twice and invent extra room voices.

- **Remote-speech windows.** The bridge keeps the intervals when any remote person was speaking, from the speech events plus a ±2 s pad.
- **Echo speakers.** A room speaker id (`speaker_N` from the box's Scribe) gets marked **echo** if more than 70 % of its talk falls inside remote windows. It's hidden from talk time, the transcript and naming.
- **Headcount.** Echo speakers never raise the room count. With the bridge on, `Meeting.headcount()` = room count from the box and room voices, plus remote participants currently joined (minus the room and the bot).

This is the riskiest part of the beta. Test it first (see the test plan below).

### Chat commands (`chat_messages.update`)

| Message | Effect |
|---|---|
| `/action` | same as a knob tap: last ~30 s becomes a to-do, credited to the sender |
| `/park` | same as a knob double tap |
| `/rate N` | a 1–5 rating during the rating window, one per sender |
| `/meebo` | reply with the help line |

Other chat is ignored and never stored.

### Output into the call

- **Chat:** `POST /api/v1/bots/{id}/send_chat_message`, `to: "everyone"`. Teams accepts `<b> <i> <br> <a> <p>` and no emoji. Chat posts are:
  - the join notice
  - one line per nudge, for example `<b>Meebo:</b> off topic, back to "Budget options" (8 min left)`
  - the Wrapped summary at the end
- **Face tile:** `POST /api/v1/bots/{id}/output_image` with a 1280×720 PNG that the brain renders with Pillow:
  - the status word (ON TRACK, DRIFTING, OFF TOPIC, TIME) in the box font, on the grid colour
  - the time left
  - room vs online talk share
  It's re-sent only when the status changes, at most once every 10 s.
- **Voice:** off. The box speaker already reaches the call through the room's Teams mic, and a second copy from the bot would play twice in the room. `MEEBO_TEAMS_VOICE=1` could send nudges through the audio websocket (`realtime_audio.bot_output`) for meetings with no room speaker; that's untested.
- **Stretch goal, not in the beta:** a live webpage as the bot's camera (`voice_agent_settings.url`, needs Attendee's webpage-streamer). Attendee doesn't say whether it works on Teams.

### Lifecycle and failure

| Event | Brain does |
|---|---|
| `setup_start` with `join_url` | create bot, store `bot_id` on the Meeting |
| `bot.state_change` → `waiting_room` | screen line `admit Meebo in Teams` |
| → `joined_*` | post the join notice, start the remote Scribe session |
| → `fatal_error`, `ended`, or bot removed (`remover_name` in metadata) | stop the remote session, keep the remote talk counted so far, dashboard badge "Teams bridge off". **A removal is a remote opt-out: never rejoin automatically.** |
| box Mute | stop feeding remote audio to Scribe too, and post "Meebo stopped listening" once. The bot stays in the call. |
| box Pause | same as Mute, then resume with the box |
| meeting end | post Wrapped, `POST /api/v1/bots/{id}/leave` |

The box never waits on the bot, and every bridge failure leaves a working room-only meeting.

## Setup on the VM (once)

1. `git clone https://github.com/attendee-labs/attendee`. Then `python init_env.py > .env`, set storage to a local MinIO (or any S3) and set `DISABLE_SIGNUP` after the first account. Run `docker compose -f dev.docker-compose.yaml up -d` and then `manage.py migrate`.
2. Sign up at `:8000` (the confirmation link is in the logs), then create an API key and copy the webhook secret into `brain/.env`.
3. Install Caddy and proxy `95-216-229-232.sslip.io` to `127.0.0.1:8765`. Keep the box's own `ws://…:8765/ws/device` as it is.
4. Open 443 on the VM. Port 8000 stays on localhost.

Sizing: Attendee's Kubernetes defaults are 4 CPU / 4 GiB per bot. Our VM has 4 vCPU / 16 GB, so it runs **one bot at a time** next to the brain. That suits one box, and it also avoids Attendee's Celery-mode problem where bots in the same worker share audio devices. If Chrome starves the brain, move up to a bigger Verda instance.

## Limits we accept for the beta

- Overlapping remote speech is dropped, and remote attribution is about 2 s behind.
- Some tenants block anonymous guests, or show the bot a captcha (Attendee issue #741). Then the bridge stays off for that meeting. Attendee's signed-in bot mode (`teams_settings.use_login`) needs an Office 365 account without 2FA, so it's not for the beta.
- Attendee is licensed under **Elastic License 2.0**: we can self-host it for our own rooms, but we can't sell it as a hosted service.
- Celery mode is not production-grade: a worker restart drops the bot mid-meeting.

## Privacy

- The bot is visible in the Teams roster, posts a notice when it joins, and can be removed by anyone with permission. That's more honest than a box remote people can't see.
- Remote audio goes to ElevenLabs Scribe exactly like room audio, and the retention rule from PLAN.md applies: no audio stored, transcripts deleted after scoring. Attendee records nothing (`format: none`), and after each meeting the brain deletes the bot's data in Attendee (participant and chat events).
- Mute on the box stops remote transcription too, so the room's privacy stop covers everyone.

## Test plan (before demo use)

1. **Echo:** room laptop in a Teams call with its speaker on, one remote phone talking alone for 2 min.
   - Pass: the room headcount doesn't rise, and no room speaker id carries more than 10 % of the remote person's talk.
2. **Attribution:** two remote phones taking turns from a script with known durations.
   - Pass: each person's talk time is within 15 % of the script.
3. **Lobby and removal:**
   - admit late, and never admit: the box carries on.
   - remove the bot: there's no rejoin and the badge shows.
4. **Load:** `top` during a 30 min call. Pass: the brain's on-topic latency stays within the numbers in the latency notes.
5. **Chat:** `/action`, `/park` and `/rate 4` each reach the dashboard and the archive.

## Open questions

- Which tenant does the demo meeting live in, and does it let anonymous guests in, or only through the lobby?
- Who admits the bot in the demo: the organizer, or an auto-admit policy?
- Should remote people be able to mute Meebo for everyone (`/mute`), or only remove the bot for themselves? The draft says only removal, because the box's Mute key stays the single privacy stop.
- Is a still face tile enough, or is the webpage camera worth a spike?
