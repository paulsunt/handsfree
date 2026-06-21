# Спецификация: `handsfree-agent` — голосовая надиктовка (ru/uk/en)

**Дата:** 2026-06-21
**Статус:** утверждён дизайн, готов к планированию реализации

## Цель

Удобная надиктовка голосом в любое активное текстовое поле (Telegram, браузер,
любой чат) на macOS. Пользователь жмёт глобальный хоткей, говорит по-русски или
по-украински, жмёт ещё раз — распознанный текст автоматически вставляется туда,
где сейчас курсор.

Вторичная цель (фундамент, не реализуется сейчас): ядро транскрипции должно быть
переиспользуемым Python-модулем, чтобы будущий агент-репетитор английского
импортировал его напрямую. Модель large-v3 мультиязычная и хорошо знает
английский, поэтому того же движка хватит и для этого сценария.

## Окружение (проверено)

- macOS 26.5, Apple Silicon (arm64) — whisper.cpp собирается с Metal.
- `ffmpeg`, `cmake`, `make`, `git`, `brew`, `python3` (miniconda 3.12), `node` — есть.
- Микрофон виден через avfoundation как устройство `[0] MacBook Pro Microphone`.
- `sox` нет (не нужен), Hammerspoon нет (не нужен).
- whisper.cpp ещё не склонирован.

## Решения, зафиксированные при брейнсторминге

| Вопрос | Решение |
|--------|---------|
| Где появляется текст | Глобальный хоткей → вставка в активное поле |
| Языки | Автоопределение (`-l auto`), ru/uk/en |
| Модель | `large-v3` (бесплатна, MIT, мультиязычная) |
| Управляющий слой | Чистый Python (pynput + ffmpeg + whisper-cli) |
| Триггер | Toggle: нажал — старт записи, нажал снова — стоп и распознавание |
| Хоткей | **Option+Q** (`<alt>+q` в терминах pynput), задаётся в конфиге |
| Обратная связь | Звуковые сигналы (старт / стоп / вставка / ошибка) + лог |

## Архитектура

Три изолированных слоя плюс конфиг. Каждый слой имеет одну ответственность и
понятный интерфейс; слои тестируются независимо.

```
handsfree-agent/
├── vendor/whisper.cpp/         # склонированный репозиторий, собран с Metal
├── models/ggml-large-v3.bin    # модель (~3 GB, качается setup.sh)
├── handsfree/
│   ├── engine.py       # transcribe(wav_path, language="auto") -> str
│   ├── recorder.py     # Recorder.start() / Recorder.stop() -> wav_path
│   ├── injector.py     # paste_text(text): буфер + Cmd+V, восстановление буфера
│   ├── feedback.py     # звуковые сигналы (start/stop/insert/error)
│   ├── dictate.py      # демон: хоткей-toggle оркеструет recorder→engine→injector
│   └── config.py       # хоткей, путь к модели, язык, путь к whisper-cli
├── tests/
│   ├── samples/        # короткие WAV ru/uk/en с известными словами
│   ├── test_engine.py
│   └── test_recorder.py
├── setup.sh            # клонирует+собирает whisper.cpp, качает модель, ставит зависимости, чеклист прав
├── run.sh              # запускает демон надиктовки
└── requirements.txt    # pynput, pyperclip
```

**Принцип изоляции:** `engine.py` ничего не знает про хоткеи и микрофон — только
аудио→текст. Будущий агент-репетитор импортирует `engine.transcribe` без
дублирования.

## Интерфейсы слоёв

### `engine.py`
- `transcribe(wav_path: str, language: str = "auto") -> str`
- Внутри: вызывает `whisper-cli -m <model> -l <language> -nt -f <wav_path>`,
  забирает текст из stdout, обрезает пробелы.
- Зависит от: собранного `whisper-cli`, файла модели.
- Возвращает пустую строку, если речи не распознано.

### `recorder.py`
- `Recorder.start()` — запускает `ffmpeg -f avfoundation -i ":0" -ar 16000 -ac 1 <tmp>.wav`.
- `Recorder.stop() -> str` — корректно завершает ffmpeg, возвращает путь к WAV (16 kHz, mono).
- Зависит от: `ffmpeg`, разрешения Microphone.

### `injector.py`
- `paste_text(text: str)` — сохраняет текущий буфер обмена, кладёт `text`,
  эмулирует Cmd+V через pynput, восстанавливает прежний буфер.
- Выбор «буфер + Cmd+V» вместо посимвольной печати: надёжнее для кириллицы и мгновенно.
- Зависит от: `pyperclip`, `pynput`, разрешения Accessibility.

### `feedback.py`
- `start()`, `stop()`, `insert()`, `error()` — короткие системные звуки
  (через `afplay` системных .aiff или `osascript beep`).

### `dictate.py`
- Слушает глобальный хоткей Option+Q (pynput `GlobalHotKeys`), реализует
  конечный автомат: `IDLE → RECORDING → TRANSCRIBING → IDLE`.
- При старте проверяет наличие модели, бинаря whisper-cli и прав; при отсутствии
  печатает понятную инструкцию.

### `config.py`
- Константы: `HOTKEY = "<alt>+q"`, `MODEL_PATH`, `WHISPER_CLI_PATH`,
  `LANGUAGE = "auto"`, `MIC_DEVICE = ":0"`.

## Поток данных (toggle)

```
IDLE
  └─[Option+Q]→ feedback.start() → recorder.start() → RECORDING
RECORDING
  └─[Option+Q]→ feedback.stop() → wav = recorder.stop()
              → TRANSCRIBING → text = engine.transcribe(wav, "auto")
              → injector.paste_text(text) → feedback.insert() → IDLE
```

## Обработка ошибок

- Пустая речь / whisper вернул пусто → текст не вставляем, `feedback.error()`.
- `whisper-cli` упал (ненулевой код) → лог + системное уведомление, буфер не трогаем, `feedback.error()`.
- Нет прав Microphone/Accessibility/Input Monitoring → демон при старте печатает,
  что включить в System Settings, и завершается.
- Повторное нажатие хоткея во время `TRANSCRIBING` игнорируется (защита от гонки).
- Временные WAV удаляются после распознавания.

## Разрешения macOS (разовая настройка)

Процессу (терминал/Python) выдать в System Settings → Privacy & Security:
- **Microphone** — для ffmpeg avfoundation.
- **Accessibility** — для Cmd+V (эмуляция клавиш).
- **Input Monitoring** — для глобального хоткея.

`setup.sh` выводит чеклист с этими пунктами.

## Тестирование

- **`test_engine.py`** — на бандл-сэмплах ru/uk/en проверяет, что `transcribe`
  возвращает непустой текст с опорными словами.
- **`test_recorder.py`** — проверяет, что на выходе валидный WAV 16 kHz mono
  ожидаемой длительности.
- **`dictate.py`** — ручной smoke-чеклист: хоткей → надиктовка в реальный чат →
  текст вставился; проверка звуковых сигналов и пустой речи.

## Зависимости и стоимость

- whisper.cpp — MIT; модель large-v3 — свободная. Всё бесплатно.
- Python: `pynput`, `pyperclip`.
- Диск: ~3 GB модель + сборка whisper.cpp.

## Вне области (YAGNI сейчас)

- Агент-репетитор английского (только закладываем переиспользуемый `engine.py`).
- Streaming/частичное распознавание в реальном времени.
- Menu-bar UI, автозапуск через launchd, ручной оверрайд языка.
