"""Pretend to be the box: laptop mic up, laptop speaker down, keyboard for the keys and knob.

    .venv/bin/python sim_device.py [--brain ws://127.0.0.1:8765/ws/device] [--token T] [--no-audio]

Type keys and press Enter (several in one line run in order, e.g. "z..t"):
  z = left key (keyL)    x = right key (keyR)
  , = knob turn left     . = knob turn right
  t = knob press (tap)   d = knob double press   l = knob long press
  q = quit
What the keys do depends on the state, exactly as on the box (PROTOCOL.md, "Soft keys").
The sim prints the label strip after every change. --no-audio sends silence instead of
opening the laptop mic and speaker (for scripted runs).
"""

import argparse
import asyncio
import json
import queue
import sys
import threading
import time

import numpy as np
import websockets

RATE, FRAME = 16000, 1600  # 100 ms frames, as on the box
LENGTH_STEP, LENGTH_MIN, LENGTH_MAX, LENGTH_DEFAULT = 5, 5, 120, 30  # minutes; one knob detent = 5 min
PEOPLE_MIN, PEOPLE_MAX = 1, 20
KEY_MIC_GATE_S = 0.2


class Box:
    """The device-side state machine of firmware/project.yaml, minus the hardware."""

    def __init__(self) -> None:
        self.mode = "idle"  # idle | setup | meeting | paused | rating
        self.muted = False
        self.people = 2
        self.minutes = LENGTH_DEFAULT
        self.length_touched = False
        self.step = 0  # setup: 0 = people, 1 = minutes
        self.title = ""
        self.rating = 3
        self.key_at = 0.0

    def keys(self) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
        """(label, colour) for keyL and keyR; None = dark, no chip."""
        m = self.mode
        if m == "idle":
            return ("START", "green"), None
        if m == "setup":
            if self.step == 0:
                return ("QUIT", "red"), ("NEXT", "green")
            return ("BACK", "grey"), ("START", "green")
        if m in ("meeting", "paused"):
            left = ("UNMUTE", "purple") if self.muted else ("MUTE", "white")
            right = ("PAUSE", "amber") if m == "meeting" else ("RESUME", "green, breathing")
            return left, right
        return None, ("SKIP", "grey")

    def strip(self) -> str:
        chip = lambda k: f"{k[0]} ({k[1]})" if k else "-"
        left, right = self.keys()
        extra = ""
        if self.mode == "setup":
            extra = f"   [setup] {self.people} people (turn to set)" if self.step == 0 else f"   [setup] {self.title or 'how long?'}: {self.minutes} min (turn to set)"
        elif self.mode == "paused":
            extra = f"   [paused] {self.people} people"
        elif self.mode == "rating":
            extra = f"   [rating] {self.rating}/5"
        return f"[keys] L: {chip(left)} | R: {chip(right)}   mode={self.mode}{' MUTED' if self.muted else ''}{extra}"

    def mic_open(self) -> bool:
        return self.mode == "meeting" and not self.muted and time.monotonic() - self.key_at >= KEY_MIC_GATE_S


