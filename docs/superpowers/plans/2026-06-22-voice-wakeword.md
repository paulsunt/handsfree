# Voice Wake-Word Activation + Engine Improvements — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an always-on voice contour that starts dictation on the phrase «Саня, запись» and ends on 2s of silence, coexisting with the existing hotkey path; plus small whisper engine tweaks.

**Architecture:** A lightweight Vosk (small ru) recognizer runs on a persistent `sounddevice` stream and detects the wake phrase + silence endpoint. After endpoint, buffered PCM is denoised and sent to the resident whisper-server (turbo) for the quality transcription, then pasted. A shared `busy` lock (auto-pause) prevents the voice contour and the hotkey contour from colliding. Hardware edges (sounddevice, Vosk, ffmpeg, whisper HTTP) are thin adapters; all decision logic is pure and unit-tested.

**Tech Stack:** Python 3.10+, Vosk (`vosk-model-small-ru-0.22`), sounddevice/PortAudio, whisper.cpp (`whisper-server`, Metal), ffmpeg, pytest, ruff.

## Global Constraints

- Python target: `py310` (ruff `target-version = "py310"`); line length 100.
- Dependency floors stay pinned in `requirements.txt`; add `vosk` and `sounddevice` as new pinned deps.
- Comments/strings in Russian are fine (ruff RUF001-003 ignored); match the existing bilingual comment style.
- Tests follow the existing style: dependency injection + plain Fake classes, no network/audio in unit tests; integration/acceptance items are manual.
- The voice contour is **additive and isolated**: it must never crash the process or break the hotkey path. Any failure costs at most one dictation + a Basso sound.
- Whisper transcription language stays `language="auto"` (user mixes ru/uk/en mid-sentence). Do not pin it.
- Wake phrase constant: `WAKE_PHRASE = "саня запись"`. Silence endpoint `SILENCE_MS = 2000`. Max capture `MAX_CAPTURE_MS = 30000`. Heartbeat `HEARTBEAT_MS = 1500`.

---

### Task 1: Temperature fallback in engine

**Files:**
- Modify: `handsfree/engine.py:12-30`
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `engine.transcribe(wav_path: str, language: str = "auto") -> str` (unchanged signature; behavior no longer pins temperature to "0").

**Rationale:** The current request sends `"temperature": "0"`, which fixes the *starting* temperature. Dropping it lets whisper-server use its default temperature plus `temperature_inc` fallback, which recovers from decoding failures (repetition/hallucination loops).

- [ ] **Step 1: Write the failing test**

Add to `tests/test_engine.py`:

```python
def test_transcribe_does_not_pin_temperature_to_zero(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    captured = {}

    def fake_post(url, files, data, timeout):
        captured.update(data)
        return MagicMock(status_code=200, text="ok")

    with patch("handsfree.engine.requests.post", side_effect=fake_post):
        engine.transcribe(str(wav))
    assert captured.get("temperature") != "0"
    assert captured["response_format"] == "text"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_engine.py::test_transcribe_does_not_pin_temperature_to_zero -v`
Expected: FAIL — `assert "0" != "0"` (temperature currently pinned).

- [ ] **Step 3: Remove the pinned temperature**

In `handsfree/engine.py`, change the `data=` dict in the `requests.post` call to drop the temperature key:

```python
                data={
                    "language": language,
                    "response_format": "text",
                },
```

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_engine.py -v`
Expected: PASS (all engine unit tests, including the new one).

- [ ] **Step 5: Commit**

```bash
git add handsfree/engine.py tests/test_engine.py
git commit -m "feat: drop pinned temperature so whisper uses fallback decoding"
```

---

### Task 2: Turbo model + flash attention

**Files:**
- Modify: `handsfree/config.py:7` (model path)
- Modify: `handsfree/server.py:9-17` (add `-fa`)
- Modify: `setup.sh:24-30` (download turbo model)
- Test: `tests/test_server.py`, `tests/test_config.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `config.MODEL_PATH` now points at `ggml-large-v3-turbo.bin`; `server.build_server_cmd()` includes `-fa`.

**Rationale:** `large-v3-turbo` is ~5–8× faster than `large-v3` on Metal at near-equal quality, and resolves the config/setup model mismatch. `-fa` (flash attention) speeds Metal inference for free.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_server.py`:

```python
def test_build_server_cmd_enables_flash_attention():
    cmd = server.build_server_cmd()
    assert "-fa" in cmd
