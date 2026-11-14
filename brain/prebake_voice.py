"""Render every scripted line (meebo/lines.py) once with ElevenLabs into meebo/voice/.

Run after changing the script, the voice or the voice settings, then deploy: the box
then plays these files and the brain never calls TTS for a scripted line.
    .venv/bin/python prebake_voice.py
"""

import asyncio

from meebo.config import settings
from meebo.lines import all_lines
from meebo.tts import BAKED_DIR, cache_key, speak_pcm


async def main() -> None:
    BAKED_DIR.mkdir(exist_ok=True)
    keep = set()
    for text in all_lines():
        path = BAKED_DIR / f"{cache_key(text, settings.voice_id)}.pcm"
        keep.add(path.name)
        if path.exists():
            continue
        pcm = await speak_pcm(text)
        if not pcm:
            raise SystemExit(f"TTS failed for {text!r}")
        path.write_bytes(pcm)
        print(f"{len(pcm) / 32000:4.1f} s  {text}")
    for old in BAKED_DIR.glob("*.pcm"):
        if old.name not in keep:
            old.unlink()  # a line that left the script
    print(f"{len(keep)} lines in {BAKED_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
