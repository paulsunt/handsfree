import os
import subprocess
import tempfile
from pathlib import Path

from handsfree import config


def build_ffmpeg_cmd(device: str, out_path: str) -> list[str]:
    return [
        "ffmpeg", "-y",
        "-f", "avfoundation",
        "-i", device,
        "-ar", "16000",
        "-ac", "1",
        "-af", "highpass=f=100,afftdn=nf=-20",
        out_path,
    ]


class Recorder:
    """Запись микрофона в WAV через ffmpeg avfoundation."""

    def __init__(self, device: str = config.MIC_DEVICE):
        self.device = device
        self._proc: subprocess.Popen | None = None
        self._out_path: str | None = None

    def start(self) -> None:
        fd, self._out_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        self._proc = subprocess.Popen(
            build_ffmpeg_cmd(self.device, self._out_path),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self) -> str:
        if self._proc is None or self._out_path is None:
            raise RuntimeError("Recorder.stop() вызван без start()")
        self._proc.communicate(input=b"q")
        path = self._out_path
        self._proc = None
        self._out_path = None
        return _trim_tail(path)


def _trim_tail(path: str, ms: int = 250) -> str:
    """Обрезает последние N ms записи — убирает клик клавиши хоткея."""
    fd, out_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    subprocess.run(
        ["ffmpeg", "-y", "-i", path,
         "-af", f"areverse,atrim=start={ms/1000:.3f},areverse",
         out_path],
        capture_output=True,
    )
    Path(path).unlink()
    return out_path
