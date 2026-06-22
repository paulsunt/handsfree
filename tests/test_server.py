from handsfree import config, server


def test_build_server_cmd_has_model_host_port():
    cmd = server.build_server_cmd()
    assert "whisper-server" in cmd[0]
    assert cmd[cmd.index("-m") + 1].endswith(config.MODEL_PATH.name)
    assert cmd[cmd.index("--host") + 1] == config.SERVER_HOST
    assert cmd[cmd.index("--port") + 1] == str(config.SERVER_PORT)
    assert "-nt" in cmd
