# firmware

Atech project targeting the **14port** board.

Edit `project.yaml` to place modules, then:

```bash
atech describe .   # what is placed, each module's API, events and actions
atech validate .
atech build .
atech upload .
atech monitor      # events from the board
```

Working with a coding agent? `AGENTS.md` / `CLAUDE.md` in this folder tell it how
to use the SDK (same text as `atech guide`).

Audio playback regression check, without touching the board:

```bash
python3 firmware/tests/test_playback.py  # run from honesty-box/
python3 firmware/tests/test_link_recovery.py
python3 firmware/tests/test_socket_deadline.py
python3 firmware/tests/test_cache_upload.py
```

This compiles the actual playback task with a simulated WiFi schedule and
128 ms speaker DMA. It checks sample order, short clips, pause/resume, flush,
overflow, and recovery after a gap. In the delayed-packet case, firmware
0.2.0 produces one audible gap in the simulation; 0.2.1-audio produces none.
The longer interruption case goes from two gaps to one, since buffering
cannot hide an interruption longer than the audio reserve. Physical listening
and the heartbeat's audio counters still need checking after flashing.

Firmware 0.3.6 bounds each TCP write to three seconds. A failed or incomplete
WebSocket frame closes its socket, so a slow heartbeat cannot indefinitely block
microphone audio or QUIT. A UI-task watchdog requests reconnect after ten seconds
without incoming traffic, and resets the WiFi interface if the network task makes
no progress for eight seconds. It preserves pause and pending QUIT state. The
heartbeat includes `link.recoveries` for monitoring. Text queue producers share a
mutex because FreeRTOS message buffers require one writer at a time.
Heartbeat pings remain enabled, but a delayed PONG behind cached audio does not
disconnect a connection that is receiving data. The no-traffic watchdog handles
dead peers. Serial diagnostics distinguish incomplete socket writes from closes.
The original one-second deadline cut off partial microphone packets during
hotspot retransmissions. The network loop now checks incoming controls after
each microphone frame, rather than sending four frames in succession.

The host tests exercise the actual socket writer, watchdog and QUIT retry code.
Hardware verification must also cover continuous microphone streaming and
Pause → Quit, including reconnection. Use a raw POSIX serial reader without
changing DTR/RTS for diagnostics; opening this board through pyserial can reset it.

Firmware 0.3.4 acknowledges each cache-upload chunk after writing it to flash,
so a new warning clip cannot flood the receive queue while the microphone streams.
Failed uploads clear their state. If WebSocket connections keep failing for 30
seconds while WiFi reports connected, the watchdog rejoins WiFi without rebooting.

Firmware 0.3.5 initializes the box's embedded 2 MB QSPI PSRAM before allocating
audio queues. The Atech SDK's generic board profile leaves Arduino's PSRAM helpers
disabled, so `meebo_psram.c` uses the corresponding ESP-IDF initialization, memory
test and heap-registration calls. It never tests memory already registered with
the allocator. Audio queues retain their internal-RAM fallback. Boot diagnostics
read PSRAM capacity directly from the heap allocator.

Hardware verification on 14 Nov, firmware 0.3.6: an 80.2-second live meeting
completed four clips, including a new upload and the bad-air warning, with one
continuous connection, no reconnects, and no playback underruns. Live transcription
changed 17 times, produced 10 committed segments, and triggered 16 topic checks.
Internal free heap stayed above 115 KB. Ending the test opened ratings while the
box remained connected. Measurements are in
`../brain/tests/results/air-warning-recovery-036.json`.
