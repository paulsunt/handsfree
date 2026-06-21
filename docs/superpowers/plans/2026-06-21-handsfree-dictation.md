# Handsfree Dictation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Глобальный хоткей Option+Q записывает речь (ru/uk/en) и вставляет распознанный текст whisper.cpp в активное поле на macOS.

**Architecture:** Три изолированных Python-слоя поверх собранного whisper.cpp: `engine` (аудио→текст через whisper-cli), `recorder` (микрофон→WAV через ffmpeg), `injector` (буфер+Cmd+V). `dictate` связывает их конечным автоматом toggle по хоткею. `engine` не знает про хоткеи/микрофон и переиспользуется будущим агентом-репетитором.

**Tech Stack:** whisper.cpp (Metal, large-v3), Python 3.12, pynput, pyperclip, ffmpeg, macOS системные звуки (afplay).

## Global Constraints

- Платформа: macOS arm64 (Apple Silicon), сборка whisper.cpp с `-DGGML_METAL=ON`.
- Модель: `large-v3` (`ggml-large-v3.bin`), язык распознавания: `auto`.
- Хоткей: **Option+Q** = pynput `<alt>+q`.
- Вставка текста: буфер обмена + эмуляция Cmd+V (НЕ посимвольная печать), с сохранением и восстановлением прежнего буфера.
- Обратная связь: системные звуки на события start / stop / insert / error.
- Python-зависимости только: `pynput`, `pyperclip`. Всё ПО бесплатно (whisper.cpp — MIT, модель свободная).
- Git: коммитить под `paulsunt` / `paulsunt@users.noreply.github.com`.
- Пути по умолчанию (из config): whisper-cli = `vendor/whisper.cpp/build/bin/whisper-cli`, модель = `models/ggml-large-v3.bin`, микрофон = `:0`.

---

## File Structure

```
handsfree-agent/
├── vendor/whisper.cpp/         # склонирован и собран (Task 1)
├── models/ggml-large-v3.bin    # модель (Task 1)
├── handsfree/
│   ├── __init__.py
│   ├── config.py               # Task 2
│   ├── engine.py               # Task 3
│   ├── recorder.py             # Task 4
│   ├── injector.py             # Task 5
│   ├── feedback.py             # Task 6
│   └── dictate.py              # Task 7
├── tests/
│   ├── samples/ru.wav, en.wav  # Task 3 (сгенерированы)
│   ├── test_engine.py          # Task 3
│   ├── test_recorder.py        # Task 4
│   ├── test_injector.py        # Task 5
│   ├── test_feedback.py        # Task 6
│   └── test_dictate.py         # Task 7
├── requirements.txt            # Task 1
├── .gitignore                  # Task 1
├── setup.sh                    # Task 1
└── run.sh                      # Task 8
```

---

## Task 1: Bootstrap whisper.cpp, модель и зависимости

**Files:**
- Create: `requirements.txt`, `.gitignore`, `setup.sh`, `handsfree/__init__.py`

**Interfaces:**
- Consumes: ничего.
- Produces: исполняемый `vendor/whisper.cpp/build/bin/whisper-cli`; файл `models/ggml-large-v3.bin`; установленные `pynput`, `pyperclip`, `pytest`.

- [ ] **Step 1: Создать `.gitignore`**

```gitignore
vendor/
models/
__pycache__/
*.pyc
.pytest_cache/
/tmp/
```

- [ ] **Step 2: Создать `requirements.txt`**

```
pynput==1.7.7
pyperclip==1.9.0
pytest==8.3.4
```

- [ ] **Step 3: Создать `handsfree/__init__.py`** (пустой файл-маркер пакета)

```python
```

