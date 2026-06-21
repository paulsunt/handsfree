import pytest

from handsfree import dictate
from handsfree.dictate import Dictation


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
    d, rec, fb, pasted = make("привет мир")
    d.on_hotkey()  # старт
    d.on_hotkey()  # стоп + распознавание
    assert d.state == "idle"
    assert pasted == ["привет мир"]
    assert "insert" in fb.events


def test_empty_transcription_triggers_error_sound_and_no_paste():
    d, rec, fb, pasted = make("")
    d.on_hotkey()
    d.on_hotkey()
    assert pasted == []
    assert "error" in fb.events
    assert d.state == "idle"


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
