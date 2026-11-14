"""Teams/Outlook calendar through Microsoft Graph (device-code login, delegated Calendars.Read).

One-time login on the machine that runs the brain:
    .venv/bin/python -m meebo.calendar_graph login
Then the server polls calendarView and starts meetings on its own.

MS_CLIENT_ID   Entra app registration (public client, "Allow public client flows" on)
MS_TENANT      default "organizations" (work/school accounts)
MS_CALENDAR    optional room mailbox, e.g. room-helsinki@company.com (needs Calendars.Read.Shared)
MEEBO_FAKE_EVENT=1   no Graph: a made-up event that is always on now (for the demo)

The calendar never starts a meeting by itself: people press START on the box, and
the setup picks up the event that's on (Room.current_event).
"""

import asyncio
import html
import json
import math
import logging
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

from .config import _env, settings

log = logging.getLogger("meebo.calendar")

CLIENT_ID = _env("MS_CLIENT_ID")
TENANT = _env("MS_TENANT", "organizations")
CALENDAR = _env("MS_CALENDAR")
SCOPES = ["Calendars.Read.Shared"] if CALENDAR else ["Calendars.Read"]
CACHE = settings.data_dir / "msal_cache.json"
FAKE = _env("MEEBO_FAKE_EVENT") == "1"
ENABLED = bool(CLIENT_ID) or FAKE

FAKE_TITLE = _env("MEEBO_FAKE_TITLE", "Junction Hackathon project discussions")
FAKE_AGENDA = _env("MEEBO_FAKE_AGENDA").replace("\\n", "\n") or """Goal: Agree what Meebo builds and demos at Junction 2026
1. Where the box and brain are, 5 min
2. Demo plan and who presents, 10 min
3. Which challenges to enter, 10 min
4. Next steps and owners, 5 min"""
_fake_start = 0.0


def _app():
    import msal

    cache = msal.SerializableTokenCache()
    if CACHE.exists():
        cache.deserialize(CACHE.read_text())
    app = msal.PublicClientApplication(CLIENT_ID, authority=f"https://login.microsoftonline.com/{TENANT}", token_cache=cache)
    return app, cache


def _save(cache) -> None:
    if cache.has_state_changed:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(cache.serialize())
        CACHE.chmod(0o600)


def token() -> str | None:
    if not CLIENT_ID:
        return None
    app, cache = _app()
    accounts = app.get_accounts()
    result = app.acquire_token_silent(SCOPES, account=accounts[0]) if accounts else None
    _save(cache)
    return (result or {}).get("access_token")


def login() -> None:
    app, cache = _app()
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        sys.exit(f"device flow failed: {flow}")
    print(flow["message"], flush=True)
    result = app.acquire_token_by_device_flow(flow)
    _save(cache)
    print("logged in as", result.get("id_token_claims", {}).get("preferred_username") if "access_token" in result else result)


def _utc(s: str) -> float:
    return datetime.fromisoformat(s[:26]).replace(tzinfo=timezone.utc).timestamp()


async def upcoming(hours: float = 12) -> list[dict]:
    tok = token()
    if not tok:
        return []
    now = datetime.now(timezone.utc)
    who = f"users/{CALENDAR}" if CALENDAR else "me"
    params = {
        "startDateTime": (now - timedelta(hours=2)).isoformat(),
        "endDateTime": (now + timedelta(hours=hours)).isoformat(),
        "$select": "id,subject,bodyPreview,start,end,attendees,organizer,isCancelled",
        "$orderby": "start/dateTime",
        "$top": "50",
    }
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(
            f"https://graph.microsoft.com/v1.0/{who}/calendarView",
            params=params,
            headers={"Authorization": f"Bearer {tok}", "Prefer": 'outlook.timezone="UTC"'},
        )
        r.raise_for_status()
    events = []
    for e in r.json().get("value", []):
        if e.get("isCancelled"):
            continue
        events.append({
            "id": e["id"],
            "title": e.get("subject") or "Meeting",
            "agenda": re.sub(r"\s+", " ", html.unescape(e.get("bodyPreview") or "")).strip(),
            "start": _utc(e["start"]["dateTime"]),
            "end": _utc(e["end"]["dateTime"]),
            "invitees": [a["emailAddress"].get("name") or a["emailAddress"].get("address") for a in e.get("attendees", [])],
        })
    return events


def fake_events() -> list[dict]:
    """One 30-minute event that started on the last 5-minute mark, renewed when it ends."""
    global _fake_start
    now = time.time()
    if now >= _fake_start + 30 * 60:
        _fake_start = math.floor(now / 300) * 300
    return [{
        "id": f"fake-{int(_fake_start)}",
        "title": FAKE_TITLE,
        "agenda": FAKE_AGENDA,
        "start": _fake_start,
        "end": _fake_start + 30 * 60,
        "invitees": ["Dusan", "Tomas", "Anna"],
    }]


# ---------------------------------------------------------------- mock Microsoft Teams (demo only)
# The dashboard's "Connect Microsoft Teams" flow. Nothing talks to Microsoft: connecting just
# flips this file, and while it's on, room.calendar is today's made-up Teams agenda below.
TEAMS_FILE = settings.data_dir / "teams_mock.json"
TEAMS_ACCOUNT = "dusan@junction-team.onmicrosoft.com"
TEAMS_LEN_S = 45 * 60  # the Junction discussion on now; keep in step with its row in teams_events
_teams_start = 0.0