```

Add to `tests/test_config.py`:

```python
def test_model_is_large_v3_turbo():
    assert config.MODEL_PATH.name == "ggml-large-v3-turbo.bin"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_server.py::test_build_server_cmd_enables_flash_attention tests/test_config.py::test_model_is_large_v3_turbo -v`
Expected: FAIL — `-fa` not present; model name is `ggml-large-v3.bin`.

- [ ] **Step 3: Update config and server cmd**

In `handsfree/config.py`:

```python
MODEL_PATH = ROOT / "models" / "ggml-large-v3-turbo.bin"
```

In `handsfree/server.py`, add `-fa` to the returned list (after `-nt`):

```python
def build_server_cmd() -> list[str]:
    return [
        str(config.WHISPER_SERVER),
        "-m", str(config.MODEL_PATH),
        "--host", config.SERVER_HOST,
        "--port", str(config.SERVER_PORT),
        "-l", config.LANGUAGE,
        "-nt",
        "-fa",
    ]
```

- [ ] **Step 4: Update setup.sh model download**

In `setup.sh`, replace the "Загрузка модели medium" block with:

```bash
echo "==> Загрузка модели large-v3-turbo"
mkdir -p models
if [ ! -f models/ggml-large-v3-turbo.bin ]; then
  bash vendor/whisper.cpp/models/download-ggml-model.sh large-v3-turbo
  mv vendor/whisper.cpp/models/ggml-large-v3-turbo.bin models/ggml-large-v3-turbo.bin
fi
```

- [ ] **Step 5: Run tests to verify pass**

Run: `python3 -m pytest tests/test_server.py tests/test_config.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add handsfree/config.py handsfree/server.py setup.sh tests/test_server.py tests/test_config.py
git commit -m "feat: switch to large-v3-turbo + flash attention"
```

---

### Task 3: Extract transcribe_and_paste + shared busy lock

**Files:**
- Modify: `handsfree/dictate.py:12-36` (Dictation) and add module-level helpers
- Test: `tests/test_dictate.py`

**Interfaces:**
- Consumes: `engine.transcribe`, `injector.paste_text`, `feedback` (as before).
- Produces:
  - `dictate.transcribe_and_paste(wav: str, transcribe: Callable[[str], str], paste: Callable[[str], None], fb) -> bool` — transcribes, pastes + `fb.insert()` on non-empty text, else `fb.error()`; returns `True` if text was pasted.
  - `dictate.busy` — a module-level `threading.Lock` shared by both contours (auto-pause).
  - `Dictation.__init__(self, recorder, transcribe, paste, fb, busy=None)` — `busy` defaults to a fresh `threading.Lock()`. The hotkey path holds `busy` for the whole record→transcribe session.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dictate.py`:

```python
import threading
from handsfree.dictate import transcribe_and_paste


def test_transcribe_and_paste_pastes_nonempty():
    fb = FakeFeedback()
    pasted = []
    ok = transcribe_and_paste(
        "/tmp/x.wav",
        transcribe=lambda wav: "привет",
        paste=lambda t: pasted.append(t),
        fb=fb,
    )
    assert ok is True
    assert pasted == ["привет"]
    assert "insert" in fb.events


def test_transcribe_and_paste_errors_on_empty():
    fb = FakeFeedback()
    pasted = []
    ok = transcribe_and_paste(
        "/tmp/x.wav",
        transcribe=lambda wav: "",
        paste=lambda t: pasted.append(t),
        fb=fb,
    )
    assert ok is False
    assert pasted == []
    assert "error" in fb.events


def test_hotkey_ignored_when_busy_held():
    rec = FakeRecorder()
    fb = FakeFeedback()
    held = threading.Lock()
    held.acquire()  # simulate voice contour mid-dictation
    d = Dictation(
        recorder=rec,
        transcribe=lambda wav: "x",
        paste=lambda t: None,
        fb=fb,
        busy=held,
    )
    d.on_hotkey()
    assert d.state == "idle"
    assert rec.started is False
    assert fb.events == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_dictate.py -v`
Expected: FAIL — `transcribe_and_paste` undefined; `Dictation` has no `busy` param.

- [ ] **Step 3: Refactor dictate.py**

Replace the `Dictation` class and add the helper. Full new top of `handsfree/dictate.py` (imports unchanged from the original; `threading` already imported):

```python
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
    def __init__(self, recorder, transcribe, paste, fb, busy=None):
        self._recorder = recorder
        self._transcribe = transcribe
        self._paste = paste
        self._fb = fb
        self._busy = busy or threading.Lock()
        self.state = "idle"

    def on_hotkey(self) -> None:
        if self.state == "idle":
            if not self._busy.acquire(blocking=False):
                return  # другой контур уже диктует — игнорируем
            self.state = "recording"
            self._fb.start()
            self._recorder.start()
        elif self.state == "recording":
            self.state = "transcribing"
            self._fb.stop()
            wav = self._recorder.stop()
            try:
                transcribe_and_paste(wav, self._transcribe, self._paste, self._fb)
            finally:
                self._busy.release()
                self.state = "idle"
        # state == "transcribing": игнорируем повторное нажатие (защита от гонки)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_dictate.py -v`
