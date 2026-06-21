# Resident-Engine Speed Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut dictation after-stop latency from ~3 s to ≤1 s by keeping the Whisper model resident in a `whisper-server` instead of reloading it on every hotkey press.

**Architecture:** A long-lived `whisper-server` process (owned by the daemon) holds `ggml-medium.bin` in RAM. `engine.transcribe()` becomes an HTTP POST to that server's `/inference` endpoint instead of spawning `whisper-cli`. A new `server.py` module manages the server's lifecycle (start with health-poll, stop on exit).

**Tech Stack:** Python 3 (stdlib `subprocess`, `signal`, `threading`), `requests` for HTTP, whisper.cpp `whisper-server` binary (already built in `vendor/whisper.cpp/build/bin/`), pytest.

## Global Constraints

- Stay on the **medium** model (`models/ggml-medium.bin`) — `large-v3` is slower and accuracy is not a goal.
- `engine.transcribe(wav_path, language="auto") -> str` contract is unchanged for callers; on any failure it returns `""` (feeds the existing error-sound path).
- Server binds to `127.0.0.1:8181` (localhost only).
- Run tests with `.venv/bin/python -m pytest`.
- Follow the existing dependency-injection style (see `Dictation` in `dictate.py`) for anything that needs testing.
- macOS / zsh environment.

---

### Task 1: Server config constants

**Files:**
- Modify: `handsfree/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `config.WHISPER_SERVER` (Path), `config.SERVER_HOST` (str), `config.SERVER_PORT` (int). `config.MODEL_PATH` already points at `ggml-medium.bin`. `config.LANGUAGE` already `"auto"`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_config.py`:

```python
def test_server_constants_present():
    from handsfree import config
    assert config.WHISPER_SERVER.name == "whisper-server"
    assert config.SERVER_HOST == "127.0.0.1"
    assert config.SERVER_PORT == 8181
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_config.py::test_server_constants_present -v`
Expected: FAIL with `AttributeError: module 'handsfree.config' has no attribute 'WHISPER_SERVER'`

- [ ] **Step 3: Add the constants**

In `handsfree/config.py`, after the `WHISPER_CLI` / `MODEL_PATH` lines, add:

```python
WHISPER_SERVER = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-server"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8181
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_config.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add handsfree/config.py tests/test_config.py
git commit -m "feat: add resident whisper-server config constants"
```

---

### Task 2: HTTP transcription engine

**Files:**
- Modify: `requirements.txt`
- Rewrite: `handsfree/engine.py`
- Modify: `tests/test_engine.py`

**Interfaces:**
- Consumes: `config.SERVER_HOST`, `config.SERVER_PORT` (Task 1).
- Produces: `engine.transcribe(wav_path: str, language: str = "auto") -> str` (HTTP-backed); `engine._inference_url() -> str`.

- [ ] **Step 1: Add the dependency**

Append to `requirements.txt`:

```
requests==2.32.3
```

Install into the venv:

```bash
.venv/bin/pip install requests==2.32.3
```

- [ ] **Step 2: Write the failing unit tests**

Replace the entire contents of `tests/test_engine.py` with:

```python
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from handsfree import config, engine

SAMPLES = Path(__file__).parent / "samples"


def _server_up() -> bool:
    try:
        requests.get(f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/", timeout=1)
        return True
    except requests.RequestException:
        return False


requires_server = pytest.mark.skipif(
    not _server_up(), reason="whisper-server not running"
)


# --- unit tests (no server needed) ---

def test_transcribe_returns_stripped_text_on_200(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"RIFFDATA")
    resp = MagicMock(status_code=200, text="  привет мир \n")
    with patch("handsfree.engine.requests.post", return_value=resp):
        assert engine.transcribe(str(wav)) == "привет мир"


def test_transcribe_returns_empty_on_non_200(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    resp = MagicMock(status_code=500, text="boom")
    with patch("handsfree.engine.requests.post", return_value=resp):
        assert engine.transcribe(str(wav)) == ""


def test_transcribe_returns_empty_on_connection_error(tmp_path):
    wav = tmp_path / "x.wav"
    wav.write_bytes(b"x")
    with patch("handsfree.engine.requests.post", side_effect=requests.ConnectionError):
        assert engine.transcribe(str(wav)) == ""


# --- integration tests (skipped unless a server is running) ---

@requires_server
def test_transcribe_russian_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "ru.wav")).lower()
    assert "привет" in text
    assert "погода" in text


@requires_server
def test_transcribe_english_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "en.wav")).lower()
    assert "weather" in text
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_engine.py -v`
Expected: the three unit tests FAIL (current `engine.transcribe` spawns `whisper-cli`, so `requests.post` is never called and `engine.requests` does not exist → `AttributeError`). Integration tests SKIP.

