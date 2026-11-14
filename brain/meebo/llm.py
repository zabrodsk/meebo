"""The judgement calls: agenda drift, action items, parked topics and the wrap-up.

Uses any OpenAI-compatible chat endpoint (Gemini's, with gemini-4-hydrogen, in brain/.env). Without a key
every function falls back to a crude heuristic so the box still behaves.
"""

import asyncio
import json
import logging
import math
import re

import httpx

from .config import settings

log = logging.getLogger("meebo.llm")

# Wall-clock limits, including connection, pool waits and response streaming.
# Leave room inside the 10 s feedback budget for STT and screen delivery.
TOPIC_JEV_TIMEOUT_S = 1.5
TOPIC_LABEL_TIMEOUT_S = 2.0

_json_mode_ok = True


def _parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


async def fast_json(system: str, user: str) -> dict | None:
    """The live off-topic check: a small, quick model (DRIFT_LLM_*, gpt-5.4-mini answers in
    ~1.5 s). Falls back to the main LLM when none is configured."""
    if not settings.has_drift_llm:
        return await chat_json(system, user, max_tokens=300)
    body = {
        "model": settings.drift_llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "reasoning_effort": "none",
        "max_completion_tokens": 400,
    }
    async with httpx.AsyncClient(timeout=20) as client:
        for attempt in range(2):
            try:
                r = await client.post(
                    settings.drift_llm_base_url.rstrip("/") + "/chat/completions",
                    headers={"Authorization": f"Bearer {settings.drift_llm_key}"},
                    json=body,
                )
                r.raise_for_status()
                return _parse_json(r.json()["choices"][0]["message"]["content"])
            except (httpx.HTTPError, KeyError, ValueError) as e:
                log.warning("drift llm call failed (try %d): %s", attempt + 1, e)
                await asyncio.sleep(2)
    return None


async def chat_json(system: str, user: str, max_tokens: int = 600) -> dict | None:
    global _json_mode_ok
    if not settings.has_llm:
        return None
    body = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.2,
        # Thinking models (Gemini 4 Hydrogen) spend the budget on reasoning first.
        "max_tokens": max(max_tokens, 4000),
    }
    if _json_mode_ok:
        body["response_format"] = {"type": "json_object"}
    try:
        async with httpx.AsyncClient(timeout=120) as client:  # Hydrogen takes ~60 s
            for wait in (5, 15, 30, None):  # Gemini drops connections and 503s now and then
                try:
                    r = await client.post(
                        settings.llm_base_url.rstrip("/") + "/chat/completions",
                        headers={"Authorization": f"Bearer {settings.llm_key}"},
                        json=body,
                    )
                    if r.status_code not in (429, 500, 503, 504) or wait is None:
                        break
                    why = r.status_code
                except httpx.TransportError as e:
                    if wait is None:
                        raise
                    why = type(e).__name__
                log.info("llm %s, retrying in %d s", why, wait)
                await asyncio.sleep(wait)
            if r.status_code == 400 and _json_mode_ok:
                _json_mode_ok = False  # some models reject response_format; ask in the prompt instead
                return await chat_json(system, user, max_tokens)
            r.raise_for_status()
        return _parse_json(r.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.warning("llm call failed: %s", e)
        return None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zá-ž0-9]{4,}", text.lower())}


DRIFT_SYSTEM = """You keep a live meeting on topic for Meebo, a small box on the meeting-room wall.

Judge the LATEST lines against the meeting's PURPOSE (its title and goal). The agenda only
lists sub-topics; talking about them in a different order, or about something else that
clearly serves the purpose, is still on topic. Earlier lines are context only: if the room
was off topic before but is back now, it is on_topic.

- on_topic: the latest talk serves the meeting's purpose. That includes the project's own
  problems, tools, hardware, bugs, logistics, people and next steps, and short asides inside it.
- drifting: the latest talk is partly unrelated, or a tangent is just starting.
- off_topic: the latest talk is clearly unrelated to the purpose (sport, games, gossip,
  another project, personal plans) for most of the latest lines.
When unsure between on_topic and drifting, choose on_topic: a false alarm costs more than a missed one.
Speech-to-text has errors and stray words; read for meaning.
Topics in the parking lot count as off_topic if the room keeps discussing them.

Reply with JSON only:
{"status": "on_topic" | "drifting" | "off_topic",
 "topic": "<what they are actually talking about, max 6 words>",
 "agenda_item": "<the closest agenda item, or empty>",
 "tangent": "<when not on topic: the unrelated subject as a plain 1-3 word noun phrase, e.g. football or lunch plans. Empty when on topic, unclear, or personal (health, family, relationships, someone's pay or job). Never a person's name.>",
 "reason": "<one short sentence, about the latest lines>"}"""


