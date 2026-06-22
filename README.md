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
Нажми **Cmnd+Shift+2** — начнётся запись (звук Tink). Говори. Нажми **Cmnd+Shift+2** ещё
раз — запись остановится (Pop), текст распознается и вставится в активное поле
(Glass). Пустая речь — звук ошибки (Basso).

## Тесты
```bash
python3 -m pytest -v
```
