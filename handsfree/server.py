import subprocess
import time

import requests

from handsfree import config


def build_server_cmd() -> list[str]:
    return [
        str(config.WHISPER_SERVER),
        "-m", str(config.MODEL_PATH),
        "--host", config.SERVER_HOST,
        "--port", str(config.SERVER_PORT),
        "-l", config.LANGUAGE,
        "-nt",
        "-fa",
    ]


def _health_url() -> str:
    return f"http://{config.SERVER_HOST}:{config.SERVER_PORT}/"


class WhisperServer:
    """Резидентный whisper-server: модель грузится один раз и живёт в RAM."""

    def __init__(self):
        self._proc: subprocess.Popen | None = None

    def start(self, timeout: float = 15.0) -> None:
        self._proc = subprocess.Popen(
            build_server_cmd(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError(
                    f"whisper-server завершился с кодом {self._proc.returncode} "
                    f"(возможно, порт {config.SERVER_PORT} занят)"
                )
            try:
                requests.get(_health_url(), timeout=1)
                return
            except requests.RequestException:
                time.sleep(0.3)
        self.stop()
        raise RuntimeError(f"whisper-server не ответил за {timeout:.0f}s")

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
            self._proc = None