Expected: PASS — including the original `test_first_press_starts_recording`, `test_second_press_transcribes_and_pastes`, `test_empty_transcription_triggers_error_sound_and_no_paste` (default fresh lock keeps them green).

- [ ] **Step 5: Commit**

```bash
git add handsfree/dictate.py tests/test_dictate.py
git commit -m "refactor: extract transcribe_and_paste + shared busy lock"
```

---

### Task 4: Shared audio helpers (audio.py)

**Files:**
- Create: `handsfree/audio.py`
- Modify: `handsfree/recorder.py:9-18` (use shared `AUDIO_FILTER`)
- Test: `tests/test_audio.py` (create), `tests/test_recorder.py`

**Interfaces:**
- Produces:
  - `audio.AUDIO_FILTER: str = "highpass=f=100,afftdn=nf=-20"`
  - `audio.write_wav(pcm: bytes, *, rate: int = 16000) -> str` — writes int16 mono PCM to a temp `.wav` (using stdlib `wave`), returns path.
  - `audio.build_filter_cmd(in_path: str, out_path: str) -> list[str]` — ffmpeg cmd applying `AUDIO_FILTER`.
  - `audio.filter_wav(in_path: str) -> str` — runs the filter to a new temp file; on ffmpeg failure returns `in_path` unchanged.
- Consumes: nothing new. `recorder.build_ffmpeg_cmd` now references `audio.AUDIO_FILTER`.

**Rationale:** The voice path captures raw PCM (no ffmpeg capture), so it needs WAV-writing + the denoise filter as post steps. Keep the filter string defined once (DRY) and share it with the recorder.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audio.py`:

```python
import wave

from handsfree import audio


def test_audio_filter_constant():
    assert audio.AUDIO_FILTER == "highpass=f=100,afftdn=nf=-20"


def test_build_filter_cmd_applies_filter():
    cmd = audio.build_filter_cmd("/tmp/in.wav", "/tmp/out.wav")
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-af") + 1] == audio.AUDIO_FILTER
    assert cmd[-1] == "/tmp/out.wav"


def test_write_wav_roundtrip():
    pcm = b"\x00\x01" * 1600  # 100 ms of int16 @16k
    path = audio.write_wav(pcm)
    with wave.open(path, "rb") as w:
        assert w.getframerate() == 16000
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.readframes(w.getnframes()) == pcm
```

Add to `tests/test_recorder.py`:

```python
def test_capture_cmd_uses_shared_audio_filter():
    from handsfree import audio
    cmd = recorder.build_ffmpeg_cmd(":0", "/tmp/out.wav")
    assert audio.AUDIO_FILTER in cmd
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_audio.py tests/test_recorder.py -v`
Expected: FAIL — `handsfree.audio` does not exist.

- [ ] **Step 3: Create audio.py**

Create `handsfree/audio.py`:

```python
import subprocess
import tempfile
import wave


AUDIO_FILTER = "highpass=f=100,afftdn=nf=-20"


def write_wav(pcm: bytes, *, rate: int = 16000) -> str:
    """Пишет int16 mono PCM во временный .wav, возвращает путь."""
    fd, path = tempfile.mkstemp(suffix=".wav")
    import os
    os.close(fd)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return path


def build_filter_cmd(in_path: str, out_path: str) -> list[str]:
    return ["ffmpeg", "-y", "-i", in_path, "-af", AUDIO_FILTER, out_path]


def filter_wav(in_path: str) -> str:
    """Прогоняет WAV через шумоподавление. При ошибке возвращает исходный путь."""
    fd, out_path = tempfile.mkstemp(suffix=".wav")
    import os
    os.close(fd)
    result = subprocess.run(build_filter_cmd(in_path, out_path), capture_output=True)
    if result.returncode != 0:
        return in_path
    return out_path
```

(Move the two `import os` to the top of the file with the other imports to satisfy ruff; shown inline here only for locality.)

- [ ] **Step 4: Point recorder at the shared filter**

In `handsfree/recorder.py`, import and use the constant:

```python
from handsfree import audio, config
```

and in `build_ffmpeg_cmd` replace the literal filter string:

```python
        "-af", audio.AUDIO_FILTER,
