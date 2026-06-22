from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

WHISPER_CLI = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-cli"
MODEL_PATH = ROOT / "models" / "ggml-large-v3-turbo.bin"

WHISPER_SERVER = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-server"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8181

LANGUAGE = "auto"
MIC_DEVICE = ":0"