TOPIC_QUESTION = {
    "type": "noul",
    "instructions": "Does the `latest_talk` serve the purpose of the `meeting` (its title and goal)? The agenda only "
    "lists sub-topics: talk about the project's own problems, tools, hardware, people, logistics and next steps "
    "counts. `earlier_talk` is context only. Speech-to-text has errors; read for meaning.",
    "criteria": {
        "true": "The latest talk is about the meeting's project or clearly serves its goal, or is too short to tell.",
        "false": "The latest talk is mostly clearly unrelated to the meeting (sport, games, gossip, private plans, "
        "another project), or keeps discussing a topic from `parked_topics`.",
    },
}

LABEL_SYSTEM = """You watch a live meeting for Meebo, a box on the meeting-room wall, and judge one thing:
does the LATEST talk serve the meeting's purpose (its title and goal)?
The agenda only lists sub-topics; anything that clearly serves the purpose counts, including the
project's own problems, tools, hardware, people, logistics and next steps. Earlier talk is context only.
Off topic means clearly unrelated: sport, games, gossip, private plans, another project, or a parked topic.
Speech-to-text has errors; read for meaning. If the latest talk is too short to tell, answer on.
Answer with one word: on or off."""

_client: httpx.AsyncClient | None = None


def _http() -> httpx.AsyncClient:
    """One shared client, so the live check reuses its TLS connection (a fresh one costs ~100 ms)."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=4)
    return _client


async def topic_score(title: str, agenda: str, parked: list[str], context: str, latest: str) -> tuple[float, str]:
    """The probability that the latest talk serves the meeting, and what judged it.

    TypeSafe Jev answers a yes/no question with a calibrated probability in ~170 ms; without
    a key (or if it fails) one token from the drift LLM with logprobs (~0.7 s), then keywords.
    Measured on 52 labelled snippets: Jev 98 %, gpt-5.4-mini label 98 % but its probabilities
    stick to 0 or 1 and flip between runs, the JSON check_drift 96 % at ~1 s."""
    if settings.typesafe_key:
        state = {
            "meeting": {"title": title, "goal_and_agenda": agenda or "(none given)"},
            "parked_topics": parked,
            "earlier_talk": context or "(nothing)",
            "latest_talk": latest,
        }
        try:
            r = await asyncio.wait_for(_http().post(
                "https://api.typesafe.ai/v1/systemone",
                headers={"Authorization": f"Bearer {settings.typesafe_key}"},
                json={"model": settings.topic_model, "state": state, "questions": {"on_topic": TOPIC_QUESTION}},
            ), timeout=TOPIC_JEV_TIMEOUT_S)
            r.raise_for_status()
            return float(r.json()["answers"]["on_topic"]["noul"]), "jev"
        except (TimeoutError, httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            log.warning("jev topic check failed: %s", e)
    if settings.has_drift_llm:
        user = (
            f"Meeting title: {title}\nGoal and agenda:\n{agenda or '(none given)'}\n"
            f"Parking lot: {', '.join(parked) or '(empty)'}\n\n"
            f"Earlier (context only):\n{context or '(nothing)'}\n\nLATEST (judge this):\n{latest}"
        )
        body = {
            "model": settings.drift_llm_model,
            "messages": [{"role": "system", "content": LABEL_SYSTEM}, {"role": "user", "content": user}],
            "reasoning_effort": "none",
            "logprobs": True,
            "top_logprobs": 5,
            "max_completion_tokens": 16,
        }
        try:
            r = await asyncio.wait_for(_http().post(
                settings.drift_llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.drift_llm_key}"},
                json=body,
            ), timeout=TOPIC_LABEL_TIMEOUT_S)
            r.raise_for_status()
            p = {"on": 0.0, "off": 0.0}
            for t in r.json()["choices"][0]["logprobs"]["content"][0]["top_logprobs"]:
                if t["token"].strip().lower() in p:
                    p[t["token"].strip().lower()] += math.exp(t["logprob"])
            if p["on"] + p["off"]:
                return p["on"] / (p["on"] + p["off"]), "label"
        except (TimeoutError, httpx.HTTPError, KeyError, ValueError, TypeError, IndexError) as e:
            log.warning("drift label check failed: %s", e)
    ref = _words(title + " " + agenda)
    overlap = len(ref & _words(latest)) / max(len(ref), 1)
    return (1.0 if not ref else min(1.0, overlap / 0.25)), "keywords"


async def check_drift(title: str, agenda: str, parked: list[str], transcript: str, latest: str = "") -> dict:
    user = (
        f"Meeting title: {title}\nGoal and agenda:\n{agenda or '(none given)'}\n"
        f"Parking lot: {', '.join(parked) or '(empty)'}\n\n"
        f"Earlier (context only):\n{transcript or '(nothing)'}\n\n"
        f"LATEST (judge this):\n{latest or transcript}"
    )
    out = await fast_json(DRIFT_SYSTEM, user)
    if out and out.get("status") in ("on_topic", "drifting", "off_topic"):
        return out
    # Heuristic: how many agenda words show up in what is being said.
    ref = _words(title + " " + agenda)
    said = _words(transcript)
    overlap = len(ref & said) / max(len(ref), 1)
    status = "on_topic" if overlap > 0.25 or not ref else "drifting" if overlap > 0.08 else "off_topic"
    return {"status": status, "topic": "", "agenda_item": "", "reason": f"keyword overlap {overlap:.0%}"}


async def summarize_action(transcript: str) -> str:
    out = await chat_json(
        'Turn this meeting excerpt into one action item. JSON: {"item": "<Owner if named>: <task>, max 15 words"}',
        transcript,
        max_tokens=100,
    )
    return (out or {}).get("item") or (transcript[-140:] if transcript else "Action item (no transcript)")


async def summarize_parked(transcript: str) -> str:
    out = await chat_json(
        'Name the tangent being discussed at the end of this excerpt. JSON: {"topic": "<max 8 words>"}',
        transcript,
        max_tokens=80,
    )
    return (out or {}).get("topic") or "Parked topic"


WRAP_SYSTEM = """You write the after-meeting report for Meebo, a meeting-room box.
Be concrete and a little dry. Reply with JSON only:
{"summary": "<2-3 sentences>",
 "decisions": ["..."],
 "action_items": ["<Owner if known>: <task>"],
 "tone": "collaborative" | "focused" | "tense" | "heated" | "flat",
 "should_have_been_email": true | false,
 "email_reason": "<one sentence>",
 "email": {"subject": "...", "body": "<the email that could have replaced this meeting, max 120 words>"}}
should_have_been_email is true when there were no real decisions, mostly one-way talk, or most of it was off the agenda."""


async def wrap_up(title: str, agenda: str, transcript: str, stats: str) -> dict:
    user = f"Title: {title}\nAgenda:\n{agenda or '(none)'}\n\nStats:\n{stats}\n\nTranscript:\n{transcript[-24000:]}"
    out = await chat_json(WRAP_SYSTEM, user, max_tokens=1200)
    if out:
        return out
    return {
        "summary": "The language model did not answer, so this is a stats-only wrap-up." if settings.has_llm else "No language model configured, so this is a stats-only wrap-up.",
        "decisions": [],
        "action_items": [],
        "tone": "flat",
        "should_have_been_email": None,
        "email_reason": "",
        "email": None,
    }
