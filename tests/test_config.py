from handsfree import config


def test_config_has_expected_constants():
    assert config.LANGUAGE == "auto"
    assert config.MIC_DEVICE == ":0"
    assert config.WHISPER_CLI.name == "whisper-cli"
    assert config.MODEL_PATH.suffix == ".bin"


def test_server_constants_present():
    from handsfree import config
    assert config.WHISPER_SERVER.name == "whisper-server"
    assert config.SERVER_HOST == "127.0.0.1"
    assert config.SERVER_PORT == 8181


def test_model_is_large_v3_turbo():
    assert config.MODEL_PATH.name == "ggml-large-v3-turbo.bin"


def test_voice_constants_present():
    assert config.VOSK_MODEL_PATH.name == "vosk-model-small-ru-0.22"
    assert config.WAKE_PHRASE == "саня запись"
    assert config.SILENCE_MS == 2000
    assert config.MAX_CAPTURE_MS == 30000
    assert config.HEARTBEAT_MS == 1500
