"""The manager's overview, from the kept meetings (Room.history): how meetings are going, what to
fix first, who to coach and who is losing time. Pure functions, so they test without a room.

The organizer owns a meeting's score; attendees are the invitees who didn't organize it. People
are matched by first name without accents, so "Dušan Zabrodský" on an invite is "Dusan" in a list."""

import time
import unicodedata
from collections import defaultdict

BAD_MEETING = 70  # a meeting scoring under this is a bad one (scores run a little generous)
HOURLY_EUR = 50  # what an hour of someone's time costs, for the money figure; stated on the page
WEEKS = 12  # the trend's length

# The score's parts (meeting.py SCORE_PARTS): what it means when a part is a series' weakest,
# and what a manager can do about it.
WEAKNESS = {
    "on_topic": ("Drifts off the agenda", "Send the agenda beforehand and park tangents"),
    "balance": ("One voice dominates", "Rotate who leads, ask the quiet ones first"),
    "tone": ("Tense", "Take the conflict to a 1:1 before the meeting"),
    "on_time": ("Runs over", "Book a shorter slot and end on time"),
    "room": ("Stuffy room", "Book a bigger room or air it out"),
}


def person_key(name: str) -> str:
    first = name.split()[0] if name.strip() else ""
    return unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode().casefold()


def _parts_avg(parts: list[dict]) -> dict[str, float]:
    sums, counts = defaultdict(float), defaultdict(int)
    for p in parts:
        for k, v in p.items():
            sums[k] += v
            counts[k] += 1
    return {k: sums[k] / counts[k] for k in sums}


def _weakest(parts: list[dict], norm: dict[str, float]) -> str | None:
    """The part where these meetings fall furthest below the team's norm. Against the norm, not
    against 100, and unweighted: every meeting drifts a little, so the agenda part, the
    heaviest, would otherwise always be the answer."""
    gap = {k: norm.get(k, v) - v for k, v in _parts_avg(parts).items()}
    worst = max(gap, key=gap.get) if gap else None
    return worst if worst and gap[worst] > 0.03 else None


def _avg(xs) -> float | None:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def _meetings(history: list[dict]) -> list[dict]:
    """Every scored meeting, with who organized it, who attended and the person-hours it took."""
    out = []
    for h in history:
        if h.get("score") is None:
            continue
        org = person_key(h.get("organizer") or "")
        attendees = list(dict.fromkeys(k for k in map(person_key, h.get("invitees") or []) if k and k != org))
        hours = h["minutes_actual"] / 60 * (len(attendees) + bool(org) or 1)
        out.append({"id": h["id"], "title": h["title"], "started_at": h["started_at"], "score": h["score"],
                    "organizer": org, "attendees": attendees, "minutes": h["minutes_actual"], "planned": h["minutes_planned"],
                    "email": bool(h.get("email")), "hours": round(hours, 2), "bad": h["score"] < BAD_MEETING,
                    "parts": h.get("score_parts") or {}})
    return out


def _kpis(ms: list[dict]) -> dict:
    lost = sum(m["hours"] for m in ms if m["bad"])
    return {"meetings": len(ms), "score": round(_avg(m["score"] for m in ms)) if ms else None,
            "hours": round(sum(m["hours"] for m in ms)), "lost_hours": round(lost),
            "lost_eur": round(lost * HOURLY_EUR, -2), "over": sum(m["minutes"] > m["planned"] for m in ms),
            "email": sum(m["email"] for m in ms), "bad": sum(m["bad"] for m in ms)}


