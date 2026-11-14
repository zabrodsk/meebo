"""ElevenLabs text-to-speech straight into the box's speaker format (16 kHz s16le mono)."""

import hashlib
import logging
from pathlib import Path

import httpx

from .config import settings

log = logging.getLogger("meebo.tts")


FALLBACK_VOICE = "JBFqnCBsd6RMkjVDRZzb"  # "George", used when ELEVENLABS_VOICE_ID isn't reachable
# Low stability and high style: the head-chef character (lines.py) should sound fired up, not read out.
# Every scripted line, rendered once by prebake_voice.py and shipped with the code.
BAKED_DIR = Path(__file__).parent / "voice"
VOICE_SETTINGS = {"stability": 0.35, "similarity_boost": 0.75, "style": 0.6, "speed": 1.05}


def cache_key(text: str, voice: str) -> str:
    return hashlib.sha1(f"{voice}|{settings.tts_model}|{VOICE_SETTINGS}|{text}".encode()).hexdigest()[:16]


async def speak_pcm(text: str, voice_id: str | None = None) -> bytes | None:
    """PCM for `text`: the baked file if it's a scripted line, else ElevenLabs (cached on disk)."""
    voice = voice_id or settings.voice_id
    key = cache_key(text, voice)
    for path in (BAKED_DIR / f"{key}.pcm", settings.data_dir / "tts" / f"{key}.pcm"):
        if path.exists():
            return path.read_bytes()
    if not settings.elevenlabs_key:
        return None
    cache = settings.data_dir / "tts" / f"{key}.pcm"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}"
    body = {
        "text": text,
        "model_id": settings.tts_model,
        "voice_settings": VOICE_SETTINGS,
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                url,
                params={"output_format": "pcm_16000"},
                headers={"xi-api-key": settings.elevenlabs_key},
                json=body,
            )
            if r.status_code == 404 and voice != FALLBACK_VOICE:
                log.warning("tts: voice %s not found on this ElevenLabs account, speaking with George instead", voice)
                return await speak_pcm(text, FALLBACK_VOICE)
            r.raise_for_status()
    except httpx.HTTPError as e:
        log.warning("tts failed: %s", e)
        return None
    pcm = r.content
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(pcm)
    return pcm
