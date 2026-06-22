import threading

import pytest

from handsfree import dictate
from handsfree.dictate import Dictation, transcribe_and_paste


class FakeRecorder:
    def __init__(self):
        self.started = False
    def start(self):
        self.started = True
    def stop(self):
        self.started = False
        return "/tmp/fake.wav"


class FakeFeedback:
    def __init__(self):
        self.events = []
    def start(self):
        self.events.append("start")
    def stop(self):
        self.events.append("stop")
    def insert(self):
        self.events.append("insert")
    def error(self):
        self.events.append("error")


def make(transcribe_result="привет"):
    rec = FakeRecorder()
    fb = FakeFeedback()
    pasted = []
    d = Dictation(
        recorder=rec,
        transcribe=lambda wav: transcribe_result,
        paste=lambda text: pasted.append(text),
        fb=fb,
    )
    return d, rec, fb, pasted


def test_first_press_starts_recording():
    d, rec, fb, _ = make()
    d.on_hotkey()
    assert d.state == "recording"
    assert rec.started is True
    assert fb.events == ["start"]


def test_second_press_transcribes_and_pastes():
    d, _, fb, pasted = make("привет мир")
    d.on_hotkey()  # старт
    d.on_hotkey()  # стоп + распознавание
    assert d.state == "idle"
    assert pasted == ["привет мир"]
    assert "insert" in fb.events


def test_empty_transcription_triggers_error_sound_and_no_paste():
    d, _, fb, pasted = make("")
    d.on_hotkey()
    d.on_hotkey()
    assert pasted == []
    assert "error" in fb.events
    assert d.state == "idle"


def test_transcribe_and_paste_pastes_nonempty():
    fb = FakeFeedback()
    pasted = []
    ok = transcribe_and_paste(
        "/tmp/x.wav",
        transcribe=lambda wav: "привет",
        paste=lambda t: pasted.append(t),
        fb=fb,
    )
    assert ok is True
    assert pasted == ["привет"]
    assert "insert" in fb.events


def test_transcribe_and_paste_errors_on_empty():
    fb = FakeFeedback()
    pasted = []
    ok = transcribe_and_paste(
        "/tmp/x.wav",
        transcribe=lambda wav: "",
        paste=lambda t: pasted.append(t),
        fb=fb,
    )
    assert ok is False
    assert pasted == []
    assert "error" in fb.events


def test_hotkey_ignored_when_busy_held():
    rec = FakeRecorder()
    fb = FakeFeedback()
    held = threading.Lock()
    held.acquire()  # simulate voice contour mid-dictation
    d = Dictation(
        recorder=rec,
        transcribe=lambda wav: "x",
        paste=lambda t: None,
        fb=fb,
        busy=held,
    )
    d.on_hotkey()
    assert d.state == "idle"
    assert rec.started is False
    assert fb.events == []


class _FakeServerFail:
    def start(self, *a, **k):
        raise RuntimeError("boom")

    def stop(self):
        pass


def test_main_exits_when_server_fails_to_start(monkeypatch):
    monkeypatch.setattr(dictate, "_check_prerequisites", lambda: True)
    with pytest.raises(SystemExit) as exc:
        dictate.main(make_server=lambda: _FakeServerFail())
    assert exc.value.code == 1


def test_prerequisites_requires_vosk_model(monkeypatch, capsys):
    from unittest.mock import MagicMock
    present = MagicMock()
    present.exists.return_value = True
    absent = MagicMock()
    absent.exists.return_value = False
    monkeypatch.setattr(dictate.config, "WHISPER_SERVER", present)
    monkeypatch.setattr(dictate.config, "MODEL_PATH", present)
    monkeypatch.setattr(dictate.config, "VOSK_MODEL_PATH", absent)
    assert dictate._check_prerequisites() is False
    assert "Vosk" in capsys.readouterr().out
