from handsfree.listener import WakePhraseMatcher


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
