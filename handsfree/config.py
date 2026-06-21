from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WHISPER_CLI = ROOT / "vendor" / "whisper.cpp" / "build" / "bin" / "whisper-cli"
MODEL_PATH = ROOT / "models" / "ggml-large-v3.bin"

LANGUAGE = "auto"
MIC_DEVICE = ":0"
HOTKEY = "<ctrl>+<shift>+r"
