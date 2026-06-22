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
