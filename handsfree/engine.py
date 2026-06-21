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
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()