```

- [ ] **Step 5: Run tests to verify pass**

Run: `python3 -m pytest tests/test_audio.py tests/test_recorder.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add handsfree/audio.py handsfree/recorder.py tests/test_audio.py tests/test_recorder.py
git commit -m "feat: shared audio helpers (write_wav, filter_wav, AUDIO_FILTER)"
```

---

### Task 5: Voice config constants

**Files:**
- Modify: `handsfree/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `config.VOSK_MODEL_PATH` (Path to `models/vosk-model-small-ru-0.22`), `config.WAKE_PHRASE = "саня запись"`, `config.SILENCE_MS = 2000`, `config.MAX_CAPTURE_MS = 30000`, `config.HEARTBEAT_MS = 1500`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_config.py`:

```python
def test_voice_constants_present():
    assert config.VOSK_MODEL_PATH.name == "vosk-model-small-ru-0.22"
    assert config.WAKE_PHRASE == "саня запись"
    assert config.SILENCE_MS == 2000
    assert config.MAX_CAPTURE_MS == 30000
    assert config.HEARTBEAT_MS == 1500
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_config.py::test_voice_constants_present -v`
Expected: FAIL — attributes missing.

- [ ] **Step 3: Add constants**

Append to `handsfree/config.py`:

```python
# --- голосовая активация ---
VOSK_MODEL_PATH = ROOT / "models" / "vosk-model-small-ru-0.22"
WAKE_PHRASE = "саня запись"
SILENCE_MS = 2000
MAX_CAPTURE_MS = 30000
HEARTBEAT_MS = 1500
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_config.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add handsfree/config.py tests/test_config.py
git commit -m "feat: add voice wake-word config constants"
```

---

### Task 6: WakePhraseMatcher

**Files:**
- Create: `handsfree/listener.py` (first piece)
- Test: `tests/test_listener.py` (create)

**Interfaces:**
- Produces: `listener.WakePhraseMatcher(phrase: str = config.WAKE_PHRASE)` with method `matches(self, text: str) -> bool`. Matches when normalized tokens contain `"саня"` and any token starts with `"запис"` (tolerates «саня, запись», «саня запиши»).

- [ ] **Step 1: Write the failing test**

Create `tests/test_listener.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_listener.py -v`
Expected: FAIL — `handsfree.listener` does not exist.

- [ ] **Step 3: Create listener.py with the matcher**

Create `handsfree/listener.py`:

```python
import re

from handsfree import config


