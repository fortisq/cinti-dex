"""Voice-over and music helpers for the Cinematic Lab.

TTS uses AtlasCloud's MiniMax speech model. Music uses the existing provider
audio route. Both are optional: the social assembler falls back to captions or
silence when a provider is unavailable.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import atlas_client
from providers import ProviderError, ProviderStore

DEFAULT_TTS_MODEL = "minimax/speech-2.6-turbo"
DEFAULT_VOICE = "English_expressive_narrator"
DEFAULT_MUSIC_MODEL = "elevenlabs/music-v2.5/text-to-music"
ATLAS_BASE = "https://api.atlascloud.ai/api/v1"


class VoiceError(RuntimeError):
    pass


def _key() -> str:
    key = ProviderStore().get_key("atlascloud")
    if not key:
        raise VoiceError("AtlasCloud key is not configured")
    return key


def _headers(key: str) -> dict:
    return {
        "Authorization": f"Bearer {key}",
        "User-Agent": "CintiDEX/1.0",
        "Content-Type": "application/json",
    }


def _post(path: str, payload: dict, key: str, timeout: float = 60.0) -> dict:
    request = urllib.request.Request(
        ATLAS_BASE + path, data=json.dumps(payload).encode("utf-8"),
        headers=_headers(key), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise VoiceError(f"POST {path} -> {exc.code}: {exc.read().decode()[:400]}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise VoiceError(f"POST {path} failed: {exc}") from exc


def _get(path: str, key: str, timeout: float = 60.0) -> dict:
    request = urllib.request.Request(
        ATLAS_BASE + path,
        headers={"Authorization": f"Bearer {key}", "User-Agent": "CintiDEX/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _poll(request_id: str, key: str, timeout: float = 180.0) -> str:
    def fail(msg):
        raise VoiceError(msg)

    data = atlas_client.poll(
        lambda rid: _get(f"/model/prediction/{rid}", key), {}, request_id,
        label="voice provider", success={"completed", "succeeded"},
        failure={"failed"}, interval=2.0, timeout=timeout, fail=fail)
    outputs = data.get("outputs") or []
    if not outputs:
        raise VoiceError("provider returned no output URL")
    return str(outputs[0])


def _download(url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    curl = shutil.which("curl")
    if curl:
        result = subprocess.run(
            [curl, "-L", "-s", "-o", str(destination), url],
            capture_output=True, text=True, timeout=180)
        if result.returncode != 0:
            raise VoiceError(f"curl download failed: {result.stderr[:300]}")
    else:
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                destination.write_bytes(response.read())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise VoiceError(f"download failed: {exc}") from exc
    if not destination.is_file() or destination.stat().st_size == 0:
        raise VoiceError(f"downloaded file is empty: {destination}")
    return destination


def probe_duration(path: str | Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        candidate = Path(r"G:\Tools\ffmpeg\bin\ffprobe.exe")
        ffprobe = str(candidate) if candidate.is_file() else None
    if not ffprobe:
        return 0.0
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60)
    try:
        return round(float(result.stdout.strip()), 3)
    except ValueError:
        return 0.0


def synthesize(text: str, destination: str | Path, *,
               voice: str = DEFAULT_VOICE, speed: float = 1.0,
               model: str = DEFAULT_TTS_MODEL, timeout: float = 180.0) -> dict:
    text = (text or "").strip()
    if not text:
        raise VoiceError("voice text is empty")
    key = _key()
    body = {
        "model": model,
        "text": text,
        "voice": voice,
        "speed": max(0.5, min(2.0, float(speed))),
        "vol": 1.0,
        "pitch": 0,
        "emotion": "calm",
        "language_boost": "English",
        "format": "mp3",
        "sample_rate": 44100,
        "bitrate": 128000,
    }
    envelope = _post("/model/generateAudio", body, key)
    data = envelope.get("data") if isinstance(envelope, dict) else {}
    request_id = str(data.get("id") or "")
    if not request_id:
        raise VoiceError("voice provider returned no request id")
    url = str(data.get("outputs")[0]) if data.get("outputs") else _poll(
        request_id, key, timeout=timeout)
    destination = Path(destination)
    _download(url, destination)
    return {
        "provider": "atlascloud",
        "model": model,
        "voice": voice,
        "request_id": request_id,
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "duration_seconds": probe_duration(destination),
        "url": url,
    }


def music(prompt: str, destination: str | Path, *, duration_seconds: float = 22.0,
          model: str = DEFAULT_MUSIC_MODEL) -> dict:
    prompt = (prompt or "").strip()
    if not prompt:
        raise VoiceError("music prompt is empty")
    store = ProviderStore()
    result = store.generate_audio(
        prompt, role="audio", duration_seconds=duration_seconds, model=model)
    outputs = result.get("outputs") or []
    if not outputs:
        raise VoiceError("music provider returned no output")
    destination = Path(destination)
    _download(str(outputs[0]), destination)
    return {
        "provider": result.get("provider"),
        "model": result.get("model"),
        "request_ids": result.get("request_ids") or [],
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "duration_seconds": probe_duration(destination),
        "url": str(outputs[0]),
    }