import time

import pyperclip
from AppKit import NSWorkspace
from pynput.keyboard import Controller, Key

_TERMINAL_APPS = {"iTerm2", "Terminal"}


def _focused_app() -> str:
    return NSWorkspace.sharedWorkspace().frontmostApplication().localizedName()


def _cmd_v() -> None:
    kb = Controller()
    with kb.pressed(Key.cmd):
        kb.press("v")
        kb.release("v")
    time.sleep(0.15)  # wait for app to read clipboard before we restore it


def _type_text(text: str) -> None:
    Controller().type(text)


def paste_text(text: str, paste=_cmd_v, _get_app=_focused_app) -> None:
    """Вставляет text: в терминалах печатает посимвольно, иначе clipboard+Cmd+V."""
    if not text:
        return
    if _get_app() in _TERMINAL_APPS:
        safe = text.replace("\n", " ").replace("\r", "")
        _type_text(safe)
    else:
        previous = pyperclip.paste()
        try:
            pyperclip.copy(text)
            paste()
        finally:
            pyperclip.copy(previous)
