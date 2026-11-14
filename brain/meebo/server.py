"""HTTP + WebSocket entry point. Run: .venv/bin/python -m meebo.server"""

import asyncio
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import calendar_graph
from .config import BRAIN_DIR, settings
from .room import DeviceLink, Room
from .stt import Segment

log = logging.getLogger("meebo")
room = Room()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(room.run())
    # Always polled: the mock Teams connection can switch the calendar on from the dashboard.
    cal = asyncio.create_task(calendar_graph.run(room))
    log.info(
        "brain up: stt=%s llm=%s tts=%s demo=%s token=%s",
        f"{'scribe live + ' if settings.stt == 'both' else ''}gemini {settings.gemini_stt_model} every {settings.gemini_chunk_s:.0f} s"
        if settings.stt in ("gemini", "both")
        else settings.stt_model if settings.stt == "scribe" and settings.has_stt else "mock",
        settings.llm_model or "heuristic",
        "elevenlabs" if settings.elevenlabs_key else "off",
        settings.demo,
        "on" if settings.device_token else "off",
    )
    log.info("calendar: %s", {"teams": "mock Microsoft Teams", "fake": "fake event", "graph": calendar_graph.CALENDAR or "me"}.get(
        calendar_graph.source(), "off (no MS_CLIENT_ID or MEEBO_FAKE_EVENT; connect Teams on the dashboard)"))
    yield
    task.cancel()
    cal.cancel()


app = FastAPI(title="Meebo brain", lifespan=lifespan)
# The dashboard build (brain/dashboard, `npm run build`) writes index.html plus hashed assets here.
app.mount("/assets", StaticFiles(directory=BRAIN_DIR / "static" / "assets", check_dir=False), name="assets")


def _authorized(token: str | None) -> bool:
    return not settings.device_token or secrets.compare_digest(token or "", settings.device_token)


def _check(request: Request) -> None:
    if not _authorized(request.query_params.get("token") or request.headers.get("x-meebo-token")):
        raise HTTPException(401, "bad token")


# ---------------------------------------------------------------- WebSockets
@app.websocket("/ws/device")
async def device_ws(ws: WebSocket):
    if not _authorized(ws.query_params.get("token")):
        await ws.close(code=4401)
        return
    await ws.accept()
    link = DeviceLink(ws, ws.query_params.get("id") or "meebo-unknown")
    try:
        await room.attach(link)
        while not link.closed and room.device is link:
            msg = await ws.receive()
            if link.closed or room.device is not link:
                break
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes"):
                await room.on_device_audio(msg["bytes"])
            elif msg.get("text"):
                try:
                    await room.on_device_json(link, json.loads(msg["text"]))
                except ValueError:
                    log.warning("bad json from device: %.80s", msg["text"])
    except WebSocketDisconnect:
        pass
    finally:
        await room.detach(link)


@app.websocket("/ws/ui")
async def ui_ws(ws: WebSocket):
    if not _authorized(ws.query_params.get("token")):
        await ws.close(code=4401)
        return
    await ws.accept()
    room.ui_clients.add(ws)
    try:
        await ws.send_text(json.dumps(room.state()))
        while True:
            await ws.receive_text()
    except Exception:  # disconnect, or closed by room.broadcast after a failed send
        pass
    finally:
        room.ui_clients.discard(ws)
        room._ui_locks.pop(ws, None)


# ---------------------------------------------------------------- HTTP
class StartBody(BaseModel):
    title: str
    agenda: str = ""
    minutes: float = 30
    invitees: list[str] = []
    organizer: str = ""


class TextBody(BaseModel):
    text: str
    speaker: str = "speaker_0"
    emotion: str = ""  # as Gemini would hear it (gemini_stt.EMOTIONS); "" = a live line
    intensity: float = 0.0


class RateBody(BaseModel):
    value: int
    meeting_id: str | None = None
    turn: int | None = None


class SpeakerNameBody(BaseModel):
    meeting_id: str
    speaker_id: str
    name: str


@app.get("/")
async def dashboard():
    return FileResponse(BRAIN_DIR / "static" / "index.html")


