import re

from handsfree import config


def _normalize(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


class WakePhraseMatcher:
    """Нечёткий матч фразы-активатора в строке распознавателя."""

    def __init__(self, phrase: str = config.WAKE_PHRASE):
        toks = phrase.lower().split()
        self._name = toks[0]
        self._verb_prefix = toks[1][:4]  # "запи"

    def matches(self, text: str) -> bool:
        toks = _normalize(text)
        return self._name in toks and any(t.startswith(self._verb_prefix) for t in toks)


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
