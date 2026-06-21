# Resident-Engine Handsfree — Design Spec

**Date:** 2026-06-21
**Status:** Approved (design), pending implementation plan

## Problem

The dictation daemon spawns `whisper-cli` as a fresh subprocess on every hotkey
press. Each call reloads the whole model and re-initializes the Metal context,
making the after-stop latency ~3 s. The user's only complaint is speed; the target
is **≤1 s** from releasing the hotkey to the text appearing.

## Measurements (medium model, 4 s clip)

| Step | Time |
|---|---|
| `whisper-cli` (model load + inference) | ~1.6 s |
| └ model load | ~0.47 s |
| └ encode (inference) | ~0.43 s |
| └ Metal init + process spawn | ~0.7 s |
| second ffmpeg pass (tail trim) | ~0.06 s |
| paste (Cmd+V + 0.15 s sleep) | ~0.15 s |

The cost is dominated by per-call model load + Metal init inside `whisper-cli`.

A resident `whisper-server` with the **same medium model** was measured at a
**stable ~0.52 s warm** for the same clip (3 consecutive runs: 0.52 / 0.52 /
0.52). With paste (~0.15 s), the full pipeline is ≈0.7 s — under the 1 s target,
on the same model.

## Goal

- **Speed only:** after-stop latency ≤1 s.

## Non-goals (explicitly dropped)

- **`large-v3` / accuracy.** `large-v3` is slower than `medium`; accuracy is not a
  current concern. Stay on `medium`.
- **Parakeet.** The resident `medium` server already meets the target. Parakeet's
  only win would be on inference (already ~0.43 s), it ships here as CLI-only
  (reloads per call → no benefit without a server), and the real model is not on
  disk. Not worth the complexity.
- **The second ffmpeg trim pass.** Measured at ~60 ms — negligible. Leave it
  as-is.
- Streaming / real-time transcription, VAD auto-stop, native macOS
  `SpeechAnalyzer`. Out of scope.

## Approach

Run a **resident `whisper-server`** holding `ggml-medium.bin` in RAM, started and
owned by the daemon. Change `engine.transcribe()` from a `whisper-cli` subprocess
to an HTTP POST against the server. The model loads once at startup and stays
resident, so per-call cost drops to inference only.

This is the single change that delivers the speed goal. Nothing else changes.

## Architecture

```
Automator → SIGUSR1 → daemon (state machine)
                         │  owns ↓
                         │   WhisperServer (resident, medium in RAM)   ← NEW
                         ├─ Recorder (unchanged)
                         ├─ engine.transcribe() = HTTP POST /inference  ← was subprocess
                         ├─ injector (unchanged)
                         └─ feedback (unchanged)
```

## Components

### `config.py`

- `MODEL_PATH` stays `models/ggml-medium.bin`.
- Add `WHISPER_SERVER` — path to
  `vendor/whisper.cpp/build/bin/whisper-server`.
- Add `SERVER_HOST = "127.0.0.1"`.
- Add `SERVER_PORT = 8181` (avoids common 8080 clashes).

### `engine.py` — HTTP client (replaces subprocess)

- `transcribe(wav_path, language) -> str`:
  - POST multipart to `http://{SERVER_HOST}:{SERVER_PORT}/inference`.
  - Form fields: `file` (the WAV bytes), `language`, `response_format=text`,
    `temperature=0`.
  - On HTTP 200: return `response.text.strip()`.
  - On non-200 or connection error: return `""` (feeds the existing error-sound
    path — caller behavior unchanged).
- New dependency: `requests` (clean multipart upload), added to
  `requirements.txt`.

### `server.py` — lifecycle (NEW)

A `WhisperServer` class owned by the daemon:

- `build_server_cmd() -> list[str]` — pure, testable function mirroring
  `recorder.build_ffmpeg_cmd`. Produces:
  `whisper-server -m <medium> --host 127.0.0.1 --port 8181 -l auto -nt`.
- `start()` — `subprocess.Popen` the server, then poll `GET /` until it responds
  (timeout ~15 s for the medium model load) before returning. Fails clearly if it
  never comes up.
- `stop()` — terminate the server process from a `finally` / `atexit` hook so no
  orphaned server survives the daemon.

### `dictate.py`

- `main()` starts the `WhisperServer` before entering the SIGUSR1 loop and stops
  it on exit (alongside the existing `_check_prerequisites`).
- If the server fails to start within the timeout, print a clear message and exit
  non-zero (consistent with the existing prerequisite checks).
- State machine unchanged; the `transcribing` state now performs the HTTP
  round-trip instead of a subprocess call.

### `recorder.py`, `injector.py`, `feedback.py`

Unchanged.

## Error handling

- Server fails to come up within timeout → daemon prints a clear message and exits
  non-zero (like the existing prerequisite checks).
- Server dies mid-session → `transcribe()` connection error → returns `""` →
  error sound; daemon does not crash.

## Testing

- `engine`: monkeypatch `requests.post` → assert text parsing on 200 and `""` on
  error/non-200 (replaces the current subprocess mock).
- `server`: unit-test `build_server_cmd()` (no real spawn).
- Existing `recorder` / `dictate` / `injector` / `feedback` tests remain green.

## Expected outcome

- After-stop latency drops from ~3 s to ≈0.7 s (measured: ~0.52 s transcription +
  ~0.15 s paste) — the model never reloads.
- Same `medium` model, same accuracy as today. Speed is the only thing that
  changes.