def _normalize(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


class WakePhraseMatcher:
    """Нечёткий матч фразы-активатора в строке распознавателя."""

    def __init__(self, phrase: str = config.WAKE_PHRASE):
        toks = phrase.lower().split()
        self._name = toks[0]
        self._verb_prefix = toks[1][:4]  # "запи" — 4 chars: «запись» and «запиши» share only «запи»

    def matches(self, text: str) -> bool:
        toks = _normalize(text)
        return self._name in toks and any(t.startswith(self._verb_prefix) for t in toks)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_listener.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add handsfree/listener.py tests/test_listener.py
git commit -m "feat: WakePhraseMatcher for wake-word detection"
```

---

### Task 7: SilenceEndpointer

**Files:**
- Modify: `handsfree/listener.py`
- Test: `tests/test_listener.py`

**Interfaces:**
- Produces: `listener.SilenceEndpointer(silence_ms=config.SILENCE_MS, max_capture_ms=config.MAX_CAPTURE_MS)` with:
  - `start(self, now: float) -> None` — marks capture start and last-speech at `now` (seconds, monotonic).
  - `update(self, now: float, has_speech: bool) -> None` — refreshes last-speech if `has_speech`.
  - `should_stop(self, now: float) -> bool` — True when silence since last speech ≥ `silence_ms`, or total capture ≥ `max_capture_ms`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_listener.py`:

```python
from handsfree.listener import SilenceEndpointer


def test_stops_after_silence_window():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=100.0)
    ep.update(now=100.5, has_speech=True)
    assert ep.should_stop(now=101.0) is False      # 0.5s silence
    assert ep.should_stop(now=102.5) is True       # 2.0s since last speech


def test_speech_resets_silence_timer():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=0.0)
    ep.update(now=1.9, has_speech=True)
    assert ep.should_stop(now=3.8) is False         # reset at 1.9, only 1.9s gap
    assert ep.should_stop(now=3.95) is True          # 2.05s gap


def test_max_capture_forces_stop():
    ep = SilenceEndpointer(silence_ms=2000, max_capture_ms=30000)
    ep.start(now=0.0)
    # constant speech, never silent — but cap hits at 30s
    ep.update(now=29.0, has_speech=True)
    assert ep.should_stop(now=30.0) is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_listener.py::test_stops_after_silence_window -v`
Expected: FAIL — `SilenceEndpointer` not defined.

- [ ] **Step 3: Add SilenceEndpointer to listener.py**

Append to `handsfree/listener.py`:

```python
class SilenceEndpointer:
    """Эндпоинтинг по тишине: стоп после N мс без речи или по жёсткому потолку."""

    def __init__(self, silence_ms: int = config.SILENCE_MS,
                 max_capture_ms: int = config.MAX_CAPTURE_MS):
        self._silence = silence_ms / 1000
        self._max = max_capture_ms / 1000
        self._start = 0.0
        self._last_speech = 0.0

    def start(self, now: float) -> None:
        self._start = now
        self._last_speech = now

    def update(self, now: float, has_speech: bool) -> None:
        if has_speech:
            self._last_speech = now

    def should_stop(self, now: float) -> bool:
        if now - self._start >= self._max:
            return True
        return now - self._last_speech >= self._silence
```

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_listener.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add handsfree/listener.py tests/test_listener.py
git commit -m "feat: SilenceEndpointer for 2s-silence endpointing"
```

---

### Task 8: AudioStream watchdog logic

**Files:**
- Modify: `handsfree/listener.py`
- Test: `tests/test_listener.py`

**Interfaces:**
- Produces (pure helpers, unit-tested):
  - `listener.needs_reopen(now: float, last_block_at: float, heartbeat_ms: int, errored: bool) -> bool` — True if `errored`, or if `(now - last_block_at) * 1000 >= heartbeat_ms`.
  - `listener.backoff_delays(base: float = 0.3, factor: float = 2.0, cap: float = 5.0)` — generator yielding `0.3, 0.6, 1.2, 2.4, 4.8, 5.0, 5.0, …`.
- Produces (hardware adapter, NOT unit-tested — manual acceptance):
  - `listener.AudioStream(device=None, blocksize=480)` with `.blocks()` iterator yielding `bytes` PCM blocks and a background watchdog that reopens the stream on the current default input device using `needs_reopen` + `backoff_delays`. `.close()` stops it.

**Rationale:** Plugging headphones switches the default input device; the open PortAudio stream goes silent or errors. The reopen decision is pure and tested; the sounddevice wiring is a thin adapter verified manually.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_listener.py`:

```python
from handsfree.listener import backoff_delays, needs_reopen


def test_needs_reopen_on_error():
    assert needs_reopen(now=10.0, last_block_at=10.0, heartbeat_ms=1500, errored=True) is True


def test_needs_reopen_on_silence_gap():
    assert needs_reopen(now=12.0, last_block_at=10.0, heartbeat_ms=1500, errored=False) is True
    assert needs_reopen(now=11.0, last_block_at=10.0, heartbeat_ms=1500, errored=False) is False


def test_backoff_delays_sequence():
    gen = backoff_delays(base=0.3, factor=2.0, cap=5.0)
    got = [round(next(gen), 4) for _ in range(6)]
    assert got == [0.3, 0.6, 1.2, 2.4, 4.8, 5.0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_listener.py::test_needs_reopen_on_error -v`
Expected: FAIL — `needs_reopen` not defined.

- [ ] **Step 3: Add the pure helpers to listener.py**

Append to `handsfree/listener.py`:

```python
def needs_reopen(now: float, last_block_at: float, heartbeat_ms: int,
                 errored: bool) -> bool:
    if errored:
        return True
    return (now - last_block_at) * 1000 >= heartbeat_ms


def backoff_delays(base: float = 0.3, factor: float = 2.0, cap: float = 5.0):
    delay = base
    while True:
        yield delay
        delay = min(delay * factor, cap)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_listener.py -v`
Expected: PASS.

- [ ] **Step 5: Add the AudioStream adapter (no unit test)**

Append to `handsfree/listener.py`. This is the hardware edge; it is covered by the manual acceptance checklist in Task 10, not unit tests:

```python
import queue
import threading
import time

import sounddevice as sd


class AudioStream:
    """Резидентный 16k mono int16 поток с watchdog-переоткрытием при смене устройства."""

    def __init__(self, blocksize: int = 480, heartbeat_ms: int = config.HEARTBEAT_MS):
        self._blocksize = blocksize
        self._heartbeat_ms = heartbeat_ms
        self._q: queue.Queue[bytes] = queue.Queue()
        self._last_block_at = time.monotonic()
        self._errored = False
        self._stop = threading.Event()
        self._stream: sd.RawInputStream | None = None
        self._watchdog = threading.Thread(target=self._supervise, daemon=True)

    def _callback(self, indata, frames, time_info, status):
        if status:
            self._errored = True
        self._last_block_at = time.monotonic()
        self._q.put(bytes(indata))

    def _open(self) -> None:
        self._errored = False
        self._stream = sd.RawInputStream(
            samplerate=16000, channels=1, dtype="int16",
            blocksize=self._blocksize, device=None, callback=self._callback,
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
```

(Move `import queue`, `import threading`, `import time`, `import sounddevice as sd` to the top of the module with the other imports to satisfy ruff; shown inline here for locality.)

- [ ] **Step 6: Commit**

```bash
git add handsfree/listener.py tests/test_listener.py
git commit -m "feat: AudioStream with device hot-swap watchdog"
```

---

### Task 9: VoiceListener state machine

**Files:**
- Modify: `handsfree/listener.py`
- Test: `tests/test_listener.py`

**Interfaces:**
- Consumes: `WakePhraseMatcher`, `SilenceEndpointer`, the `busy` lock, `transcribe_and_paste`-style callback.
- Produces: `listener.VoiceListener(recognizer, matcher, endpointer, fb, busy, on_capture, clock=time.monotonic)` with:
  - `recognizer` — adapter with `accept(pcm: bytes) -> str` (current best text) and `reset() -> None`.
  - `on_capture(pcm: bytes) -> None` — callback that denoises + transcribes + pastes (built in Task 10 from `audio.write_wav`/`audio.filter_wav` + `dictate.transcribe_and_paste`). VoiceListener does not transcribe itself.
  - `feed(self, pcm: bytes) -> None` — drive one block through the state machine.
  - `abort(self) -> None` — cancel an in-progress capture (device change): `fb.error()`, release `busy`, reset, back to `listening`.
  - `.state` — `"listening"` or `"capturing"`.

**State machine:**
- `listening`: if `busy.locked()` → ignore block (auto-pause). Else `text = recognizer.accept(pcm)`; if `matcher.matches(text)` and `busy.acquire(blocking=False)` → `fb.start()`, `recognizer.reset()`, clear buffer, `endpointer.start(now)`, go `capturing`.
- `capturing`: append pcm; `text = recognizer.accept(pcm)`; `has_speech = bool(text)`; `endpointer.update(now, has_speech)`. If `endpointer.should_stop(now)` → `fb.stop()`, `on_capture(joined_pcm)`, release `busy`, `recognizer.reset()`, go `listening`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_listener.py`:

```python
import threading

from handsfree.listener import SilenceEndpointer, VoiceListener, WakePhraseMatcher


class FakeRecognizer:
    """Возвращает заранее заданные строки по очереди; пустая = тишина."""
    def __init__(self, texts):
        self._texts = list(texts)
        self.resets = 0
    def accept(self, pcm):
        return self._texts.pop(0) if self._texts else ""
    def reset(self):
        self.resets += 1


class FakeFb:
    def __init__(self):
        self.events = []
    def start(self):
        self.events.append("start")
    def stop(self):
        self.events.append("stop")
    def insert(self):
        self.events.append("insert")
    def error(self):
        self.events.append("error")


def _clock_from(values):
    it = iter(values)
    return lambda: next(it)


def test_activates_on_wake_phrase_and_captures_until_silence():
    rec = FakeRecognizer(["саня запись", "привет мир", "", ""])
    fb = FakeFb()
    captured = []
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(silence_ms=2000, max_capture_ms=30000),
        fb=fb,
        busy=threading.Lock(),
        on_capture=lambda pcm: captured.append(pcm),
        clock=_clock_from([0.0, 0.0, 0.5, 2.6]),
    )
    vl.feed(b"a")   # wake → capturing, fb.start
    assert vl.state == "capturing"
    assert "start" in fb.events
    assert rec.resets == 1
    vl.feed(b"b")   # speech "привет мир" at t=0.5
    vl.feed(b"c")   # silence at... still <2s
    vl.feed(b"d")   # silence at 2.6 → stop
    assert vl.state == "listening"
    assert "stop" in fb.events
    assert captured == [b"bcd"]   # buffer excludes wake block, includes post-wake blocks


