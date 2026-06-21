from pathlib import Path

from handsfree import engine

SAMPLES = Path(__file__).parent / "samples"


def test_transcribe_russian_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "ru.wav")).lower()
    assert "привет" in text
    assert "погода" in text


def test_transcribe_english_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "en.wav")).lower()
    assert "weather" in text


def test_transcribe_returns_string():
    text = engine.transcribe(str(SAMPLES / "ru.wav"))
    assert isinstance(text, str)
