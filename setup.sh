#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "==> Создание виртуального окружения"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

echo "==> Установка Python-зависимостей"
.venv/bin/pip install -r requirements.txt

echo "==> Клонирование whisper.cpp"
if [ ! -d vendor/whisper.cpp ]; then
  git clone https://github.com/ggml-org/whisper.cpp vendor/whisper.cpp
fi

echo "==> Сборка whisper.cpp с Metal"
cmake -S vendor/whisper.cpp -B vendor/whisper.cpp/build -DGGML_METAL=ON
cmake --build vendor/whisper.cpp/build -j --config Release

echo "==> Загрузка модели large-v3-turbo"
mkdir -p models
if [ ! -f models/ggml-large-v3-turbo.bin ]; then
  bash vendor/whisper.cpp/models/download-ggml-model.sh large-v3-turbo
  mv vendor/whisper.cpp/models/ggml-large-v3-turbo.bin models/ggml-large-v3-turbo.bin
fi

echo "==> Загрузка Vosk-модели (small ru)"
if [ ! -d models/vosk-model-small-ru-0.22 ]; then
  curl -L -o /tmp/vosk-ru.zip https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip
  unzip -q /tmp/vosk-ru.zip -d models/
  rm /tmp/vosk-ru.zip
fi

echo "==> Готово."
echo
echo "ВАЖНО: выдай разрешения в System Settings → Privacy & Security:"
echo "  • Microphone        — твоему терминалу (для записи через ffmpeg)"
echo "  • Accessibility     — твоему терминалу (для Cmd+V)"
echo "  • Input Monitoring  — твоему терминалу (для глобального хоткея)"
