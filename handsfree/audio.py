import os
import subprocess
import tempfile
import wave
from pathlib import Path


AUDIO_FILTER = "highpass=f=100,afftdn=nf=-20"


def write_wav(pcm: bytes, *, rate: int = 16000) -> str:
    """Writes int16 mono PCM to a temp .wav, returns the path."""
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return path


def build_filter_cmd(in_path: str, out_path: str) -> list[str]:
    """Builds ffmpeg command to apply AUDIO_FILTER to a WAV."""
    return ["ffmpeg", "-y", "-i", in_path, "-af", AUDIO_FILTER, out_path]


def filter_wav(in_path: str) -> str:
    """Runs WAV through denoise filter. On ffmpeg failure, returns in_path unchanged."""
    fd, out_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    result = subprocess.run(build_filter_cmd(in_path, out_path), capture_output=True)
    if result.returncode != 0:
        Path(out_path).unlink(missing_ok=True)
        return in_path
    return out_path