- [ ] **Step 4: Rewrite the engine**

Replace the entire contents of `handsfree/engine.py` with:

```python
import requests

from handsfree import config


def _inference_url() -> str:
    return f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/inference"


def transcribe(wav_path: str, language: str = "auto") -> str:
    """Распознаёт WAV (16 kHz mono) в текст через резидентный whisper-server."""
    try:
        with open(wav_path, "rb") as f:
            resp = requests.post(
                _inference_url(),
                files={"file": f},
                data={
                    "language": language,
                    "response_format": "text",
                    "temperature": "0",
                },
                timeout=30,
            )
    except requests.RequestException:
        return ""
    if resp.status_code != 200:
        return ""
    return resp.text.strip()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_engine.py -v`
Expected: three unit tests PASS, two integration tests SKIP.

- [ ] **Step 6: Commit**

```bash
git add requirements.txt handsfree/engine.py tests/test_engine.py
git commit -m "feat: transcribe via resident whisper-server over HTTP"
```

---

### Task 3: Server lifecycle module

**Files:**
- Create: `handsfree/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `config.WHISPER_SERVER`, `config.MODEL_PATH`, `config.SERVER_HOST`, `config.SERVER_PORT`, `config.LANGUAGE` (Task 1).
- Produces: `server.build_server_cmd() -> list[str]`; `server.WhisperServer` with `start(timeout: float = 15.0) -> None` (raises `RuntimeError` if the server never answers) and `stop() -> None`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_server.py`:

```python
from handsfree import config, server


def test_build_server_cmd_has_model_host_port():
    cmd = server.build_server_cmd()
    assert "whisper-server" in cmd[0]
    assert cmd[cmd.index("-m") + 1].endswith("ggml-medium.bin")
    assert cmd[cmd.index("--host") + 1] == config.SERVER_HOST
    assert cmd[cmd.index("--port") + 1] == str(config.SERVER_PORT)
    assert "-nt" in cmd
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_server.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'handsfree.server'`

- [ ] **Step 3: Write the module**

Create `handsfree/server.py`:

```python
import subprocess
import time

import requests

from handsfree import config


def build_server_cmd() -> list[str]:
    return [
        str(config.WHISPER_SERVER),
        "-m", str(config.MODEL_PATH),
        "--host", config.SERVER_HOST,
        "--port", str(config.SERVER_PORT),
        "-l", config.LANGUAGE,
        "-nt",
    ]


def _health_url() -> str:
    return f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/"


class WhisperServer:
    """Резидентный whisper-server: модель грузится один раз и живёт в RAM."""

    def __init__(self):
        self._proc: subprocess.Popen | None = None

    def start(self, timeout: float = 15.0) -> None:
        self._proc = subprocess.Popen(
            build_server_cmd(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                requests.get(_health_url(), timeout=1)
                return
            except requests.RequestException:
                time.sleep(0.3)
        self.stop()
        raise RuntimeError(f"whisper-server не ответил за {timeout:.0f}s")

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_server.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add handsfree/server.py tests/test_server.py
git commit -m "feat: add resident whisper-server lifecycle module"
```

---

### Task 4: Wire the server into the daemon

**Files:**
- Modify: `handsfree/dictate.py`
- Test: `tests/test_dictate.py`

**Interfaces:**
- Consumes: `server.WhisperServer` (Task 3), `config.WHISPER_SERVER`, `config.MODEL_PATH` (Task 1).
- Produces: `dictate.main(make_server=WhisperServer)` — checks prerequisites, starts the server (exit 1 on failure), runs the SIGUSR1 loop, stops the server in `finally`. `_check_prerequisites()` now checks `WHISPER_SERVER` instead of `WHISPER_CLI`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_dictate.py`:

```python
import pytest

