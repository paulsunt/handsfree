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
