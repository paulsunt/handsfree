from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

WHISPER_CLI = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-cli"
MODEL_PATH = ROOT / "models" / "ggml-large-v3-turbo.bin"

WHISPER_SERVER = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-server"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8181

LANGUAGE = "auto"
MIC_DEVICE = ":0"

# --- голосовая активация ---
VOSK_MODEL_PATH = ROOT / "models" / "vosk-model-small-ru-0.22"
WAKE_PHRASE = "саня запись"
INITIAL_SILENCE_MS = 5000
SILENCE_MS = 2000
MAX_CAPTURE_MS = 30000
HEARTBEAT_MS = 1500
