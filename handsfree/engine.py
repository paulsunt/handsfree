from pathlib import Path

import requests

from handsfree import config


def _inference_url() -> str:
    return f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/inference"


def transcribe(wav_path: str, language: str = "auto") -> str:
    """Распознаёт WAV (16 kHz mono) в текст через резидентный whisper-server."""
    try:
        with Path(wav_path).open("rb") as f:
            resp = requests.post(
                _inference_url(),
                files={"file": f},
                data={
                    "language": language,
                    "response_format": "text",
                    "temperature": "0",
                },
                timeout=30,
            )
    except requests.RequestException:
        return ""
    if resp.status_code != 200:
        return ""
    return resp.text.strip()