- [ ] **Step 4: Создать `setup.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "==> Установка Python-зависимостей"
python3 -m pip install -r requirements.txt

echo "==> Клонирование whisper.cpp"
if [ ! -d vendor/whisper.cpp ]; then
  git clone https://github.com/ggml-org/whisper.cpp vendor/whisper.cpp
fi

echo "==> Сборка whisper.cpp с Metal"
cmake -S vendor/whisper.cpp -B vendor/whisper.cpp/build -DGGML_METAL=ON
cmake --build vendor/whisper.cpp/build -j --config Release

echo "==> Загрузка модели large-v3"
mkdir -p models
if [ ! -f models/ggml-large-v3.bin ]; then
  bash vendor/whisper.cpp/models/download-ggml.sh large-v3
  mv vendor/whisper.cpp/models/ggml-large-v3.bin models/ggml-large-v3.bin
fi

echo "==> Готово."
echo
echo "ВАЖНО: выдай разрешения в System Settings → Privacy & Security:"
echo "  • Microphone        — твоему терминалу (для записи через ffmpeg)"
echo "  • Accessibility     — твоему терминалу (для Cmd+V)"
echo "  • Input Monitoring  — твоему терминалу (для глобального хоткея)"
```

- [ ] **Step 5: Запустить setup.sh**

Run: `bash setup.sh`
Expected: завершается без ошибок; появляется `vendor/whisper.cpp/build/bin/whisper-cli` и `models/ggml-large-v3.bin` (~3 GB).

- [ ] **Step 6: Проверить, что whisper-cli работает на встроенном сэмпле**

Run:
```bash
vendor/whisper.cpp/build/bin/whisper-cli -m models/ggml-large-v3.bin -nt -np -l auto -f vendor/whisper.cpp/samples/jfk.wav
```
Expected: в stdout печатается текст про "ask not what your country can do for you".

- [ ] **Step 7: Commit**

```bash
git add .gitignore requirements.txt setup.sh handsfree/__init__.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "build: bootstrap whisper.cpp, model and deps"
```

---

## Task 2: Конфигурация путей и параметров

**Files:**
- Create: `handsfree/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: ничего.
- Produces: модуль `config` с константами `ROOT: Path`, `WHISPER_CLI: Path`, `MODEL_PATH: Path`, `LANGUAGE: str = "auto"`, `MIC_DEVICE: str = ":0"`, `HOTKEY: str = "<alt>+q"`.

- [ ] **Step 1: Написать падающий тест** — `tests/test_config.py`

```python
from handsfree import config


def test_config_has_expected_constants():
    assert config.LANGUAGE == "auto"
    assert config.MIC_DEVICE == ":0"
    assert config.HOTKEY == "<alt>+q"
    assert config.WHISPER_CLI.name == "whisper-cli"
    assert config.MODEL_PATH.name == "ggml-large-v3.bin"
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_config.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.config'`

- [ ] **Step 3: Написать `handsfree/config.py`**

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WHISPER_CLI = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-cli"
MODEL_PATH = ROOT / "models" / "ggml-large-v3.bin"

LANGUAGE = "auto"
MIC_DEVICE = ":0"
HOTKEY = "<alt>+q"
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_config.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add handsfree/config.py tests/test_config.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add config constants"
```

---

## Task 3: Ядро транскрипции `engine.transcribe`

**Files:**
- Create: `handsfree/engine.py`, `tests/samples/ru.wav`, `tests/samples/en.wav`
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: `config.WHISPER_CLI`, `config.MODEL_PATH`, `config.LANGUAGE`.
- Produces: `transcribe(wav_path: str, language: str = "auto") -> str` — текст без таймстампов, обрезанные пробелы; пустая строка, если речи нет.

- [ ] **Step 1: Сгенерировать аудио-сэмплы для тестов**

Run:
```bash
mkdir -p tests/samples
say -v Milena -o /tmp/ru.aiff "привет, как дела, сегодня хорошая погода"
ffmpeg -y -i /tmp/ru.aiff -ar 16000 -ac 1 tests/samples/ru.wav
say -v Daniel -o /tmp/en.aiff "hello how are you today the weather is very nice"
ffmpeg -y -i /tmp/en.aiff -ar 16000 -ac 1 tests/samples/en.wav
```
Expected: созданы `tests/samples/ru.wav` и `tests/samples/en.wav`.

- [ ] **Step 2: Написать падающий тест** — `tests/test_engine.py`

```python
from pathlib import Path

from handsfree import engine

SAMPLES = Path(__file__).parent / "samples"


def test_transcribe_russian_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "ru.wav")).lower()
    assert "привет" in text
    assert "погода" in text


def test_transcribe_english_returns_expected_words():
    text = engine.transcribe(str(SAMPLES / "en.wav")).lower()
    assert "weather" in text


