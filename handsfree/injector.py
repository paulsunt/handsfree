import time

import pyperclip
from pynput.keyboard import Controller, Key


def _cmd_v() -> None:
    kb = Controller()
    with kb.pressed(Key.cmd):
        kb.press("v")
        kb.release("v")
    time.sleep(0.15)  # wait for app to read clipboard before we restore it


def paste_text(text: str, paste=_cmd_v) -> None:
    """Вставляет text в активное поле через буфер + Cmd+V, восстанавливая буфер."""
    if not text:
        return
    previous = pyperclip.paste()
    try:
        pyperclip.copy(text)
        paste()
    finally:
        pyperclip.copy(previous)
