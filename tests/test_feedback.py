from handsfree import feedback


def test_all_events_map_to_existing_sound_files():
    for event in ("start", "stop", "insert", "error"):
        path = feedback.SOUNDS[event]
        assert path.exists(), f"нет звукового файла для {event}: {path}"


def test_events_have_distinct_sounds():
    paths = [feedback.SOUNDS[e] for e in ("start", "stop", "insert", "error")]
    assert len(set(paths)) == len(paths)
