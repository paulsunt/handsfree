import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import threading

from handsfree.listener import (
    SilenceEndpointer,
    VoiceListener,
    WakePhraseMatcher,
    backoff_delays,
    needs_reopen,
)


class FakeRecognizer:
    """Возвращает заранее заданные строки по очереди; пустая = тишина."""
    def __init__(self, texts):
        self._texts = list(texts)
        self.resets = 0

    def accept(self, pcm):
        return self._texts.pop(0) if self._texts else ""

    def reset(self):
        self.resets += 1


class FakeFb:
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


def _clock_from(values):
    it = iter(values)
    return lambda: next(it)


def test_activates_on_wake_phrase_and_captures_until_silence():
    rec = FakeRecognizer(["саня запись", "привет мир", "", ""])
    fb = FakeFb()
    captured = []
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(silence_ms=2000, max_capture_ms=30000),
        fb=fb,
        busy=threading.Lock(),
        on_capture=lambda pcm: captured.append(pcm),
        clock=_clock_from([0.0, 0.0, 0.5, 2.6]),
    )
    vl.feed(b"a")   # wake → capturing, fb.start
    assert vl.state == "capturing"
    assert "start" in fb.events
    assert rec.resets == 1
    vl.feed(b"b")   # speech "привет мир" at t=0.5
    vl.feed(b"c")   # silence at... still <2s
    vl.feed(b"d")   # silence at 2.6 → stop
    assert vl.state == "listening"
    assert "stop" in fb.events
    assert captured == [b"bcd"]   # buffer excludes wake block, includes post-wake blocks


def test_wake_block_not_in_capture_buffer():
    rec = FakeRecognizer(["саня запись", "", ""])
    fb = FakeFb()
    captured = []
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(silence_ms=2000, max_capture_ms=30000),
        fb=fb,
        busy=threading.Lock(),
        on_capture=lambda pcm: captured.append(pcm),
        clock=_clock_from([0.0, 0.0, 2.5]),
    )
    vl.feed(b"WAKE")   # activator block — must NOT be in buffer
    vl.feed(b"x")
    vl.feed(b"y")      # silence → stop at 2.5
    assert captured == [b"xy"]


def test_ignored_while_busy():
    busy = threading.Lock()
    busy.acquire()
    rec = FakeRecognizer(["саня запись"])
    fb = FakeFb()
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(),
        fb=fb,
        busy=busy,
        on_capture=lambda pcm: None,
        clock=lambda: 0.0,
    )
    vl.feed(b"a")
    assert vl.state == "listening"
    assert fb.events == []


def test_abort_releases_and_errors():
    busy = threading.Lock()
    rec = FakeRecognizer(["саня запись", ""])
    fb = FakeFb()
    vl = VoiceListener(
        recognizer=rec, matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(), fb=fb, busy=busy,
        on_capture=lambda pcm: None, clock=_clock_from([0.0, 0.0]),
    )
    vl.feed(b"a")             # → capturing, busy held
    assert vl.state == "capturing"
    vl.abort()
    assert vl.state == "listening"
    assert "error" in fb.events
    assert busy.acquire(blocking=False) is True   # released


def test_matches_exact_phrase():
    m = WakePhraseMatcher()
    assert m.matches("саня запись") is True


def test_matches_with_comma_and_caps():
    m = WakePhraseMatcher()
    assert m.matches("Саня, запись") is True


def test_matches_zapishi_variant():
    m = WakePhraseMatcher()
    assert m.matches("саня запиши") is True


def test_rejects_missing_name():
    m = WakePhraseMatcher()
    assert m.matches("запись экрана") is False


def test_rejects_missing_verb():
    m = WakePhraseMatcher()
    assert m.matches("саня привет") is False


def test_rejects_empty():
    m = WakePhraseMatcher()
    assert m.matches("") is False


def test_stops_after_silence_window():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=100.0)
    ep.update(now=100.5, has_speech=True)
    assert ep.should_stop(now=101.0) is False      # 0.5s silence
    assert ep.should_stop(now=102.5) is True       # 2.0s since last speech


def test_speech_resets_silence_timer():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=0.0)
    ep.update(now=1.9, has_speech=True)
    assert ep.should_stop(now=3.8) is False         # reset at 1.9, only 1.9s gap
    assert ep.should_stop(now=3.95) is True          # 2.05s gap


def test_max_capture_forces_stop():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=0.0)
    # constant speech, never silent — but cap hits at 30s
    ep.update(now=29.0, has_speech=True)
    assert ep.should_stop(now=30.0) is True


def test_needs_reopen_on_error():
    assert needs_reopen(now=10.0, last_block_at=10.0, heartbeat_ms=1500, errored=True) is True


def test_needs_reopen_on_silence_gap():
    assert needs_reopen(now=12.0, last_block_at=10.0, heartbeat_ms=1500, errored=False) is True
    assert needs_reopen(now=11.0, last_block_at=10.0, heartbeat_ms=1500, errored=False) is False


def test_backoff_delays_sequence():
    gen = backoff_delays(base=0.3, factor=2.0, cap=5.0)
    got = [round(next(gen), 4) for _ in range(6)]
    assert got == [0.3, 0.6, 1.2, 2.4, 4.8, 5.0]