def test_wake_block_not_in_capture_buffer():
    rec = FakeRecognizer(["саня запись", "", ""])
    fb = FakeFb()
    captured = []
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(silence_ms=2000, max_capture_ms=30000),
        fb=fb,
        busy=threading.Lock(),
        on_capture=lambda pcm: captured.append(pcm),
        clock=_clock_from([0.0, 0.0, 2.5]),
    )
    vl.feed(b"WAKE")   # activator block — must NOT be in buffer
    vl.feed(b"x")
    vl.feed(b"y")      # silence → stop at 2.5
    assert captured == [b"xy"]


def test_ignored_while_busy():
    busy = threading.Lock()
    busy.acquire()
    rec = FakeRecognizer(["саня запись"])
    fb = FakeFb()
    vl = VoiceListener(
        recognizer=rec,
        matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(),
        fb=fb,
        busy=busy,
        on_capture=lambda pcm: None,
        clock=lambda: 0.0,
    )
    vl.feed(b"a")
    assert vl.state == "listening"
    assert fb.events == []


def test_abort_releases_and_errors():
    busy = threading.Lock()
    rec = FakeRecognizer(["саня запись", ""])
    fb = FakeFb()
    vl = VoiceListener(
        recognizer=rec, matcher=WakePhraseMatcher(),
        endpointer=SilenceEndpointer(), fb=fb, busy=busy,
        on_capture=lambda pcm: None, clock=_clock_from([0.0, 0.0]),
    )
    vl.feed(b"a")             # → capturing, busy held
    assert vl.state == "capturing"
    vl.abort()
    assert vl.state == "listening"
    assert "error" in fb.events
    assert busy.acquire(blocking=False) is True   # released
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_listener.py::test_activates_on_wake_phrase_and_captures_until_silence -v`
Expected: FAIL — `VoiceListener` not defined.

- [ ] **Step 3: Add VoiceListener to listener.py**

Append to `handsfree/listener.py`:

```python
class VoiceListener:
    """Always-on автомат: listening → capturing → listening."""

    def __init__(self, recognizer, matcher, endpointer, fb, busy,
                 on_capture, clock=time.monotonic):
        self._rec = recognizer
        self._matcher = matcher
        self._ep = endpointer
        self._fb = fb
        self._busy = busy
        self._on_capture = on_capture
        self._clock = clock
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
            return
        # capturing
        self._buffer.append(pcm)
        text = self._rec.accept(pcm)
        now = self._clock()
        self._ep.update(now, has_speech=bool(text))
        if self._ep.should_stop(now):
            self._fb.stop()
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
            self._buffer = []
            self._busy.release()
            self._rec.reset()
            self.state = "listening"
