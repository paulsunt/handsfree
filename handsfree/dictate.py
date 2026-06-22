import signal
import sys
import threading
import multiprocessing

from handsfree import audio, config, feedback as _feedback
from handsfree.engine import transcribe as _transcribe
from handsfree.injector import paste_text as _paste
from handsfree.listener import AudioStream, SilenceEndpointer, VoiceListener, WakePhraseMatcher
from handsfree.recognizer import VoskRecognizer
from handsfree.recorder import Recorder
from handsfree.server import WhisperServer
from handsfree.ui import run_ui


def transcribe_and_paste(wav, transcribe, paste, fb) -> bool:
    """Распознаёт wav и вставляет текст. True если что-то вставлено."""
    text = transcribe(wav)
    if text:
        paste(text)
        fb.insert()
        return True
    fb.error()
    return False


busy = threading.Lock()  # общий замок авто-паузы (хоткей ↔ голос)


class Dictation:
    def __init__(self, recorder, transcribe, paste, fb, busy=None, ui_queue=None):
        self._recorder = recorder
        self._transcribe = transcribe
        self._paste = paste
        self._fb = fb
        self._busy = busy or threading.Lock()
        self._ui_queue = ui_queue
        self.state = "idle"

    def on_hotkey(self) -> None:
        if self.state == "idle":
            if not self._busy.acquire(blocking=False):
                return  # другой контур уже диктует — игнорируем
            started = False
            try:
                self.state = "recording"
                self._fb.start()
                if self._ui_queue:
                    self._ui_queue.put("show")
                self._recorder.start()
                started = True
            finally:
                if not started:
                    if self._ui_queue:
                        self._ui_queue.put("hide")
                    self._busy.release()
                    self.state = "idle"
        elif self.state == "recording":
            self.state = "transcribing"
            self._fb.stop()
            if self._ui_queue:
                self._ui_queue.put("processing")
            try:
                wav = self._recorder.stop()
                transcribe_and_paste(wav, self._transcribe, self._paste, self._fb)
            finally:
                if self._ui_queue:
                    self._ui_queue.put("hide")
                self._busy.release()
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
    if not config.VOSK_MODEL_PATH.exists():
        print(f"Нет Vosk-модели: {config.VOSK_MODEL_PATH}. Запусти setup.sh.")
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

    # Start UI Process
    ui_queue = multiprocessing.Queue()
    ui_process = multiprocessing.Process(target=run_ui, args=(ui_queue,), daemon=True)
    ui_process.start()

    d = Dictation(
        recorder=Recorder(),
        transcribe=lambda wav: _transcribe(wav, config.LANGUAGE),
        paste=_paste,
        fb=_feedback,
        busy=busy,
        ui_queue=ui_queue,
    )

    _toggle = threading.Event()

    def _on_sigusr1(signum, frame):
        _toggle.set()

    signal.signal(signal.SIGUSR1, _on_sigusr1)

    print("Готов. Триггер: Automator Quick Action → Handsfree Toggle. Ctrl+C для выхода.")

    def _on_capture(pcm: bytes) -> None:
        wav = audio.write_wav(pcm)
        filtered = audio.filter_wav(wav)
        try:
            transcribe_and_paste(
                filtered,
                lambda w: _transcribe(w, config.LANGUAGE),
                _paste,
                _feedback,
            )
        finally:
            ui_queue.put("hide")

    voice = None
    stream = None
    try:
        stream = AudioStream()
        stream.start()
        voice = VoiceListener(
            recognizer=VoskRecognizer(str(config.VOSK_MODEL_PATH)),
            matcher=WakePhraseMatcher(),
            endpointer=SilenceEndpointer(),
            fb=_feedback,
            busy=busy,
            on_capture=_on_capture,
            ui_queue=ui_queue,
        )

        def _voice_loop():
            # abort() is intentionally unwired for MVP; device-change recovery
            # is via silence-timeout (SilenceEndpointer) — calling abort() from
            # another thread while feed() runs risks a double-release of busy.
            for block in stream.blocks():
                voice.feed(block)

        threading.Thread(target=_voice_loop, daemon=True).start()
    except Exception as e:  # голосовой контур не должен ронять демон
        print(f"Голосовая активация недоступна: {e}. Хоткей работает.")

    try:
        while True:
            if _toggle.wait(timeout=1.0):
                _toggle.clear()
                threading.Thread(target=d.on_hotkey, daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        if stream is not None:
            stream.close()
        server.stop()


if __name__ == "__main__":
    main()
