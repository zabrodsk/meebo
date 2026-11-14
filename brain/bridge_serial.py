#!/usr/bin/env python3
"""Serial bridge: the Meebo box on USB <-> the brain's device WebSocket.

Transport B of PROTOCOL.md, for when the box cannot join the venue WiFi.

Board -> brain:  {"type":"meebo","payload":{...}}  -> WS text frame (the payload)
                 {"type":"meebo_audio","b64":"..."} -> WS binary frame (raw PCM)
Brain -> board:  WS text   -> {"action":"meebo","value":"<json>"}
                 WS binary -> {"action":"meebo_pcm","value":"<base64>"}, <= 3000 chars each
Every action waits for the board's ack before the next one goes out.

The WebSocket opens as <brain>?id=<device> once the board's hello names the
device. `meebo_hello` (a serial-only action) asks the board to say hello again,
so the bridge can start after the board and re-announce it on every reconnect.

    brain/.venv/bin/python brain/bridge_serial.py [--port /dev/cu.usbmodem101] \
        [--brain ws://127.0.0.1:8765/ws/device]
    brain/.venv/bin/python brain/bridge_serial.py --wifi SSID PASSWORD ws://HOST:8765/ws/device
    brain/.venv/bin/python brain/bridge_serial.py --wifi "" "" ""      # forget WiFi
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import logging
import signal
import sys
import threading
import time

import serial
import websockets
from serial.tools import list_ports

DEFAULT_BRAIN = "ws://127.0.0.1:8765/ws/device"
ESPRESSIF_VID = 0x303A
PCM_CHUNK_BYTES = 2250          # -> exactly 3000 base64 characters
WS_AUDIO_FRAME_BYTES = 3200     # 100 ms of 16 kHz s16le mono
MAX_ACTION_LINE = 4095          # the board keeps at most 4095 characters of a line
ACK_TIMEOUT_S = 2.0
RETRY_S = 2.0
HELLO_RETRY_S = 3.0
STATS_EVERY_S = 10.0
MAX_PENDING_ACTIONS = 400       # ~28 s of PCM; beyond this the brain is far ahead

log = logging.getLogger("bridge")


def find_port() -> str | None:
    ports = list(list_ports.comports())
    for p in ports:
        if p.vid == ESPRESSIF_VID:
            return p.device
    for p in ports:
        if "usbmodem" in p.device or "ttyACM" in p.device:
            return p.device
    return None


def action_line(key: str, value: str) -> bytes:
    return (json.dumps({"action": key, "value": value}) + "\n").encode()


class SerialPort:
    """The board's USB port: a reader thread feeding complete lines to asyncio."""

    def __init__(self, device: str, loop: asyncio.AbstractEventLoop, lines: asyncio.Queue):
        # exclusive: two readers on one port each get half the bytes.
        self.ser = serial.Serial(device, 115200, timeout=0.2, write_timeout=2.0, exclusive=True)
        self.loop = loop
        self.lines = lines
        self.closed = asyncio.Event()
        self.closing = False
        self._write_lock = threading.Lock()
        threading.Thread(target=self._read_forever, name="serial-reader", daemon=True).start()

    def _read_forever(self) -> None:
        buf = b""
        try:
            while True:
                chunk = self.ser.read(self.ser.in_waiting or 1)
                if not chunk:
                    continue
                buf += chunk
                *complete, buf = buf.split(b"\n")
                for raw in complete:
                    line = raw.decode("utf-8", "replace").strip()
                    if line:
                        self.loop.call_soon_threadsafe(self.lines.put_nowait, line)
        except (serial.SerialException, OSError, TypeError) as exc:
            if not self.closing:
                log.warning("serial: %s", exc)
        finally:
            self.loop.call_soon_threadsafe(self.closed.set)

    def write(self, data: bytes) -> None:
        with self._write_lock:
            self.ser.write(data)

    def close(self) -> None:
        self.closing = True
        try:
            self.ser.close()
        except (serial.SerialException, OSError):
            pass