```

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_listener.py -v`
Expected: PASS (all listener tests).

- [ ] **Step 5: Commit**

```bash
git add handsfree/listener.py tests/test_listener.py
git commit -m "feat: VoiceListener wake-word state machine"
```

---

### Task 10: Wire voice contour into the daemon + setup

**Files:**
- Modify: `handsfree/dictate.py` (`main`, `_check_prerequisites`)
- Create: `handsfree/recognizer.py` (Vosk adapter — hardware edge)
- Modify: `setup.sh`, `requirements.txt`
- Test: `tests/test_dictate.py`

**Interfaces:**
- Consumes: `AudioStream`, `VoiceListener`, `WakePhraseMatcher`, `SilenceEndpointer`, `audio.write_wav`, `audio.filter_wav`, `transcribe_and_paste`, the module-level `dictate.busy` lock (Task 3).
- Produces:
  - `recognizer.VoskRecognizer(model_path)` with `accept(pcm) -> str` and `reset()` (adapter over `vosk.KaldiRecognizer`; not unit-tested).
  - `dictate.main` starts an `AudioStream` + `VoiceListener` background loop alongside the SIGUSR1 hotkey loop, sharing `dictate.busy`. Voice failures degrade gracefully (logged), hotkey keeps working.
  - `dictate._check_prerequisites()` additionally requires `config.VOSK_MODEL_PATH`.

- [ ] **Step 1: Write the failing test (prerequisites includes Vosk model)**

Add to `tests/test_dictate.py`:

```python
def test_prerequisites_requires_vosk_model(monkeypatch, capsys):
    monkeypatch.setattr(dictate.config.WHISPER_SERVER, "exists", lambda: True)
    monkeypatch.setattr(dictate.config.MODEL_PATH, "exists", lambda: True)
    monkeypatch.setattr(dictate.config.VOSK_MODEL_PATH, "exists", lambda: False)
    assert dictate._check_prerequisites() is False
    assert "Vosk" in capsys.readouterr().out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_dictate.py::test_prerequisites_requires_vosk_model -v`
Expected: FAIL — Vosk model not checked.

- [ ] **Step 3: Extend _check_prerequisites**

In `handsfree/dictate.py`, add to `_check_prerequisites()` before `return ok`:

```python
    if not config.VOSK_MODEL_PATH.exists():
        print(f"Нет Vosk-модели: {config.VOSK_MODEL_PATH}. Запусти setup.sh.")
        ok = False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_dictate.py -v`
Expected: PASS.

- [ ] **Step 5: Create the Vosk adapter**

Create `handsfree/recognizer.py` (hardware edge — covered by manual acceptance, not unit tests):

```python
import json

from vosk import KaldiRecognizer, Model


class VoskRecognizer:
    """Адаптер Vosk под интерфейс accept(pcm)->str / reset()."""

    def __init__(self, model_path: str, rate: int = 16000):
        self._model = Model(model_path)
        self._rate = rate
        self._rec = KaldiRecognizer(self._model, rate)

    def accept(self, pcm: bytes) -> str:
        if self._rec.AcceptWaveform(pcm):
            return json.loads(self._rec.Result()).get("text", "")
        return json.loads(self._rec.PartialResult()).get("partial", "")

    def reset(self):
        self._rec = KaldiRecognizer(self._model, self._rate)
```

