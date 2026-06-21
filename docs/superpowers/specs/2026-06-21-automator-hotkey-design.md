# Спецификация: замена pynput GlobalHotKeys на SIGUSR1 + Automator

**Дата:** 2026-06-21  
**Статус:** утверждён

## Проблема

pynput 1.7.7 + CGEventTap не работает на macOS 15 (Sequoia) — глобальный хоткей не перехватывается, даже при наличии разрешений Input Monitoring.

## Решение

Убрать pynput из цепочки хоткея. Вместо этого:

```
Automator Quick Action (macOS native)
   └─ shell: kill -USR1 $(cat /tmp/handsfree.pid)
         └─ Python: signal.SIGUSR1 → d.on_hotkey()
```

## Изменения в коде

### `handsfree/dictate.py`

- Удалить импорт и использование `pynput.keyboard.GlobalHotKeys`
- Добавить `signal.signal(SIGUSR1, handler)` — handler только ставит `threading.Event`
- Главный цикл: `while True: if event.wait(1.0): event.clear(); Thread(target=d.on_hotkey).start()`
- При старте писать PID в `/tmp/handsfree.pid`
- При выходе (Ctrl+C) удалять PID-файл

### `handsfree/config.py`

- Удалить `HOTKEY` константу

### `requirements.txt`

- `pynput` остаётся — используется в `injector.py` для Cmd+V

## Настройка Automator (разово)

1. Automator → New → **Quick Action**
2. "Workflow receives": `no input` / "in": `any application`
3. Добавить **Run Shell Script** (`/bin/zsh`):
   ```bash
   pid=$(cat /tmp/handsfree.pid 2>/dev/null)
   [ -n "$pid" ] && kill -USR1 "$pid"
   ```
4. Сохранить как **"Handsfree Toggle"**
5. System Settings → Keyboard → Shortcuts → Services → General → **Handsfree Toggle** → назначить хоткей (например `⌘⌥W`)
6. Тестировать **не из iTerm2** — из любого другого приложения (браузер, Telegram)

## Тестирование

- Запустить `bash run.sh`
- Переключиться в браузер / Telegram
- Нажать хоткей → должен прозвучать Tink (старт записи)
- Нажать снова → Pop + вставка текста

## Что остаётся неизменным

- `recorder.py`, `engine.py`, `injector.py`, `feedback.py` — без изменений
- `Dictation.on_hotkey()` — без изменений
- Все 12 тестов — без изменений
