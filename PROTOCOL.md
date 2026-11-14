# Meebo device ↔ brain protocol (v0.2)

The box (Atech 14-port ESP32-S3) talks to the brain (Python server, `brain/`) over one of two transports. The messages are the same on both. Only the framing differs.

- **Transport A, WiFi WebSocket (primary):** `ws://<brain-host>:8765/ws/device?id=<device_id>`. Binary frames carry audio, and text frames carry one JSON message each.
- **Transport B, USB serial (fallback):** the laptop runs `brain/bridge_serial.py`. It reads the board's serial lines and relays them to the same WebSocket endpoint. Use it when venue WiFi won't let the ESP32 on.

The device uses the WebSocket when it's connected to the brain. Otherwise it uses serial. It accepts brain messages from either transport.

`device_id` is `meebo-` plus the last 4 hex digits of the WiFi MAC, for example `meebo-3fa2`.

## Audio

- Format both ways: **raw PCM, signed 16-bit little-endian, mono, 16 000 Hz**. No header.
- **Up (mic → brain):** 100 ms per frame (3200 bytes) on WebSocket, and 50 ms per line (1600 bytes before base64) on serial.
  - **Meeting only:** the device sends audio only in `meeting` mode. In `idle`, `setup`, `paused` and `rating` it sends none.
  - **Muted:** the device sends **no audio at all**. Mute is enforced on the device, never on the brain, and works with no brain connected.
  - **Paused:** no audio, like muted.
  - **Playing:** while the speaker plays brain audio, and for 300 ms after, the device sends no audio, so the transcript never contains the box's own voice.
  - **Key clicks:** while a soft key or the knob button is held, and for 200 ms after, the device sends no audio, so clicks stay out of the transcript.
- **Down (brain → speaker):** chunks of at most 3200 bytes. The brain paces them at about real time, at most 500 ms ahead. The device queues them in a playback ring buffer of at least 1 s, and a FreeRTOS task plays them so `loop()` never blocks. If the buffer is full, it drops the newest chunk.
  - Firmware `0.3.0-cached` advertises `cached_audio:true` in hello. The brain sends `audio_prepare` with a 32-hex content ID and PCM byte count. The box replies `audio_cached` on a cache hit, otherwise `audio_ready`; binary frames then fill a temporary file, renamed only when the complete clip arrives. The box replies `audio_cached`, and `audio_play` with that ID plays the local file. `clip_done` reports completion by ID; `audio_error` reports a rejected operation. A clip is limited to 512000 bytes. `stop_audio` cancels playback. Old firmware retains paced streaming.
  - Firmware `0.3.4-link` also advertises `audio_chunk_ack:true`. During a cache upload, the brain sends at most one 3200-byte binary frame at a time and waits for an `audio_chunk` event whose value is the clip ID. The last frame produces `audio_chunk` followed by `audio_cached`. Failed transfers clear the partial file and upload state. The brain retires connections whose upload acknowledgements do not arrive within five seconds.
  - Firmware `0.2.1-audio` buffers 500 ms before starting. Short clips start after 250 ms without another packet. After the 128 ms speaker DMA runs dry, it refills the reserve before continuing, instead of playing each late packet immediately.
  - **Paused:** the device holds playback (the queue is kept, not flushed) and plays it on resume. It drops `tone` while paused. The brain stops sending speech while paused and carries on after resume. If the meeting ends while paused, the device drops what it was holding.

## Device → brain (JSON)

```json
{"type":"hello","device":"meebo-3fa2","fw":"0.2.0","transport":"wifi","muted":false,"paused":false}
{"type":"event","key":"<key>","value":<value>}
```