def _teams_load() -> dict:
    try:
        d = json.loads(TEAMS_FILE.read_text())
        return {"connected": bool(d.get("connected")), "account": d.get("account"), "connected_at": d.get("connected_at")}
    except (OSError, ValueError):
        return {"connected": False, "account": None, "connected_at": None}


_teams = _teams_load()


def teams_status() -> dict:
    return dict(_teams)


def _teams_save(d: dict) -> None:
    global _teams
    _teams = d
    TEAMS_FILE.parent.mkdir(parents=True, exist_ok=True)
    TEAMS_FILE.write_text(json.dumps(d))


def teams_connect(account: str | None = None) -> dict:
    _teams_save({"connected": True, "account": account or TEAMS_ACCOUNT, "connected_at": time.time()})
    return teams_status()


def teams_disconnect() -> dict:
    _teams_save({"connected": False, "account": None, "connected_at": None})
    return teams_status()


def source() -> str:
    """Where room.calendar comes from: teams (mock), graph, fake or off."""
    return "teams" if _teams["connected"] else "graph" if CLIENT_ID else "fake" if FAKE else "off"


def _join_url(slug: str) -> str:
    return f"https://teams.microsoft.com/l/meetup-join/19%3ameeting_{slug}%40thread.v2/0?context=%7b%22Tid%22%3a%22junction-team%22%7d"


def teams_events() -> list[dict]:
    """Today's mock Teams agenda around now. The meeting on now is always the Junction discussion;
    like fake_events it starts on the last 5-minute mark and is renewed when it ends."""
    global _teams_start
    now = time.time()
    if now >= _teams_start + TEAMS_LEN_S:
        _teams_start = math.floor(now / 300) * 300
    a = _teams_start
    org = "Dušan Zabrodský"
    plan = [  # (minutes from the current meeting's start, length, slug, title, organizer, invitees, agenda, online)
        (-150, 15, "standup", "Daily stand-up · Meebo team", org, ["Dusan", "Tomas", "Anna", "Jakub"], "What we did, what's next, blockers", True),
        (-75, 30, "mentor", "Mentor check-in: Atech", "Atech mentors", ["Dusan", "Tomas", "Mentor (Atech)"],
         "Hardware status, Big Kit questions, what judges look for", True),
        (0, 45, "junction", FAKE_TITLE, org, ["Dusan", "Tomas", "Anna"], FAKE_AGENDA, True),
        (60, 45, "lunch", "Lunch", org, ["Dusan", "Tomas", "Anna", "Jakub"], "", False),
        (120, 30, "rehearsal", "Demo rehearsal", "Tomas Novak", ["Dusan", "Tomas", "Anna", "Jakub"],
         "1. Two-minute pitch run-through\n2. Live drift demo on the box\n3. Backup video if the Wi-Fi dies", True),
        (180, 20, "judging", "Judging slot: Atech Real World", "Junction Organizers", ["Dusan", "Tomas", "Anna", "Judge panel"],
         "Five-minute demo, five minutes of questions. Bring the box.", True),
    ]
    events = []
    for off, mins, slug, title, organizer, invitees, agenda, online in plan:
        start = a + off * 60
        if slug == "lunch" and not 11 <= time.localtime(start).tm_hour < 15:
            title = "Dinner" if time.localtime(start).tm_hour >= 15 else "Breakfast"
        events.append({
            "id": f"teams-{slug}-{int(a)}",
            "title": title,
            "agenda": agenda,
            "start": start,
            "end": start + mins * 60,
            "invitees": invitees,
            "source": "teams",
            "organizer": organizer,
            "join_url": _join_url(f"{slug}{int(a)}") if online else "",
        })
    return events


async def events_now() -> list[dict]:
    src = source()
    return teams_events() if src == "teams" else await upcoming() if src == "graph" else fake_events() if src == "fake" else []


async def refresh(room) -> None:
    """Fill room.calendar from the current source right away (also used after connect/disconnect)."""
    events = await events_now()
    room.calendar = [e for e in events if e["end"] > time.time()][:5]


async def run(room) -> None:
    """Keep room.calendar fresh; end a calendar meeting 10 min after its scheduled end."""
    while True:
        try:
            await refresh(room)
            now = time.time()
            m = room.meeting
            if room.phase == "meeting" and m and m.source == "calendar" and now > m.scheduled_end + settings.gap(600):
                await room.end_meeting()
        except Exception as e:  # keep polling through token expiry, network blips and Graph errors
            log.warning("calendar poll failed: %s", e)
        await asyncio.sleep(30)


if __name__ == "__main__":
    if not CLIENT_ID:
        sys.exit("Set MS_CLIENT_ID in brain/.env first.")
    if sys.argv[1:] == ["login"]:
        login()
    else:
        for e in asyncio.run(upcoming()):
            print(time.strftime("%a %H:%M", time.localtime(e["start"])), e["title"], f"({len(e['invitees'])} invited)")
