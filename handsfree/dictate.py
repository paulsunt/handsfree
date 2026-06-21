import sys

from handsfree import config, feedback as _feedback
from handsfree.engine import transcribe as _transcribe
from handsfree.injector import paste_text as _paste
from handsfree.recorder import Recorder


class Dictation:
    def __init__(self, recorder, transcribe, paste, fb):
        self._recorder = recorder
        self._transcribe = transcribe
        self._paste = paste
        self._fb = fb
        self.state = "idle"

    def on_hotkey(self) -> None:
        if self.state == "idle":
            self.state = "recording"
            self._fb.start()
            self._recorder.start()
        elif self.state == "recording":
            self.state = "transcribing"
            self._fb.stop()
            wav = self._recorder.stop()
            text = self._transcribe(wav)
            if text:
                self._paste(text)
                self._fb.insert()
            else:
                self._fb.error()
            self.state = "idle"
        # state == "transcribing": игнорируем повторное нажатие (защита от гонки)


def _check_prerequisites() -> bool:
    ok = True
    if not config.WHISPER_CLI.exists():
        print(f"Нет whisper-cli: {config.WHISPER_CLI}. Запусти setup.sh.")
        ok = False
    if not config.MODEL_PATH.exists():
        print(f"Нет модели: {config.MODEL_PATH}. Запусти setup.sh.")
        ok = False
    return ok


def main() -> None:
    if not _check_prerequisites():
        sys.exit(1)
    from pynput import keyboard

    d = Dictation(
        recorder=Recorder(),
        transcribe=lambda wav: _transcribe(wav, config.LANGUAGE),
        paste=_paste,
        fb=_feedback,
    )
    print(f"Готов. Хоткей: {config.HOTKEY} (Option+Q). Ctrl+C для выхода.")
    print("Если хоткей не реагирует — выдай Input Monitoring и Accessibility в System Settings.")
    with keyboard.GlobalHotKeys({config.HOTKEY: d.on_hotkey}) as h:
        h.join()


if __name__ == "__main__":
    main()
