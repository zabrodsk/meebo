"""Settings from environment variables (brain/.env is loaded automatically)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BRAIN_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BRAIN_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _num(name: str, default: float) -> float:
    raw = _env(name)
    return float(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    host: str = field(default_factory=lambda: _env("MEEBO_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(_num("MEEBO_PORT", 8765)))
    # Devices must send ?token=<this> when set. Leave empty on a laptop.
    device_token: str = field(default_factory=lambda: _env("MEEBO_DEVICE_TOKEN"))
    data_dir: Path = field(default_factory=lambda: Path(_env("MEEBO_DATA_DIR", str(BRAIN_DIR / "data"))))

    elevenlabs_key: str = field(default_factory=lambda: _env("ELEVENLABS_API_KEY"))
    stt_model: str = field(default_factory=lambda: _env("STT_MODEL", "scribe_v3_live"))
    stt_language: str = field(default_factory=lambda: _env("STT_LANGUAGE"))
    # "George" from the ElevenLabs voice library: dry, calm, British.
    voice_id: str = field(default_factory=lambda: _env("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb"))
    tts_model: str = field(default_factory=lambda: _env("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5"))

    # Transcription: "both" (Scribe live + Gemini chunks, the default when both keys are
    # set), "gemini" (chunks only), "scribe" (live only) or "mock".
    stt_provider: str = field(default_factory=lambda: _env("STT_PROVIDER"))
    stt_vad_silence_s: float = field(default_factory=lambda: _num("STT_VAD_SILENCE_S", 0.6))
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_stt_model: str = field(default_factory=lambda: _env("GEMINI_STT_MODEL", "gemini-4-hydrogen"))
    gemini_chunk_s: float = field(default_factory=lambda: _num("GEMINI_CHUNK_S", 600))

    # The live off-topic check wants a small, fast model (default: OpenAI gpt-5.4-mini).
    drift_llm_base_url: str = field(default_factory=lambda: _env("DRIFT_LLM_BASE_URL", "https://api.openai.com/v1"))
    drift_llm_key: str = field(default_factory=lambda: _env("DRIFT_LLM_API_KEY"))
    drift_llm_model: str = field(default_factory=lambda: _env("DRIFT_LLM_MODEL", "gpt-5.4-mini"))

    # gemini_audio checks raw audio every 3 s; text retains Scribe -> Jev scoring.
    # Jev and the drift LLM remain the fallback when Gemini audio fails.
    topic_provider: str = field(default_factory=lambda: _env("TOPIC_PROVIDER", "text"))
    typesafe_key: str = field(default_factory=lambda: _env("TYPESAFE_API_KEY"))
    topic_model: str = field(default_factory=lambda: _env("TOPIC_MODEL", "jev-latest"))

    llm_base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", "https://inference.verda.com/v1"))
    llm_key: str = field(default_factory=lambda: _env("LLM_API_KEY"))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL"))

    # Meeting behaviour. MEEBO_DEMO=1 shortens every gap so a 2-minute demo shows everything.
    demo: bool = field(default_factory=lambda: _env("MEEBO_DEMO") == "1")
    # Fill the manager tab with two weeks of made-up team meetings, kept in memory only (mock_history.py).
    mock_history: bool = field(default_factory=lambda: _env("MEEBO_MOCK_HISTORY") == "1")
    # The on-topic score is re-checked at most this often, whenever a few new words were said.
    drift_every_s: float = field(default_factory=lambda: _num("MEEBO_DRIFT_EVERY_S", 3))
    max_nudges: int = field(default_factory=lambda: int(_num("MEEBO_MAX_NUDGES", 3)))
    nudge_gap_s: float = field(default_factory=lambda: _num("MEEBO_NUDGE_GAP_S", 180))
    # Drift nudges name the tangent and the agenda item ("Football? The agenda says demo plan!"), rendered live.
    named_drift: bool = field(default_factory=lambda: _env("MEEBO_NAMED_DRIFT", "1") == "1")
    rating_window_s: float = field(default_factory=lambda: _num("MEEBO_RATING_WINDOW_S", 120))
    # The AHT20 sits next to the ESP32 and reads high, more so with WiFi on.
    # Subtract this many °C (measure against a reference thermometer); RH is corrected to match.
    # Speaker volume the brain sets on every connect (0–1). The box's own default is 0.4.
    chime: bool = field(default_factory=lambda: _env("MEEBO_CHIME") == "1")  # off: it knocked the box offline
    speaker_volume: float = field(default_factory=lambda: _num("MEEBO_SPEAKER_VOLUME", 0.2))
    temp_offset_c: float = field(default_factory=lambda: _num("MEEBO_TEMP_OFFSET", 0.0))
    # With the box's chip_c: room = sensor - MEEBO_TEMP_K * (chip - sensor). 0 = use the fixed offset.
    temp_k: float = field(default_factory=lambda: _num("MEEBO_TEMP_K", 0.0))
    debug_wav: bool = field(default_factory=lambda: _env("MEEBO_DEBUG_WAV") == "1")

    @property
    def has_stt(self) -> bool:
        return bool(self.elevenlabs_key)

    @property
    def gemini_key(self) -> str:
        """GEMINI_API_KEY, or the LLM key when the LLM is Gemini's endpoint."""
        if self.gemini_api_key:
            return self.gemini_api_key
        return self.llm_key if "generativelanguage.googleapis.com" in self.llm_base_url else ""

    @property
    def stt(self) -> str:
        if self.stt_provider:
            return self.stt_provider
        if self.gemini_key:
            return "both" if self.elevenlabs_key else "gemini"
        return "scribe" if self.elevenlabs_key else "mock"

    @property
    def has_drift_llm(self) -> bool:
        return bool(self.drift_llm_key and self.drift_llm_model)

    @property
    def has_llm(self) -> bool:
        return bool(self.llm_key and self.llm_model)

    def gap(self, seconds: float) -> float:
        """Shrink waiting times in demo mode."""
        return min(seconds, 20.0) if self.demo else seconds


settings = Settings()
