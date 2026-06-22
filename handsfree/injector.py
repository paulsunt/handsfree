import time

import pyperclip
from AppKit import NSWorkspace
from pynput.keyboard import Controller, Key


_TERMINAL_APPS = {"iTerm2", "Terminal"}


def _focused_app() -> str:
    return NSWorkspace.sharedWorkspace().frontmostApplication().localizedName()


def _cmd_v() -> None:
    kb = Controller()
    # Release any modifiers that might be physically held down (e.g. Cmd+Shift+2)
    for key in (
        Key.shift, Key.shift_l, Key.shift_r,
        Key.cmd, Key.cmd_l, Key.cmd_r,
        Key.alt, Key.alt_l, Key.alt_r,
        Key.ctrl, Key.ctrl_l, Key.ctrl_r,
    ):
        kb.release(key)
    with kb.pressed(Key.cmd):
        kb.press("v")
        kb.release("v")
    time.sleep(0.3)  # wait for app to read clipboard before we restore it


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