# ---------------------------------------------------------------- speaker test page
SPEAKER_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Meebo speaker test</title><style>
body{font:16px system-ui;margin:24px auto;max-width:520px;padding:0 16px;background:#fafafa;color:#111}
h1{font-size:20px}button{font:inherit;padding:10px 16px;margin:4px 4px 4px 0;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
textarea{width:100%;font:inherit;padding:8px;box-sizing:border-box}#log{font:13px ui-monospace,monospace;white-space:pre-wrap;color:#444;margin-top:12px}
</style></head><body><h1>Meebo speaker test</h1>
<p>1. Beep: a tone made on the box itself (tests the speaker hardware).</p>
<button onclick="post('/api/test/tone',{})">Beep</button>
<p>2. Speak: text in the box's voice, sent from the brain as audio.</p>
<textarea id="t" rows="2">Right, you donuts! Five minutes. Make a bloody decision!</textarea>
<button onclick="post('/api/say',{text:document.getElementById('t').value})">Speak</button>
<p>3. Volume: <input id="v" type="range" min="0" max="100" value="20" oninput="vl.textContent=this.value+'%'"> <span id="vl">20%</span>
<button onclick="post('/api/test/volume',{value:document.getElementById('v').value/100})">Set</button></p>
<div id="log"></div>
<script>
const q=location.search;
async function post(path,body){const r=await fetch(path+q,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 log(path+' -> '+r.status);setTimeout(state,1500);setTimeout(state,4000);}
async function state(){try{const s=await (await fetch('/api/state'+q)).json();const d=s.device||{};
 log('box '+(d.connected?'connected':'OFFLINE')+', speaker queue: '+(d.playback||'-')+', muted: '+s.muted+', mode: '+s.phase);}catch(e){log('state failed')}}
function log(t){const l=document.getElementById('log');l.textContent=new Date().toLocaleTimeString()+'  '+t+'\n'+l.textContent;}
state();
</script></body></html>"""


class ValueBody(BaseModel):
    value: float = 0.4


@app.get("/speaker")
async def speaker_page(request: Request):
    _check(request)
    from fastapi.responses import HTMLResponse

    return HTMLResponse(SPEAKER_PAGE)


@app.post("/api/test/tone")
async def test_tone(request: Request):
    _check(request)
    await room.send({"type": "tone", "rtttl": "test:d=4,o=5,b=140:c6,e6,g6,c7"})
    return {"ok": bool(room.device)}


@app.post("/api/test/volume")
async def test_volume(body: ValueBody, request: Request):
    _check(request)
    await room.send({"type": "volume", "value": max(0.0, min(1.0, body.value))})
    return {"ok": bool(room.device)}


@app.get("/favicon.svg")
async def favicon():
    return FileResponse(BRAIN_DIR / "static" / "favicon.svg")


@app.get("/api/state")
async def state(request: Request):
    _check(request)
    return room.state()


@app.get("/api/insights")
async def insights(request: Request, days: int = 28):
    _check(request)
    return room.insights(max(1, min(days, 366)))

@app.get("/api/meetings/{meeting_id}")
async def meeting_report(meeting_id: str, request: Request):
    """One kept meeting's report, for the manager tab's drill-down (history has more than the live 20)."""
    _check(request)
    for h in room.history:
        if h["id"] == meeting_id:
            return h
    raise HTTPException(404, "no such meeting")

@app.post("/api/meeting/start")
async def start(body: StartBody, request: Request):
    _check(request)
    m = await room.start_meeting(body.title, body.agenda, body.minutes, body.invitees, organizer=body.organizer)
    return {"id": m.id}


@app.post("/api/meeting/end")
async def end(request: Request):
    _check(request)
    room.spawn(room.end_meeting())
    return {"ok": True}


@app.post("/api/meeting/speaker")
async def name_speaker(body: SpeakerNameBody, request: Request):
    _check(request)
    m = room.meeting
    if not m or m.id != body.meeting_id or room.phase != "meeting":
        raise HTTPException(409, "this meeting is no longer active")
    spk = m.resolve(body.speaker_id)
    if spk not in m.speaker_ids():
        raise HTTPException(404, "speaker not found")
    name = " ".join(body.name.split())
    if len(name) > 80:
        raise HTTPException(422, "name must be at most 80 characters")
    m.speaker_names[spk] = name
    await room.broadcast()
    return {"ok": True}


@app.post("/api/action")
async def action(request: Request):
    _check(request)
    if room.phase == "meeting":
        room.spawn(room.add_action_item())
    return {"ok": room.phase == "meeting"}


@app.post("/api/park")
async def park(request: Request):
    _check(request)
    if room.phase == "meeting":
        room.spawn(room.park_topic())
    return {"ok": room.phase == "meeting"}


@app.post("/api/rate")
async def rate(body: RateBody, request: Request):
    _check(request)
    m = room.meeting
    if (not m or (body.meeting_id is not None and body.meeting_id != m.id)
            or (body.turn is not None and body.turn != len(m.ratings))):
        raise HTTPException(409, "the rating turn has changed")
    if not await room.add_rating(body.value):
        raise HTTPException(409, "wait for the next score prompt")
    return {"ok": True}


@app.post("/api/say")
async def say(body: TextBody, request: Request):
    _check(request)
    room.spawn(room.say(body.text))
    return {"ok": True}


class TeamsBody(BaseModel):
    account: str | None = None


@app.post("/api/calendar/teams/connect")
async def teams_connect(request: Request, body: TeamsBody | None = None):
    """Mock "Connect Microsoft Teams": no Microsoft login, the calendar switches to the demo Teams agenda."""
    _check(request)
    status = calendar_graph.teams_connect(body.account if body else None)
    await calendar_graph.refresh(room)
    await room.broadcast()
    return status | {"events": len(room.calendar)}


@app.post("/api/calendar/teams/disconnect")
async def teams_disconnect(request: Request):
    _check(request)
    status = calendar_graph.teams_disconnect()
    try:
        await calendar_graph.refresh(room)
    except Exception as e:  # Graph may be down; the 30 s poll will catch up
        log.warning("calendar refresh after disconnect failed: %s", e)
    await room.broadcast()
    return status


@app.post("/api/inject")
async def inject(body: TextBody, request: Request):
    """Add a transcript line by hand: rehearse drift and nudges without anyone talking."""
    _check(request)
    if not room.meeting or room.phase != "meeting":
        raise HTTPException(409, "no meeting in progress")
    words = len(body.text.split())
    seg = Segment(t=time.time(), text=body.text, talk={body.speaker: words / 2.8}, runs=[(body.speaker, body.text)],
                  emotion=body.emotion, intensity=body.intensity)
    await room._on_segment(seg)
    return {"ok": True}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning", ws_max_size=2**20)


if __name__ == "__main__":
    main()