def test_transcribe_returns_string():
    text = engine.transcribe(str(SAMPLES / "ru.wav"))
    assert isinstance(text, str)
```

- [ ] **Step 3: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_engine.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.engine'`

- [ ] **Step 4: Написать `handsfree/engine.py`**

```python
import subprocess

from handsfree import config


def transcribe(wav_path: str, language: str = "auto") -> str:
    """Распознаёт WAV-файл (16 kHz mono) в текст через whisper-cli."""
    result = subprocess.run(
        [
            str(config.WHISPER_CLI),
            "-m", str(config.MODEL_PATH),
            "-l", language,
            "-nt",   # без таймстампов
            "-np",   # без служебных принтов
            "-f", wav_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()
```

- [ ] **Step 5: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_engine.py -v`
Expected: PASS (все три теста)

- [ ] **Step 6: Commit**

```bash
git add handsfree/engine.py tests/test_engine.py tests/samples/ru.wav tests/samples/en.wav
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add whisper transcription engine"
```

---

## Task 4: Запись микрофона `recorder.Recorder`

**Files:**
- Create: `handsfree/recorder.py`
- Test: `tests/test_recorder.py`

**Interfaces:**
- Consumes: `config.MIC_DEVICE`.
- Produces: чистая функция `build_ffmpeg_cmd(device: str, out_path: str) -> list[str]`; класс `Recorder` с `start() -> None` и `stop() -> str` (возвращает путь к WAV 16 kHz mono).

- [ ] **Step 1: Написать падающий тест** — `tests/test_recorder.py`

```python
from handsfree import recorder


def test_build_ffmpeg_cmd_has_correct_audio_params():
    cmd = recorder.build_ffmpeg_cmd(":0", "/tmp/out.wav")
    assert "ffmpeg" in cmd[0]
    assert "avfoundation" in cmd
    assert ":0" in cmd
    # 16 kHz mono
    assert "16000" in cmd
    assert cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[-1] == "/tmp/out.wav"
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_recorder.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.recorder'`

- [ ] **Step 3: Написать `handsfree/recorder.py`**

```python
import subprocess
import tempfile

from handsfree import config


def build_ffmpeg_cmd(device: str, out_path: str) -> list[str]:
    return [
        "ffmpeg", "-y",
        "-f", "avfoundation",
        "-i", device,
        "-ar", "16000",
        "-ac", "1",
        out_path,
    ]


class Recorder:
    """Запись микрофона в WAV через ffmpeg avfoundation."""

    def __init__(self, device: str = config.MIC_DEVICE):
        self.device = device
        self._proc: subprocess.Popen | None = None
        self._out_path: str | None = None

    def start(self) -> None:
        fd, self._out_path = tempfile.mkstemp(suffix=".wav")
        import os
        os.close(fd)
        self._proc = subprocess.Popen(
            build_ffmpeg_cmd(self.device, self._out_path),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self) -> str:
        if self._proc is None or self._out_path is None:
            raise RuntimeError("Recorder.stop() вызван без start()")
        # 'q' заставляет ffmpeg корректно финализировать WAV
        self._proc.communicate(input=b"q")
        self._proc.wait()
        path = self._out_path
        self._proc = None
        self._out_path = None
        return path
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_recorder.py -v`
Expected: PASS

- [ ] **Step 5: Ручная проверка реальной записи** (требует разрешения Microphone)

Run:
```bash
python3 -c "
import time
from handsfree.recorder import Recorder
r = Recorder(); r.start(); time.sleep(2); p = r.stop()
import wave
w = wave.open(p); print('rate', w.getframerate(), 'ch', w.getnchannels(), 'frames', w.getnframes())
"
```
Expected: `rate 16000 ch 1 frames > 0`.

- [ ] **Step 6: Commit**

```bash
git add handsfree/recorder.py tests/test_recorder.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add microphone recorder"
```

---

## Task 5: Вставка текста `injector.paste_text`

**Files:**
- Create: `handsfree/injector.py`
- Test: `tests/test_injector.py`

**Interfaces:**
- Consumes: `pyperclip`, `pynput`.
- Produces: `paste_text(text: str, paste=<default Cmd+V>) -> None` — сохраняет буфер, кладёт `text`, выполняет `paste`, восстанавливает прежний буфер. Аргумент `paste` инъектируется для тестов.

