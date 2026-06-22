import pyperclip

from handsfree import injector


def test_paste_text_restores_previous_clipboard():
    pyperclip.copy("ПРЕЖНИЙ")
    seen = {}

    def fake_paste():
        seen["clip"] = pyperclip.paste()

    injector.paste_text("новый текст", paste=fake_paste, _get_app=lambda: "Arc")

    assert seen["clip"] == "новый текст"
    assert pyperclip.paste() == "ПРЕЖНИЙ"


def test_paste_text_empty_does_nothing():
    pyperclip.copy("ПРЕЖНИЙ")
    called = {"n": 0}

    def fake_paste():
        called["n"] += 1

    injector.paste_text("", paste=fake_paste, _get_app=lambda: "Arc")

    assert called["n"] == 0
    assert pyperclip.paste() == "ПРЕЖНИЙ"


def test_paste_text_types_in_terminal():
    typed = []

    def fake_type(text):
        typed.append(text)

    original_type = injector._type_text
    injector._type_text = fake_type
    try:
        injector.paste_text("привет мир", _get_app=lambda: "iTerm2")
    finally:
        injector._type_text = original_type

    assert typed == ["привет мир"]


def test_terminal_strips_newlines():
    typed = []

    def fake_type(text):
        typed.append(text)

    original_type = injector._type_text
    injector._type_text = fake_type
    try:
        injector.paste_text("команда\nследующая", _get_app=lambda: "iTerm2")
    finally:
        injector._type_text = original_type

    assert "\n" not in typed[0]
    assert typed[0] == "команда следующая"
