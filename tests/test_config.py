from handsfree import config


def test_config_has_expected_constants():
    assert config.LANGUAGE == "auto"
    assert config.MIC_DEVICE == ":0"
    assert config.HOTKEY == "<ctrl>+<shift>+r"
    assert config.WHISPER_CLI.name == "whisper-cli"
    assert config.MODEL_PATH.name == "ggml-large-v3.bin"
