import wave

from handsfree import audio


def test_audio_filter_constant():
    assert audio.AUDIO_FILTER == "highpass=f=100,afftdn=nf=-20"


def test_build_filter_cmd_applies_filter():
    cmd = audio.build_filter_cmd("/tmp/in.wav", "/tmp/out.wav")
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-af") + 1] == audio.AUDIO_FILTER
    assert cmd[-1] == "/tmp/out.wav"


def test_write_wav_roundtrip():
    pcm = b"\x00\x01" * 1600  # 100 ms of int16 @16k
    path = audio.write_wav(pcm)
    with wave.open(path, "rb") as w:
        assert w.getframerate() == 16000
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.readframes(w.getnframes()) == pcm