| key | when | value |
|---|---|---|
| `temp_c` | every 30 s | float °C |
| `rh` | every 30 s | float %RH |
| `chip_c` | every 30 s, after `rh` | float °C: the ESP32-S3's die temperature (`temperatureRead()`). The brain uses it to correct `temp_c` for the board's own heat. |
| `level` | every 1 s, also while muted | `{"rms":int,"peak":int}` (0–32767). Level only, never audio. |
| `muted` | keyL in `meeting` or `paused` | bool |
| `paused` | keyR in `meeting` (true) or `paused` (false) | bool. The device has already stopped the uplink and held the speaker. |
| `setup_people` | entering `setup` (value 2); keyL / keyR in `setup`; knob turn in `paused` (headcount fix) | int 1–20 |
| `setup_length` | entering `setup` (value 30); knob turn in `setup` | int minutes, 5–120 in steps of 5 |
| `setup_start` | knob press or START in setup step 2 | `{"people":int,"minutes":int}`. The device switches to `meeting` right away; the brain confirms with `mode`. |
| `setup_cancel` | QUIT in setup step 1, knob long press in `setup`, or 60 s without input there | `"key"`, `"knob"` or `"timeout"`. The device is back in `idle`. |
| `knob_tap` | single press of the knob in `meeting` mode | `1`. Means **action item**: save the last ~30 s as a to-do. |
| `knob_double` | double press in `meeting` mode | `1`. Means **park it**: move the current tangent to the parking lot. |
| `knob_long` | long press in `idle`, `meeting`, `paused` or `rating` | `1`. Starts an ad-hoc meeting from `idle` or `rating`, and ends the meeting from `meeting` or `paused`. (In `setup` a long press sends `setup_cancel` instead.) |
| `meeting_end` | QUIT or long press during a meeting, firmware 0.3.0+ | `1`. Idempotent end request. Playback stops locally, and the request repeats every 500 ms until the brain acknowledges a mode outside the meeting. It never starts a meeting. |
| `rating` | knob press in `rating` mode | int 1–5 |
| `rating_skip` | keyR (SKIP) in `rating` mode | `1`. The device is back in `idle` with no score sent. |
| `playback` | speaker queue starts or empties | `"start"` or `"end"` |
| `heartbeat` | every 30 s | `{"uptime_s":int,"rssi":int,"heap":int}` with optional `link` and `audio` diagnostics. `audio` contains `queued` bytes and cumulative `received`, `written` bytes, `dropped` chunks and `underruns`. `written` means submitted to the speaker driver, not confirmation of audible output. `underruns` counts refills within one playback episode; a long gap classified as the end of a clip cannot be distinguished from a new clip. |

The device gives instant local feedback for knob presses, such as a short toast on screen ("ACTION ITEM", "PARKED", "THANKS 4/5", "PAUSED", "SKIPPED"). It doesn't wait for the brain.

## Who owns which state

- **The device owns mute, pause and setup.** It switches them itself, at once, with or without a brain, and reports them with `muted`, `paused` and `setup_*`. `hello` carries `muted` and `paused`, so a brain that reconnects adopts them.
- **The brain owns the rest of the mode:** `idle`, `meeting`, `rating`, and `paused` when it resyncs. It sends `mode` when a meeting starts or ends, when the rating window closes or SKIP is pressed, and in reply to every `hello` (except while it mirrors setup).
- **Setup lives on the device** from the START key until `setup_start` or `setup_cancel`. The brain only mirrors it for the dashboard (phase `setup`, with a 90 s backstop). While in setup, the device ignores `mode` = `idle`.

## Soft keys

The box has two round keys with RGB lights and no printed labels: keyL (far left) and keyR (next to the screen, on its left side). The bottom 16 px of the screen is a label strip. The left chip is keyL and the right chip is keyR, each drawn in the colour its key is lit in. A key with no function is dark and has no chip.

