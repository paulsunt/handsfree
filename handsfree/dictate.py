import os
import signal
import sys
import threading

from handsfree import config, feedback as _feedback
from handsfree.engine import transcribe as _transcribe
from handsfree.injector import paste_text as _paste
from handsfree.recorder import Recorder
from handsfree.server import WhisperServer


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
    if not config.WHISPER_SERVER.exists():
        print(f"Нет whisper-server: {config.WHISPER_SERVER}. Запусти setup.sh.")
        ok = False
    if not config.MODEL_PATH.exists():
        print(f"Нет модели: {config.MODEL_PATH}. Запусти setup.sh.")
        ok = False
    return ok


def main(make_server=WhisperServer) -> None:
    if not _check_prerequisites():
        sys.exit(1)

    server = make_server()
    try:
        server.start()
    except RuntimeError as e:
        print(f"whisper-server не запустился: {e}")
        sys.exit(1)

    d = Dictation(
        recorder=Recorder(),
        transcribe=lambda wav: _transcribe(wav, config.LANGUAGE),
        paste=_paste,
        fb=_feedback,
    )

    _toggle = threading.Event()

    def _on_sigusr1(signum, frame):
        _toggle.set()

    signal.signal(signal.SIGUSR1, _on_sigusr1)

    print("Готов. Триггер: Automator Quick Action → Handsfree Toggle. Ctrl+C для выхода.")

    try:
        while True:
            if _toggle.wait(timeout=1.0):
                _toggle.clear()
                threading.Thread(target=d.on_hotkey, daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()


if __name__ == "__main__":
    main()
