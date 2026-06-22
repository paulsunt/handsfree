from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from handsfree import config, engine


SAMPLES = Path(__file__).parent / "samples"


def _server_up() -> bool:
    try:
        requests.get(f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/", timeout=1)
        return True
    except requests.RequestException:
        return False


requires_server = pytest.mark.skipif(
    not _server_up(), reason="whisper-server not running"
)


# --- unit tests (no server needed) ---

def test_transcribe_returns_stripped_text_on_200(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"RIFFDATA")
    resp = MagicMock(status_code=200, text="  привет мир \n")
    with patch("handsfree.engine.requests.post", return_value=resp):
        assert engine.transcribe(str(wav)) == "привет мир"


def test_transcribe_returns_empty_on_non_200(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    resp = MagicMock(status_code=500, text="boom")
    with patch("handsfree.engine.requests.post", return_value=resp):
        assert engine.transcribe(str(wav)) == ""


def test_transcribe_returns_empty_on_connection_error(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    with patch("handsfree.engine.requests.post", side_effect=requests.ConnectionError):
        assert engine.transcribe(str(wav)) == ""


def test_transcribe_does_not_pin_temperature_to_zero(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    captured = {}

    def fake_post(url, files, data, timeout):
        captured.update(data)
        return MagicMock(status_code=200, text="ok")

    with patch("handsfree.engine.requests.post", side_effect=fake_post):
        engine.transcribe(str(wav))
    assert captured.get("temperature") != "0"
    assert captured["response_format"] == "text"


# --- integration tests (skipped unless a server is running) ---

@requires_server
def test_transcribe_russian_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "ru.wav")).lower()
    assert "привет" in text
    assert "погода" in text


@requires_server
def test_transcribe_english_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "en.wav")).lower()
    assert "weather" in text