def overview(history: list[dict], days: int = 28, now: float | None = None) -> dict:
    now = now or time.time()
    every = _meetings(history)
    since, before = now - days * 86400, now - 2 * days * 86400
    ms = [m for m in every if m["started_at"] >= since]
    prev = [m for m in every if before <= m["started_at"] < since]
    norm = _parts_avg([m["parts"] for m in every])
    names: dict[str, str] = {}
    for h in history:
        for n in [h.get("organizer") or "", *(h.get("invitees") or [])]:
            k, first = person_key(n), n.split()[0] if n.strip() else ""
            if k and (k not in names or names[k].isascii() and not first.isascii()):
                names[k] = first

    # The trend: average score and hours lost per week, oldest first.
    week_s = 7 * 86400
    weeks = []
    for i in range(WEEKS - 1, -1, -1):
        lo, hi = now - (i + 1) * week_s, now - i * week_s
        w = [m for m in every if lo <= m["started_at"] < hi]
        weeks.append({"start": lo, "meetings": len(w), "score": round(_avg(m["score"] for m in w)) if w else None,
                      "lost_hours": round(sum(m["hours"] for m in w if m["bad"]), 1)})

    # Recurring meetings, worst for the team first: the unit a manager can cancel, shorten or hand back.
    groups = defaultdict(list)
    for m in ms:
        groups[(m["title"], m["organizer"])].append(m)
    series = []
    for (title, org), runs in groups.items():
        if len(runs) < 2:
            continue
        score = round(_avg(m["score"] for m in runs))
        lost = sum(m["hours"] for m in runs if m["bad"])
        weak = _weakest([m["parts"] for m in runs], norm) if score < 80 else None
        emails = sum(m["email"] for m in runs)
        advice = ("Cancel it and send a written update" if emails * 3 >= len(runs) * 2 and score < BAD_MEETING
                  else WEAKNESS[weak][1] if weak else "Working well, keep it")
        series.append({"title": title, "organizer": org, "runs": len(runs), "score": score, "lost_hours": round(lost, 1),
                       "hours": round(sum(m["hours"] for m in runs), 1), "email": emails,
                       "weakness": WEAKNESS[weak][0] if weak else "", "advice": advice, "last_id": runs[-1]["id"]})
    series.sort(key=lambda s: (-s["lost_hours"], s["score"]))

    # Everyone who organized or attended in the period: as organizer, as attendee, and what they said.
    people = {}
    for m in ms:
        for k, role in [(m["organizer"], "org"), *((a, "att") for a in m["attendees"])]:
            if not k:
                continue
            p = people.setdefault(k, {"org": [], "att": [], "prev_org": []})
            p[role].append(m)
    for m in prev:
        if m["organizer"] in people:
            people[m["organizer"]]["prev_org"].append(m)
    contribution = defaultdict(list)
    for h in history:
        if h.get("score") is not None and h["started_at"] >= since:
            for x in h.get("speaker_stats") or []:
                if x.get("named"):
                    contribution[person_key(x["name"])].append(x["rating"])
    rows = []
    for k, p in people.items():
        org, att = p["org"], p["att"]
        weak = _weakest([m["parts"] for m in org], norm)
        score = round(_avg(m["score"] for m in org)) if org else None
        prev_score = round(_avg(m["score"] for m in p["prev_org"])) if p["prev_org"] else None
        lost = [m for m in att if m["bad"]]
        # Where this person loses the most time: the bad series they sit in most.
        where = defaultdict(float)
        for m in lost:
            where[m["title"]] += m["minutes"] / 60
        rows.append({
            "key": k, "name": names.get(k, k), "organized": len(org), "org_score": score,
            "org_trend": score - prev_score if score is not None and prev_score is not None else None,
            "org_weakness": WEAKNESS[weak][0] if weak and score is not None and score < 80 else "",
            "org_over_min": round(sum(max(0, m["minutes"] - m["planned"]) for m in org)), "org_email": sum(m["email"] for m in org),
            "attended": len(att), "att_score": round(_avg(m["score"] for m in att)) if att else None,
            "lost_hours": round(sum(m["minutes"] for m in lost) / 60, 1), "lost_in": max(where, key=where.get) if where else "",
            "contribution": round(_avg(contribution[k])) if contribution[k] else None,
        })
    rows.sort(key=lambda r: r["name"])

    return {
        "days": days, "hourly_eur": HOURLY_EUR, "bad_below": BAD_MEETING,
        "kpis": _kpis(ms), "prev": _kpis(prev), "weeks": weeks, "series": series, "people": rows,
        "meetings": [{k: v for k, v in m.items() if k != "parts"} for m in ms], "names": names,
    }