- [ ] **Step 1: Написать падающий тест** — `tests/test_injector.py`

```python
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
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_injector.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.injector'`

- [ ] **Step 3: Написать `handsfree/injector.py`**

```python
import pyperclip
from pynput.keyboard import Controller, Key


def _cmd_v() -> None:
    kb = Controller()
    with kb.pressed(Key.cmd):
        kb.press("v")
        kb.release("v")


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
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_injector.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add handsfree/injector.py tests/test_injector.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add clipboard text injector"
```

---

## Task 6: Звуковая обратная связь `feedback`

**Files:**
- Create: `handsfree/feedback.py`
- Test: `tests/test_feedback.py`

**Interfaces:**
- Consumes: системные звуки `/System/Library/Sounds/*.aiff`, `afplay`.
- Produces: `SOUNDS: dict[str, Path]` для событий `start|stop|insert|error`; функции `start()`, `stop()`, `insert()`, `error()` проигрывают соответствующий звук.

- [ ] **Step 1: Написать падающий тест** — `tests/test_feedback.py`

```python
from handsfree import feedback


def test_all_events_map_to_existing_sound_files():
    for event in ("start", "stop", "insert", "error"):
        path = feedback.SOUNDS[event]
        assert path.exists(), f"нет звукового файла для {event}: {path}"


def test_events_have_distinct_sounds():
    paths = [feedback.SOUNDS[e] for e in ("start", "stop", "insert", "error")]
    assert len(set(paths)) == len(paths)
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_feedback.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.feedback'`

- [ ] **Step 3: Написать `handsfree/feedback.py`**

```python
import subprocess
from pathlib import Path

_SND = Path("/System/Library/Sounds")

SOUNDS = {
    "start": _SND / "Tink.aiff",
    "stop": _SND / "Pop.aiff",
    "insert": _SND / "Glass.aiff",
    "error": _SND / "Basso.aiff",
}


def _play(event: str) -> None:
    path = SOUNDS[event]
    subprocess.Popen(
        ["afplay", str(path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def start() -> None:
    _play("start")


def stop() -> None:
    _play("stop")


def insert() -> None:
    _play("insert")


def error() -> None:
    _play("error")
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_feedback.py -v`
Expected: PASS

- [ ] **Step 5: Ручная проверка звука**

Run: `python3 -c "from handsfree import feedback; feedback.start(); feedback.insert()"`
Expected: слышны два разных системных звука.

- [ ] **Step 6: Commit**

```bash
git add handsfree/feedback.py tests/test_feedback.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add sound feedback"
```

---

## Task 7: Демон надиктовки `dictate`

**Files:**
- Create: `handsfree/dictate.py`
- Test: `tests/test_dictate.py`

**Interfaces:**
- Consumes: `Recorder`, `engine.transcribe`, `injector.paste_text`, `feedback`, `config`.
- Produces: класс `Dictation(recorder, transcribe, paste, fb)` с методом `on_hotkey() -> None` и состояниями `"idle" | "recording" | "transcribing"`; функция `main()`, навешивающая pynput `GlobalHotKeys` на `config.HOTKEY`.

- [ ] **Step 1: Написать падающий тест** — `tests/test_dictate.py`

```python
from handsfree.dictate import Dictation


class FakeRecorder:
    def __init__(self):
        self.started = False
    def start(self):
        self.started = True
    def stop(self):
        self.started = False
        return "/tmp/fake.wav"


class FakeFeedback:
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


def make(transcribe_result="привет"):
    rec = FakeRecorder()
    fb = FakeFeedback()
    pasted = []
    d = Dictation(
        recorder=rec,
        transcribe=lambda wav: transcribe_result,
        paste=lambda text: pasted.append(text),
        fb=fb,
    )
    return d, rec, fb, pasted


def test_first_press_starts_recording():
    d, rec, fb, _ = make()
    d.on_hotkey()
    assert d.state == "recording"
    assert rec.started is True
    assert fb.events == ["start"]


def test_second_press_transcribes_and_pastes():
    d, rec, fb, pasted = make("привет мир")
    d.on_hotkey()  # старт
    d.on_hotkey()  # стоп + распознавание
    assert d.state == "idle"
    assert pasted == ["привет мир"]
    assert "insert" in fb.events


def test_empty_transcription_triggers_error_sound_and_no_paste():
    d, rec, fb, pasted = make("")
    d.on_hotkey()
    d.on_hotkey()
    assert pasted == []
    assert "error" in fb.events
    assert d.state == "idle"
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `python3 -m pytest tests/test_dictate.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'handsfree.dictate'`

- [ ] **Step 3: Написать `handsfree/dictate.py`**

```python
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
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `python3 -m pytest tests/test_dictate.py -v`
Expected: PASS (все три теста)