| Mode | keyL | keyR | Knob |
|---|---|---|---|
| `idle` | **START**, green: opens setup | dark | long press: ad-hoc meeting (`knob_long`); tap: "HOLD TO START" toast |
| `setup`, step 1 (people) | **QUIT**, red: `setup_cancel` | **NEXT**, green: to step 2 | turn: people ±1 (1–20), grid flashes green/red; press: next step; long press: `setup_cancel` |
| `setup`, step 2 (minutes) | **BACK**, grey: to step 1 | **START**, green: `setup_start` | turn: length, 5 min per detent, 5–120 (default 30, or the event's time left); press: `setup_start`; long press: `setup_cancel` |
| `meeting` | **MUTE**, white. Muted: **UNMUTE**, purple | **PAUSE**, amber | tap: `knob_tap`; double: `knob_double`; long: `knob_long` (end) |
| `paused` | **QUIT**, red: ends the meeting (`knob_long`) | **RESUME**, green, slow breathing | turn: headcount fix (`setup_people`); long: `knob_long` (end) |
| `rating` | **SUBMIT**, green: `rating` (same as a knob press) | **SKIP**, grey: `rating_skip` | turn: 1–5; press: `rating`; long: `knob_long` |

- **Privacy rule:** in `meeting`, the only mode where audio streams, keyL is mute, toggled and enforced on the device. In `paused` nothing streams, so keyL is QUIT; a mute set before the pause stays on.
- **Lights:** steady at 45 % of the buttons' 20 % brightness cap. Each press flashes the key at the full cap for 120 ms, in the colour it has after the press. RESUME breathes over 3 s. The cap is never raised.
- **Setup count starts at 2** each time setup opens. The grid shows one LED per person (up to 9) and the length is shown on the screen.
- **Knob:** turning right (clockwise) always adds: people in setup step 1 and in `paused`, minutes in setup step 2, a higher score in `rating`.
- **Ring:** in setup step 1 it's a people gauge: it fills clockwise from the top, 20 people = the whole ring, and the whole fill is one colour (green up to 13 people, to yellow at 17, red at 20). In setup step 2, `paused` and `rating`, the lit LED sits under the line on the knob. Otherwise the ring is dark.
- **Alignment (once per box):** the knob only counts clicks. In `idle`, triple-press the knob. ALIGN 1/2: turn the line to point straight up, move the white light to the top with `<` `>`, press the knob. ALIGN 2/2: turn the knob exactly one full turn (back to the top), press. The box saves the top LED, the clicks per turn and, whenever the knob rests for 2 s, where the line points (NVS `meebo_ui`). Redo it only if the knob was turned while the box was off.
- **Text:** nothing on the 160×80 screen is smaller than size 2 (12×16 px per character); the label strip is 20 px tall.

## Brain → device (JSON)

| message | effect |
|---|---|
| `{"type":"ui","title":"ON TRACK","line":"12:04 left","color":"#22c55e"}` | Main screen. `title` is short, big font, drawn in `color`; long titles shrink or scroll. `line` is small text and scrolls when it's too long. It stays until the next `ui`. Optional `"score":0..100` is the overall meeting-quality percentage, displayed beside the clock. The title independently reports the current topic status. Omit `score` when unavailable or while answering a voice question. In `meeting` and `paused` the brain adds `"remaining_s":int`; the box then runs the "time left" clock itself (it also starts one from `setup_start`), so the countdown keeps ticking if WiFi or the brain drops. In `meeting` the brain also sends `"score":int` (0–100), the live on-topic score; the box shows it beside the clock as `87%  12:04`. Without `score` the line stays `12:04 left`. |
| `{"type":"toast","text":"PARKED","color":"#a78bfa","ms":2000}` | Temporary overlay. Afterwards the screen goes back to the last `ui`. |
| `{"type":"grid","mode":"solid","color":"#22c55e"}` | Light grid. `mode`: `solid`, `pulse` (about 1 Hz breathing) or `off`. |
| `{"type":"grid","mode":"bar","color":"#22c55e","value":0.6}` | Fills `round(value*9)` LEDs, bottom row first. Used for time left. |
| `{"type":"mode","mode":"idle"}` | Input mapping: `idle`, `meeting`, `paused` or `rating` (see Soft keys). `setup` is never sent, because the device enters it itself. Optional `"people":int` sets the headcount the device shows in `paused`. While in `setup`, the device ignores `idle`. |
| `{"type":"setup","title":"Q1 budget sync","minutes":25}` | Sent once when the box enters `setup` and a calendar event is on (or starts within 10 min). The box shows `title` on the setup screen's top line and sets the length to `minutes` (rounded to 5), unless the knob was already turned. It then reports the length with `setup_length`. Ignored outside `setup`. |
| `{"type":"rating","prompt":"RATE IT"}` | Shortcut for `mode=rating`. Knob turns pick 1–5, shown on the ring and the screen, and a press sends `rating`. | The brain asks once per person: `RATE 1/2`, `RATE 2/2`, then sends `mode` idle when everyone has rated (one rating per headcount). A new prompt resets the picker to 3.
| `{"type":"tone","rtttl":"n:d=16,o=6,b=180:c,e,g"}` | Short chime, played before spoken nudges. |
| `{"type":"volume","value":0.4}` | Speaker volume 0.0–1.0. |
| `{"type":"stop_audio"}` | Flush the playback buffer now. |

Muted state: in `meeting` and `paused`, the device shows MUTED on its own screen, with the grid dim purple, and ignores `ui` until it's unmuted. It still stores the latest `ui` so it can redraw it afterwards. Mute lasts until someone presses UNMUTE, including across meetings. Outside a meeting, a small purple "M" in the top-left corner shows it.

The device also draws its own screen in `setup` (event title, people and minutes) and in `paused` ("PAUSED" and the headcount), and keeps the latest `ui` for later. In `rating` it draws the score picker.

## Serial framing (transport B)

Board → laptop, one JSON object per line, alongside the normal Atech `event`, `ack` and `boot` lines:

```json
{"type":"meebo","payload":{ ...any device→brain message above... }}
{"type":"meebo_audio","b64":"<base64 of 1600 bytes PCM>"}
```

Laptop → board, as Atech actions (one line each, at most 4096 chars). Each action gets one `ack`. Wait for the ack before sending the next action.

```json
{"action":"meebo","value":"<brain→device JSON message as a string>"}
{"action":"meebo_pcm","value":"<base64, at most 3000 chars ≈ 70 ms>"}
{"action":"meebo_wifi","value":"{\"ssid\":\"...\",\"pass\":\"...\",\"brain\":\"ws://host:8765/ws/device\"}"}
{"action":"meebo_hello","value":""}
```

`meebo_hello` makes the board send its `hello` again. That way a bridge started after the board booted still learns the device id.

`meebo_pcm` is acked once the chunk is queued, not once it has played. A chunk that doesn't fit in the playback buffer is dropped and acked `ok:false`. `meebo_wifi` stores the settings in NVS (`Preferences`) and reconnects. `{"ssid":""}` clears them.

## Port map (14-port board, as plugged in)

The box is used in landscape: the screen is 160×80 (rotation 3). From the left: keyL, keyR, the screen, then the mic.

| Module | Atech id | Instance | Ports |
|---|---|---|---|
| Left soft key (Button V2.0, RGB) | `button` | `keyL` | 1 |
| Right soft key (Button V2.0, RGB) | `button` | `keyR` | 2 |
| Screen ST7735 160×80 | `st7735_tft` | `tft` | 3–4 |
| Microphone ICS-43434 | `microphone` | `mic` | 5–6 |
| Light Grid | `neopixel` | `grid` | 7 |
| USB-C power | (none) | | 8 |
| Speaker MAX98357A | `speaker` | `spk` | 9–10 |
| Temp & Humidity AHT20 | `aht20` | `th` | 11 |
| Knob + ring | `rotary_encoder` | `knob` | 13–14 |

There is no distance sensor any more, so the `door` and `presence` events are gone. Headcount comes from setup, the knob while paused, and the number of voices.
