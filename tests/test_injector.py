import pyperclip

from handsfree import injector


def test_paste_text_restores_previous_clipboard():
    pyperclip.copy("ПРЕЖНИЙ")
    seen = {}

    def fake_paste():
        seen["clip"] = pyperclip.paste()  # что было в буфере во время вставки

    injector.paste_text("новый текст", paste=fake_paste)

    assert seen["clip"] == "новый текст"        # во время вставки — наш текст
    assert pyperclip.paste() == "ПРЕЖНИЙ"        # после — буфер восстановлен


def test_paste_text_empty_does_nothing():
    pyperclip.copy("ПРЕЖНИЙ")
    called = {"n": 0}

    def fake_paste():
        called["n"] += 1

    injector.paste_text("", paste=fake_paste)

    assert called["n"] == 0
    assert pyperclip.paste() == "ПРЕЖНИЙ"