from handsfree import dictate


class _FakeServerFail:
    def start(self, *a, **k):
        raise RuntimeError("boom")

    def stop(self):
        pass


def test_main_exits_when_server_fails_to_start(monkeypatch):
    monkeypatch.setattr(dictate, "_check_prerequisites", lambda: True)
    with pytest.raises(SystemExit) as exc:
        dictate.main(make_server=lambda: _FakeServerFail())
    assert exc.value.code == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_dictate.py::test_main_exits_when_server_fails_to_start -v`
Expected: FAIL — `main()` does not yet accept `make_server` (`TypeError`), or it spawns the real server.

- [ ] **Step 3: Update the daemon**

In `handsfree/dictate.py`:

Add the import near the other `handsfree` imports:

```python
from handsfree.server import WhisperServer
```

Replace `_check_prerequisites` to check the server binary:

```python
def _check_prerequisites() -> bool:
    ok = True
    if not config.WHISPER_SERVER.exists():
        print(f"Нет whisper-server: {config.WHISPER_SERVER}. Запусти setup.sh.")
        ok = False
    if not config.MODEL_PATH.exists():
        print(f"Нет модели: {config.MODEL_PATH}. Запусти setup.sh.")
        ok = False
    return ok
```

Replace `main` with:

```python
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
```

- [ ] **Step 4: Run the full suite to verify it passes**

Run: `.venv/bin/python -m pytest -v`
Expected: all tests PASS (engine integration tests SKIP because no server is running in the test process).

- [ ] **Step 5: Commit**

```bash
git add handsfree/dictate.py tests/test_dictate.py
git commit -m "feat: daemon starts and owns the resident whisper-server"
```

---

### Task 5: Align setup.sh with the medium model

**Files:**
- Modify: `setup.sh`

**Interfaces:**
- Consumes: nothing.
- Produces: a `setup.sh` that downloads `ggml-medium.bin` (matching `config.MODEL_PATH`) instead of `large-v3`.

- [ ] **Step 1: Update the model download block**

In `setup.sh`, replace the `large-v3` download block (the `echo "==> Загрузка модели large-v3"` section) with:

```bash
echo "==> Загрузка модели medium"
mkdir -p models
if [ ! -f models/ggml-medium.bin ]; then
  bash vendor/whisper.cpp/models/download-ggml-model.sh medium
  mv vendor/whisper.cpp/models/ggml-medium.bin models/ggml-medium.bin
fi
```

- [ ] **Step 2: Verify the script parses**

Run: `bash -n setup.sh`
Expected: no output (syntax OK). Do **not** run the full `setup.sh` — the model and build already exist locally.

- [ ] **Step 3: Commit**

```bash
git add setup.sh
git commit -m "build: download medium model in setup to match config"
```

---

### Task 6: End-to-end verification

**Files:** none (manual verification).

- [ ] **Step 1: Confirm the full suite is green**

Run: `.venv/bin/python -m pytest -v`
Expected: all PASS, engine integration tests SKIP.

- [ ] **Step 2: Verify integration tests pass against a live server**

Start the server manually, run the suite, then stop it:

```bash
vendor/whisper.cpp/build/bin/whisper-server -m models/ggml-medium.bin --host 127.0.0.1 --port 8181 -l auto -nt >/tmp/wserver.log 2>&1 &
SRV=$!
sleep 5
.venv/bin/python -m pytest tests/test_engine.py -v
kill $SRV
```
Expected: the two integration tests now PASS (`привет`/`погода`, `weather`) instead of SKIP.

- [ ] **Step 3: Measure end-to-end latency**

Run the daemon, trigger it via the Automator Quick Action (or `kill -USR1 <pid>` twice with speech in between), and confirm the after-stop delay is ≤1 s:

```bash
bash run.sh
```
Expected: first run loads the model once (~visible startup pause), then each dictation inserts text in ≈0.7 s. Confirm the start/stop/insert sounds still fire and text lands in the focused app.

- [ ] **Step 4: Final commit (if any cleanup was needed)**

```bash
git add -A
git commit -m "chore: resident-engine speed fix verified end-to-end"
```
