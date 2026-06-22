from handsfree import audio, recorder


def test_build_ffmpeg_cmd_has_correct_audio_params():
    cmd = recorder.build_ffmpeg_cmd(":0", "/tmp/out.wav")
    assert "ffmpeg" in cmd[0]
    assert "avfoundation" in cmd
    assert ":0" in cmd
    # 16 kHz mono
    assert "16000" in cmd
    assert cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[-1] == "/tmp/out.wav"


def test_capture_cmd_uses_shared_audio_filter():
    cmd = recorder.build_ffmpeg_cmd(":0", "/tmp/out.wav")
    assert audio.AUDIO_FILTER in cmd