- [ ] **Step 5: Прогнать весь набор тестов**

Run: `python3 -m pytest -v`
Expected: все тесты PASS.

- [ ] **Step 6: Commit**

```bash
git add handsfree/dictate.py tests/test_dictate.py
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "feat: add dictation daemon with toggle state machine"
```

---

## Task 8: Скрипт запуска и README с правами

**Files:**
- Create: `run.sh`, `README.md`

**Interfaces:**
- Consumes: `handsfree.dictate.main`.
- Produces: исполняемый `run.sh`, документацию.

- [ ] **Step 1: Создать `run.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m handsfree.dictate
```

- [ ] **Step 2: Создать `README.md`**

```markdown
# handsfree-agent

Голосовая надиктовка (ru/uk/en) в активное поле через whisper.cpp.

## Установка
```bash
bash setup.sh
```

## Разрешения macOS (разово)
System Settings → Privacy & Security:
- **Microphone** — терминалу (запись через ffmpeg)
- **Accessibility** — терминалу (Cmd+V)
- **Input Monitoring** — терминалу (глобальный хоткей)

## Запуск
```bash
bash run.sh
```
Нажми **Option+Q** — начнётся запись (звук Tink). Говори. Нажми **Option+Q** ещё
раз — запись остановится (Pop), текст распознается и вставится в активное поле
(Glass). Пустая речь — звук ошибки (Basso).

## Тесты
```bash
python3 -m pytest -v
```
```

- [ ] **Step 3: Smoke-тест полного сценария** (ручной)

1. `bash run.sh`
2. Открой Telegram/браузер, поставь курсор в поле ввода.
3. Option+Q → скажи фразу по-русски → Option+Q.
4. Убедись: текст вставился, звуки start/stop/insert прозвучали.
5. Повтори по-украински и по-английски (проверка авто-языка).
6. Проверь пустую речь: Option+Q → тишина → Option+Q → звук error, текст не вставлен.

- [ ] **Step 4: Commit**

```bash
chmod +x run.sh setup.sh
git add run.sh README.md
git -c user.name='paulsunt' -c user.email='paulsunt@users.noreply.github.com' \
  commit -m "docs: add run script and README"
```

---

## Self-Review

**Spec coverage:**
- Глобальный хоткей → вставка в активное поле → Task 7 (dictate) + Task 5 (injector). ✓
- Автоопределение языка (auto) → Task 3 engine + config.LANGUAGE. ✓
- Модель large-v3 → Task 1 setup.sh + config.MODEL_PATH. ✓
- Чистый Python (pynput+ffmpeg+whisper-cli) → Tasks 3–7. ✓
- Toggle-триггер → Task 7 state machine. ✓
- Хоткей Option+Q → config.HOTKEY `<alt>+q` (Task 2), навешен в Task 7. ✓
- Звуковые сигналы start/stop/insert/error → Task 6, использованы в Task 7. ✓
- Вставка через буфер+Cmd+V с восстановлением → Task 5. ✓
- Обработка ошибок (пусто, гонка, отсутствие модели/бинаря) → Task 7. ✓
- Разрешения macOS → setup.sh (Task 1) + README (Task 8). ✓
- Тесты engine и recorder → Tasks 3, 4. ✓
- Переиспользуемое ядро engine → Task 3 (не зависит от хоткея/микрофона). ✓

**Placeholder scan:** плейсхолдеров нет; весь код приведён.

**Type consistency:** `transcribe(wav_path, language="auto") -> str`, `Recorder.start()/stop() -> str`, `paste_text(text, paste)`, `feedback.start/stop/insert/error`, `Dictation(recorder, transcribe, paste, fb).on_hotkey()` — имена согласованы между задачами и тестами.