async def main(url: str, audio: bool) -> None:
    mic_q: queue.Queue[bytes] = queue.Queue(maxsize=50)
    play_buf = bytearray()
    play_lock = threading.Lock()
    state = {"silent_until": 0.0}
    box = Box()

    def on_mic(indata, frames, t, status):
        if not mic_q.full():
            mic_q.put(bytes(indata))

    def on_speaker(outdata, frames, t, status):
        need = frames * 2
        if box.mode == "paused":  # held, not dropped
            outdata[:] = b"\0" * need
            return
        with play_lock:
            chunk = bytes(play_buf[:need])
            del play_buf[:need]
        if chunk:
            state["silent_until"] = time.monotonic() + 0.3  # half duplex, like the box
        outdata[:] = chunk.ljust(need, b"\0")

    keys: queue.Queue[str] = queue.Queue()
    threading.Thread(target=lambda: [keys.put(line.strip()) for line in sys.stdin], daemon=True).start()

    if audio:
        import sounddevice as sd

        streams = [
            sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME, callback=on_mic),
            sd.RawOutputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=320, callback=on_speaker),
        ]
        for s in streams:
            s.start()

    async for ws in websockets.connect(url):
        try:
            await ws.send(json.dumps({"type": "hello", "device": "meebo-sim", "fw": "sim", "transport": "sim", "muted": box.muted, "paused": box.mode == "paused"}))
            print("connected; keys: z x , . t d l q")
            print(box.strip())

            async def event(key, value):
                await ws.send(json.dumps({"type": "event", "key": key, "value": value}))

            def set_mode(m: str) -> None:
                if m == "setup" and box.mode != "setup":
                    box.people, box.minutes, box.length_touched, box.title, box.step = 2, LENGTH_DEFAULT, False, "", 0
                if m == "rating" and box.mode != "rating":
                    box.rating = 3
                if box.mode == "paused" and m not in ("paused", "meeting"):
                    with play_lock:
                        play_buf.clear()  # the meeting is over: drop what was held
                box.mode = m

            async def uplink():
                last_level, sent, next_at = 0.0, 0, time.monotonic()
                while True:
                    if audio:
                        try:
                            pcm = mic_q.get_nowait()
                        except queue.Empty:
                            await asyncio.sleep(0.02)
                            continue
                    else:
                        next_at += FRAME / RATE
                        await asyncio.sleep(max(0.0, next_at - time.monotonic()))
                        pcm = b"\0" * (FRAME * 2)
                    if time.monotonic() - last_level > 1:
                        s = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
                        await event("level", {"rms": int(np.sqrt(np.mean(s**2))), "peak": int(np.abs(s).max())})
                        last_level = time.monotonic()
                    if box.mic_open() and time.monotonic() > state["silent_until"]:
                        await ws.send(pcm)
                        sent += 1
                        if sent % 50 == 0:
                            print(f"\r[mic] {sent} frames sent")

            async def downlink():
                async for msg in ws:
                    if isinstance(msg, bytes):
                        with play_lock:
                            play_buf.extend(msg)
                        continue
                    m = json.loads(msg)
                    if m["type"] == "ui":
                        print(f"\r[screen] {m['title']:<10} {m['line']}")
                    elif m["type"] == "mode":
                        if "people" in m:
                            box.people = max(PEOPLE_MIN, min(PEOPLE_MAX, int(m["people"])))
                        want = m["mode"] if m["mode"] in ("meeting", "paused", "rating") else "idle"
                        if not (box.mode == "setup" and want == "idle"):  # setup belongs to the box
                            set_mode(want)
                        print(f"\r[mode] {m['mode']}")
                        print(box.strip())
                    elif m["type"] == "setup":
                        if box.mode == "setup":
                            box.title = m.get("title", "")
                            if m.get("minutes") and not box.length_touched:
                                box.minutes = max(LENGTH_MIN, min(LENGTH_MAX, int(m["minutes"])))
                                await event("setup_length", box.minutes)
                            print(f"\r[setup] {box.title}: {box.people} people, {box.minutes} min")
                    elif m["type"] == "rating":
                        set_mode("rating")
                        print(f"\r[rating] {m.get('prompt')}")
                        print(box.strip())
                    elif m["type"] != "grid":
                        print(f"\r[{m['type']}] {json.dumps({k: v for k, v in m.items() if k != 'type'})}")

            async def key(left: bool) -> None:
                label = box.keys()[0 if left else 1]
                if not label:
                    print("(dark key, nothing happens)")
                    return
                box.key_at = time.monotonic()  # the click stays out of the transcript
                m = box.mode
                if m == "idle":
                    set_mode("setup")
                    await event("setup_people", box.people)
                    await event("setup_length", box.minutes)
                elif m == "setup" and box.step == 0 and left:
                    await event("setup_cancel", "key")  # QUIT
                    set_mode("idle")
                elif m == "setup" and box.step == 0:
                    await setup_next()  # NEXT
                elif m == "setup":
                    if left:
                        box.step = 0  # BACK
                    else:
                        await setup_next()  # START
                elif m in ("meeting", "paused"):
                    if left:
                        box.muted = not box.muted  # local, like the box
                        await event("muted", box.muted)
                    elif m == "meeting":
                        set_mode("paused")
                        await event("paused", True)
                    else:
                        set_mode("meeting")
                        await event("paused", False)
                elif m == "rating":
                    await event("rating_skip", 1)
                    set_mode("idle")

            async def change_people(by: int) -> None:
                before = box.people
                box.people = max(PEOPLE_MIN, min(PEOPLE_MAX, box.people + by))
                if box.people != before:
                    await event("setup_people", box.people)

            async def setup_next() -> None:
                if box.step == 0:
                    box.step = 1
                    return
                await event("setup_start", {"people": box.people, "minutes": box.minutes})
                set_mode("meeting")  # the brain confirms with mode=meeting

            async def turn(step: int) -> None:
                if box.mode == "rating":
                    box.rating = max(1, min(5, box.rating + step))
                elif box.mode == "setup" and box.step == 0:
                    await change_people(step)
                elif box.mode == "setup":
                    before = box.minutes
                    box.length_touched = True
                    box.minutes = max(LENGTH_MIN, min(LENGTH_MAX, box.minutes + step * LENGTH_STEP))
                    if box.minutes != before:
                        await event("setup_length", box.minutes)
                elif box.mode == "paused":
                    before = box.people
                    box.people = max(PEOPLE_MIN, min(PEOPLE_MAX, box.people + step))
                    if box.people != before:
                        await event("setup_people", box.people)

            async def press(gesture: str) -> None:
                box.key_at = time.monotonic()
                m = box.mode
                if gesture == "long":
                    if m == "setup":
                        await event("setup_cancel", "knob")
                        set_mode("idle")
                    else:
                        await event("knob_long", 1)
                elif m == "rating":
                    await event("rating", box.rating)
                elif m == "setup":
                    await setup_next()
                elif m == "meeting":
                    await event("knob_tap" if gesture == "tap" else "knob_double", 1)

            async def keyboard():
                actions = {
                    "z": lambda: key(True), "x": lambda: key(False),
                    ",": lambda: turn(-1), ".": lambda: turn(1),
                    "t": lambda: press("tap"), "d": lambda: press("double"), "l": lambda: press("long"),
                }
                while True:
                    try:
                        line = keys.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(0.05)
                        continue
                    for k in line:
                        if k == "q":
                            return
                        if k in actions:
                            await actions[k]()
                    if line:
                        print(box.strip())

            kb = asyncio.create_task(keyboard())
            tasks = [kb, asyncio.create_task(uplink()), asyncio.create_task(downlink())]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            if kb in done:
                return  # q
            for t in done:
                t.result()  # re-raises ConnectionClosed
            raise websockets.ConnectionClosed(None, None)
        except websockets.ConnectionClosed:
            print("brain went away, reconnecting…")
            continue


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--brain", default="ws://127.0.0.1:8765/ws/device")
    p.add_argument("--token", default="")
    p.add_argument("--no-audio", action="store_true", help="send silence; don't open the laptop mic or speaker")
    a = p.parse_args()
    url = a.brain + ("&" if "?" in a.brain else "?") + "id=meebo-sim" + (f"&token={a.token}" if a.token else "")
    try:
        asyncio.run(main(url, audio=not a.no_audio))
    except (KeyboardInterrupt, SystemExit):
        pass
