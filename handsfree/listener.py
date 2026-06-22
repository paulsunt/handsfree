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
