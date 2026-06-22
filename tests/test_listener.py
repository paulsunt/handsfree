from handsfree.listener import SilenceEndpointer, WakePhraseMatcher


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
