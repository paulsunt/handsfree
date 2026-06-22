# Спецификация: вставка текста в терминал

**Дата:** 2026-06-21  
**Статус:** утверждён

## Проблема

`pyperclip + Cmd+V` не работает в терминалах (iTerm2, Terminal.app) — терминалы обрабатывают инжектированные keyboard events иначе чем браузеры и GUI-приложения.

## Решение

Роутинг в `injector.paste_text` по имени активного приложения:

```
paste_text(text)
    ├─ AppKit NSWorkspace → frontmost app name
    ├─ если терминал → pynput.Controller.type(text) со strip \n/\r
    └─ иначе → clipboard + Cmd+V (текущее поведение)
```

## Изменения

### `handsfree/injector.py`

- Добавить `from AppKit import NSWorkspace`
- `_TERMINAL_APPS = {"iTerm2", "Terminal"}` — список терминалов
- `_focused_app() -> str` — возвращает имя frontmost app
- `_type_text(text: str) -> None` — `Controller().type(text)` с strip `\n\r`
- `paste_text(text, paste=_cmd_v, _get_app=_focused_app)` — принимает `_get_app` для тестируемости

### `tests/test_injector.py`

- Существующие тесты: добавить `_get_app=lambda: "Arc"` (явно тестируем clipboard-путь)
- Новый тест: `test_paste_text_types_in_terminal` — `_get_app=lambda: "iTerm2"`, fake_type
- Новый тест: `test_terminal_strips_newlines` — проверяем что `\n` убирается

## Безопасность

- `\n` и `\r` заменяются на пробел → предотвращает случайное выполнение команд
- Нет новых разрешений — Accessibility уже выдан
- AppKit используется read-only (`frontmostApplication` — только чтение)

## Зависимости

AppKit доступен через системный pyobjc, уже в venv. `requirements.txt` не меняется.