- [ ] **Step 6: Wire the voice loop into main()**

In `handsfree/dictate.py`, add imports at the top:

```python
from handsfree import audio
from handsfree.listener import (
    AudioStream,
    SilenceEndpointer,
    VoiceListener,
    WakePhraseMatcher,
)
from handsfree.recognizer import VoskRecognizer
```

Replace the body of `main()` between the `Dictation(...)` construction and the SIGUSR1 setup so both contours share `busy`, and add the voice loop. The `Dictation` must be constructed with `busy=busy`:

```python
    d = Dictation(
        recorder=Recorder(),
        transcribe=lambda wav: _transcribe(wav, config.LANGUAGE),
        paste=_paste,
        fb=_feedback,
        busy=busy,
    )
```

where `busy = busy_lock` is the module-level `busy` from Task 3. Then start the voice contour (after the print, before the main wait loop):

```python
    def _on_capture(pcm: bytes) -> None:
        wav = audio.write_wav(pcm)
        filtered = audio.filter_wav(wav)
        transcribe_and_paste(
            filtered,
            lambda w: _transcribe(w, config.LANGUAGE),
            _paste,
            _feedback,
        )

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
        )

        def _voice_loop():
            for block in stream.blocks():
                voice.feed(block)

        threading.Thread(target=_voice_loop, daemon=True).start()
    except Exception as e:  # noqa: BLE001 — голосовой контур не должен ронять демон
        print(f"Голосовая активация недоступна: {e}. Хоткей работает.")
```

In the `finally:` block, also close the stream:

```python
    finally:
        if stream is not None:
            stream.close()
        server.stop()
```

(Reference the module-level `busy` lock: at the top of `main()` add `busy = globals()["busy"]` is unnecessary — `busy` is module-level, just use it directly. Ensure `Dictation` and `VoiceListener` both receive the same `busy` object.)

- [ ] **Step 7: Run the full suite**

Run: `python3 -m pytest -v`
Expected: PASS (all unit tests across the project).

- [ ] **Step 8: Update setup.sh and requirements.txt**

Append to `requirements.txt`:

```
vosk==0.3.45
sounddevice==0.5.1
```

In `setup.sh`, after the model download block, add the Vosk model download:

```bash
echo "==> Загрузка Vosk-модели (small ru)"
if [ ! -d models/vosk-model-small-ru-0.22 ]; then
  curl -L -o /tmp/vosk-ru.zip https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip
  unzip -q /tmp/vosk-ru.zip -d models/
  rm /tmp/vosk-ru.zip
fi
```

- [ ] **Step 9: Lint**

Run: `.venv/bin/ruff check handsfree tests`
Expected: no errors (fix import ordering / move inline imports to module top as noted in Tasks 4 and 8).

- [ ] **Step 10: Commit**

```bash
git add handsfree/dictate.py handsfree/recognizer.py setup.sh requirements.txt tests/test_dictate.py
git commit -m "feat: wire always-on voice contour into the daemon"
```

- [ ] **Step 11: Manual acceptance (requires hardware + models)**

Run `bash setup.sh` then `bash run.sh` and verify:
1. Say «Саня, запись» → Tink → dictate → 2s silence → Pop → text pasted (Glass).
2. Activator then immediate silence → Basso, no paste.
3. Plug/unplug headphones while listening → contour reopens, activator works again.
4. Hotkey (Cmd+Shift+2) still works in parallel.
5. Hotkey + voice racing → one wins, no double paste.

---

## Self-Review Notes

- **Spec coverage:** wake phrase (T6), 2s silence (T7), always-on stream + device hot-swap (T8), state machine + auto-pause + activator-not-in-text + abort (T9), wiring + prerequisites + graceful degradation + setup (T10), shared tail + busy lock (T3), denoise filter for voice path (T4), config (T5), engine improvements turbo/`-fa`/temperature (T1, T2), language stays `auto` (Global Constraints). All spec sections map to a task.
- **Manual-only edges:** `AudioStream` sounddevice wiring (T8), `VoskRecognizer` (T10), real whisper HTTP, real ffmpeg filter — covered by the Task 10 acceptance checklist, by design (ports/adapters boundary).
- **Type consistency:** recognizer adapter exposes `accept(pcm)->str` / `reset()` used identically by `VoiceListener` (T9) and `VoskRecognizer` (T10); `busy` is one shared `threading.Lock` across `Dictation` (T3) and `VoiceListener` (T9/T10); `on_capture(pcm: bytes)` matches the `_on_capture` built in T10.
