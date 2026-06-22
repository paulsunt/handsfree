import json


class VoskRecognizer:
    """Адаптер Vosk под интерфейс accept(pcm)->str / reset()."""

    def __init__(self, model_path: str, rate: int = 16000):
        from vosk import KaldiRecognizer, Model, SetLogLevel  # lazy: vosk may not be installed

        SetLogLevel(-1)
        self._KaldiRecognizer = KaldiRecognizer
        self._model = Model(model_path)
        self._rate = rate
        self._rec = KaldiRecognizer(self._model, rate)

    def accept(self, pcm: bytes) -> str:
        if self._rec.AcceptWaveform(pcm):
            return json.loads(self._rec.Result()).get("text", "")
        return json.loads(self._rec.PartialResult()).get("partial", "")

    def reset(self):
        self._rec = self._KaldiRecognizer(self._model, self._rate)