class Bridge:
    def __init__(self, port: str | None, brain: str, device_id: str | None):
        self.port = port
        self.brain = brain
        self.device_id = device_id
        self.hello: dict | None = None
        self.have_id = asyncio.Event()
        self.hello_seen = asyncio.Event()
        if device_id:
            self.have_id.set()
        self.ws: websockets.ClientConnection | None = None
        self.serial: SerialPort | None = None
        self.actions: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        self.pending_ack: tuple[str, asyncio.Future] | None = None
        self.audio_buf = b""
        self.stats = dict.fromkeys(
            ["audio_up", "json_up", "dropped_up", "json_down", "pcm_down", "rejected", "no_ack"], 0)

    # ------------------------------------------------------------ serial side

    async def run(self) -> None:
        asyncio.create_task(self._ws_forever())
        asyncio.create_task(self._stats_forever())
        while True:
            device = self.port or find_port()
            if not device:
                log.info("no board on USB; retrying")
                await asyncio.sleep(RETRY_S)
                continue
            lines: asyncio.Queue[str] = asyncio.Queue()
            try:
                self.serial = SerialPort(device, asyncio.get_running_loop(), lines)
            except serial.SerialException as exc:
                log.warning("cannot open %s: %s", device, exc)
                await asyncio.sleep(RETRY_S)
                continue
            log.info("serial: %s open", device)
            self._drain_actions()
            self.hello_seen.clear()
            tasks = [asyncio.create_task(self._read_lines(lines)),
                     asyncio.create_task(self._send_actions()),
                     asyncio.create_task(self._ask_hello())]
            await self.serial.closed.wait()
            for t in tasks:
                t.cancel()
            self.serial.close()
            self.serial = None
            log.warning("serial: lost %s; reopening", device)
            await asyncio.sleep(RETRY_S)

    async def _ask_hello(self) -> None:
        # A hello can be lost while the board's USB buffer is still full of audio
        # queued before we opened the port, so ask until one arrives.
        while not self.hello_seen.is_set():
            self.actions.put_nowait(("meebo_hello", ""))
            try:
                await asyncio.wait_for(self.hello_seen.wait(), HELLO_RETRY_S)
            except asyncio.TimeoutError:
                pass

    def close(self) -> None:
        if self.serial is not None:
            self.serial.close()

    async def _read_lines(self, lines: asyncio.Queue) -> None:
        while True:
            line = await lines.get()
            if not line.startswith("{"):
                log.debug("board: %s", line)
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                log.debug("board (bad json): %.120s", line)
                continue
            kind = msg.get("type")
            if kind == "meebo_audio":
                await self._forward_audio(msg.get("b64", ""))
            elif kind == "meebo":
                await self._forward_json(msg.get("payload") or {})
            elif kind == "ack":
                self._on_ack(msg.get("payload") or {})
            elif kind == "boot":
                log.info("board booted (reset: %s, free heap %s)",
                         msg["payload"].get("reset_reason"), msg["payload"].get("free_heap"))
            elif kind == "event" and str(msg.get("payload", {}).get("key", "")).startswith("meebo_"):
                p = msg["payload"]
                log.info("board %s: %s", p["key"], json.dumps(p.get("value")))

    async def _forward_audio(self, b64: str) -> None:
        # Serial lines carry 50 ms; the WebSocket gets the protocol's 100 ms frames.
        if self.ws is None:
            self.audio_buf = b""
            self.stats["dropped_up"] += 1
            return
        try:
            self.audio_buf += base64.b64decode(b64)
            while len(self.audio_buf) >= WS_AUDIO_FRAME_BYTES:
                frame, self.audio_buf = self.audio_buf[:WS_AUDIO_FRAME_BYTES], self.audio_buf[WS_AUDIO_FRAME_BYTES:]
                await self.ws.send(frame)
                self.stats["audio_up"] += 1
        except (ValueError, websockets.WebSocketException):
            self.stats["dropped_up"] += 1

    async def _forward_json(self, payload: dict) -> None:
        if payload.get("type") == "hello":
            self.hello = payload
            self.hello_seen.set()
            device = payload.get("device")
            if device and device != self.device_id:
                log.info("device: %s (fw %s)", device, payload.get("fw"))
                self.device_id = device
                self.have_id.set()
                if self.ws is not None:
                    await self.ws.close()   # reopen under the new id
                    return
        if self.ws is None:
            self.stats["dropped_up"] += 1
            return
        try:
            await self.ws.send(json.dumps(payload, separators=(",", ":")))
            self.stats["json_up"] += 1
        except websockets.WebSocketException:
            self.stats["dropped_up"] += 1

    def _on_ack(self, payload: dict) -> None:
        if self.pending_ack and payload.get("action") == self.pending_ack[0]:
            fut = self.pending_ack[1]
            if not fut.done():
                fut.set_result(payload)

    async def _send_actions(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            key, value = await self.actions.get()
            line = action_line(key, value)
            if len(line) - 1 > MAX_ACTION_LINE:
                log.warning("dropped %s: %d chars is over the board's line limit", key, len(line))
                continue
            fut = loop.create_future()
            self.pending_ack = (key, fut)
            await loop.run_in_executor(None, self.serial.write, line)
            try:
                ack = await asyncio.wait_for(fut, ACK_TIMEOUT_S)
            except asyncio.TimeoutError:
                self.stats["no_ack"] += 1
                log.warning("no ack for %s", key)
                continue
            finally:
                self.pending_ack = None
            if not ack.get("ok"):
                self.stats["rejected"] += 1
                if key == "meebo_hello" and self.hello and self.ws is not None:
                    # Older firmware without meebo_hello: replay the last hello seen.
                    await self.ws.send(json.dumps(self.hello, separators=(",", ":")))
                elif key != "meebo_pcm":
                    log.warning("board rejected %s: %s", key, ack.get("error"))

    def _drain_actions(self) -> None:
        while not self.actions.empty():
            self.actions.get_nowait()

    def _queue(self, key: str, value: str) -> None:
        if self.serial is None:
            return
        if key == "meebo_pcm" and self.actions.qsize() >= MAX_PENDING_ACTIONS:
            self.stats["rejected"] += 1
            return
        self.actions.put_nowait((key, value))

    # ---------------------------------------------------------------- WS side

    async def _ws_forever(self) -> None:
        while True:
            await self.have_id.wait()
            sep = "&" if "?" in self.brain else "?"
            url = f"{self.brain}{sep}id={self.device_id}"
            try:
                async with websockets.connect(url, max_size=2**20, ping_interval=20) as ws:
                    self.ws = ws
                    log.info("brain: connected %s", url)
                    self._queue("meebo_hello", "")   # the brain hears hello first
                    async for frame in ws:
                        if isinstance(frame, bytes):
                            for i in range(0, len(frame), PCM_CHUNK_BYTES):
                                self._queue("meebo_pcm", base64.b64encode(frame[i:i + PCM_CHUNK_BYTES]).decode())
                                self.stats["pcm_down"] += 1
                        else:
                            self._queue("meebo", frame)
                            self.stats["json_down"] += 1
                log.warning("brain: connection closed")
            except (OSError, websockets.WebSocketException, asyncio.TimeoutError) as exc:
                log.warning("brain: %s", exc or type(exc).__name__)
            finally:
                self.ws = None
            await asyncio.sleep(RETRY_S)

    async def _stats_forever(self) -> None:
        while True:
            await asyncio.sleep(STATS_EVERY_S)
            s = self.stats
            if any(s.values()):
                log.info("up: %d audio, %d json, %d dropped | down: %d json, %d pcm, %d rejected, %d no-ack",
                         s["audio_up"], s["json_up"], s["dropped_up"],
                         s["json_down"], s["pcm_down"], s["rejected"], s["no_ack"])
                self.stats = dict.fromkeys(s, 0)


def store_wifi(port: str | None, ssid: str, password: str, brain: str) -> int:
    """One shot: send meebo_wifi, wait for the ack. The password is never logged."""
    device = port or find_port()
    if not device:
        log.error("no board on USB")
        return 1
    value = json.dumps({"ssid": ssid, "pass": password, "brain": brain} if ssid else {"ssid": ""})
    with serial.Serial(device, 115200, timeout=0.2, write_timeout=2.0, exclusive=True) as ser:
        ser.reset_input_buffer()
        ser.write(action_line("meebo_wifi", value))
        deadline = time.monotonic() + 5.0
        buf = b""
        while time.monotonic() < deadline:
            buf += ser.read(ser.in_waiting or 1)
            *lines, buf = buf.split(b"\n")
            for raw in lines:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("type") == "ack" and msg.get("payload", {}).get("action") == "meebo_wifi":
                    if msg["payload"].get("ok"):
                        log.info("stored WiFi '%s' -> %s (password not shown)" if ssid else "cleared WiFi settings",
                                 *((ssid, brain) if ssid else ()))
                        return 0
                    log.error("board refused: %s", msg["payload"].get("error"))
                    return 1
    log.error("no ack from the board on %s", device)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Relay a Meebo box on USB serial to the brain WebSocket.")
    ap.add_argument("--port", help="serial device (default: first Espressif USB port)")
    ap.add_argument("--brain", default=DEFAULT_BRAIN, help=f"brain device endpoint (default {DEFAULT_BRAIN})")
    ap.add_argument("--id", help="device id to use before the board's hello arrives")
    ap.add_argument("--wifi", nargs=3, metavar=("SSID", "PASS", "BRAIN_URL"),
                    help='store WiFi settings on the board and exit (SSID "" clears them)')
    ap.add_argument("-v", "--verbose", action="store_true", help="also log the board's other serial lines")
    args = ap.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("websockets").setLevel(logging.WARNING)

    if args.wifi:
        return store_wifi(args.port, *args.wifi)
    asyncio.run(run_until_signal(Bridge(args.port, args.brain, args.id)))
    return 0


async def run_until_signal(bridge: Bridge) -> None:
    # Explicit handlers: a background job started by a non-interactive shell
    # inherits SIGINT as ignored, and would otherwise never stop on Ctrl-C/kill -INT.
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    task = asyncio.create_task(bridge.run())
    await stop.wait()
    task.cancel()
    bridge.close()
    log.info("stopped")


if __name__ == "__main__":
    sys.exit(main())
