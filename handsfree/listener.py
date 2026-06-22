import queue
import re
import threading
import time
import math
import array

from handsfree import config


def _normalize(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


class WakePhraseMatcher:
    """Нечёткий матч фразы-активатора в строке распознавателя."""

    def __init__(self, phrase: str = config.WAKE_PHRASE):
        toks = phrase.lower().split()
        if len(toks) < 2:
            raise ValueError(f"WAKE_PHRASE must have at least 2 words, got: {phrase!r}")
        self._verb_prefix = toks[1][:4]  # "запи" — «запись» and «запиши» share only «запи»

    def matches(self, text: str) -> bool:
        toks = _normalize(text)
        has_name = any(t.startswith("сан") or t.startswith("сон") for t in toks)
        has_verb = any(t.startswith(self._verb_prefix) for t in toks)
        return has_name and has_verb


class SilenceEndpointer:
    """Эндпоинтинг по тишине: стоп после N мс без речи или по жёсткому потолку."""

    def __init__(self, silence_ms: int = config.SILENCE_MS,
                 initial_silence_ms: int = config.INITIAL_SILENCE_MS,
                 max_capture_ms: int = config.MAX_CAPTURE_MS):
        self._silence = silence_ms / 1000
        self._initial_silence = initial_silence_ms / 1000
        self._max = max_capture_ms / 1000
        self._start = 0.0
        self._last_speech = 0.0
        self._has_spoken = False

    def start(self, now: float) -> None:
        self._start = now
        self._last_speech = now
        self._has_spoken = False

    def update(self, now: float, has_speech: bool) -> None:
        if has_speech:
            self._last_speech = now
            self._has_spoken = True

    def should_stop(self, now: float) -> bool:
        if now - self._start >= self._max:
            return True
        timeout = self._silence if self._has_spoken else self._initial_silence
        return now - self._last_speech >= timeout


def needs_reopen(now: float, last_block_at: float, heartbeat_ms: int, errored: bool) -> bool:
    if errored:
        return True
    return (now - last_block_at) * 1000 >= heartbeat_ms


def backoff_delays(base: float = 0.3, factor: float = 2.0, cap: float = 5.0):
    delay = base
    while True:
        yield delay
        delay = min(delay * factor, cap)


class AudioStream:
    """Резидентный 16k mono int16 поток с watchdog-переоткрытием при смене устройства."""

    def __init__(self, blocksize: int = 480, heartbeat_ms: int = config.HEARTBEAT_MS):
        self._blocksize = blocksize
        self._heartbeat_ms = heartbeat_ms
        self._q: queue.Queue[bytes] = queue.Queue()
        self._last_block_at = time.monotonic()
        self._errored = False
        self._stop = threading.Event()
        self._stream = None  # sd.RawInputStream — imported lazily inside _open
        self._watchdog = threading.Thread(target=self._supervise, daemon=True)

    def _callback(self, indata, frames, time_info, status):
        if status:
            self._errored = True
        self._last_block_at = time.monotonic()
        self._q.put(bytes(indata))

    def _open(self) -> None:
        import sounddevice as sd  # lazy: sounddevice may not be installed at import time
        self._errored = False
        self._stream = sd.RawInputStream(
            samplerate=16000,
            channels=1,
            dtype="int16",
            blocksize=self._blocksize,
            device=None,
            callback=self._callback,
        )
        self._stream.start()
        self._last_block_at = time.monotonic()

    def _close_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def _supervise(self) -> None:
        delays = backoff_delays()
        while not self._stop.is_set():
            if needs_reopen(time.monotonic(), self._last_block_at,
                            self._heartbeat_ms, self._errored):
                self._close_stream()
                try:
                    self._open()
                    delays = backoff_delays()
                except Exception:
                    time.sleep(next(delays))
                    continue
            self._stop.wait(0.3)

    def start(self) -> None:
        self._open()
        self._watchdog.start()

    def blocks(self):
        while not self._stop.is_set():
            try:
                yield self._q.get(timeout=0.5)
            except queue.Empty:
                continue

    def close(self) -> None:
        self._stop.set()
        self._close_stream()


class VoiceListener:
    """Always-on автомат: listening → capturing → listening."""

    def __init__(self, recognizer, matcher, endpointer, fb, busy,
                 on_capture, clock=time.monotonic, ui_queue=None):
        self._rec = recognizer
        self._matcher = matcher
        self._ep = endpointer
        self._fb = fb
        self._busy = busy
        self._on_capture = on_capture
        self._clock = clock
        self._ui_queue = ui_queue
        self.state = "listening"
        self._buffer: list[bytes] = []

    def feed(self, pcm: bytes) -> None:
        if self.state == "listening":
            if self._busy.locked():
                return  # авто-пауза: другой контур диктует
            text = self._rec.accept(pcm)
            if self._matcher.matches(text) and self._busy.acquire(blocking=False):
                self._fb.start()
                self._rec.reset()
                self._buffer = []
                self._ep.start(self._clock())
                self.state = "capturing"
                if self._ui_queue:
                    self._ui_queue.put("show")
            return
        # capturing
        self._buffer.append(pcm)

        # calculate approximate RMS volume (0.0 to ~1.0 scaled)
        if self._ui_queue:
            samples = array.array('h', pcm)
            if len(samples) > 0:
                rms = math.sqrt(sum(s*s for s in samples) / len(samples))
                vol = min(rms / 32768.0 * 10, 1.0)  # scale up for visibility
                self._ui_queue.put(f"volume:{vol}")

        text = self._rec.accept(pcm)
        now = self._clock()
        self._ep.update(now, has_speech=bool(text))
        if self._ep.should_stop(now):
            self._fb.stop()
            if self._ui_queue:
                self._ui_queue.put("processing")
            pcm_all = b"".join(self._buffer)
            self._buffer = []
            try:
                self._on_capture(pcm_all)
            finally:
                self._busy.release()
                self._rec.reset()
                self.state = "listening"

    def abort(self) -> None:
        """Прерывание захвата (смена устройства): без вставки обрывка."""
        if self.state == "capturing":
            self._fb.error()
            if self._ui_queue:
                self._ui_queue.put("hide")
            self._buffer = []
            self._busy.release()
            self._rec.reset()
            self.state = "listening"
