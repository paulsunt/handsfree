# Resident-Engine Handsfree — Design Spec

**Date:** 2026-06-21
**Status:** Approved (design), pending implementation plan

## Problem

The dictation daemon spawns `whisper-cli` as a fresh subprocess on every hotkey
press. This reloads the entire model (currently 1.5 GB `ggml-medium.bin`) into
memory for each transcription. Most of the perceived ~2 s after-stop latency is
model load, not inference. The reload cost also forces a trade-off: the more
accurate `large-v3` model is avoided because reloading 3 GB per call would be too
slow.

## Goals

Three priorities, which align:

1. **Speed / latency** — minimize the delay between releasing the hotkey and the
   text appearing.
2. **ru/uk accuracy** — better recognition of Russian and Ukrainian.
3. **Modern stack (2026)** — adopt current approaches (resident HTTP engine,
   evaluate Parakeet).

## Non-goals

- Real-time / streaming transcription. The UX is toggle-record → stop →
  transcribe; request/response is sufficient and simpler.
- Native macOS `SpeechAnalyzer` engine. Most modern, but requires a Swift helper,
  ties to macOS 26, and ru/uk quality is unverified. Parked for a future spec.
- Auto-stop on silence (VAD). Out of scope for this change.

## Chosen approach

Make a **resident `whisper-server`** holding `ggml-large-v3.bin` in RAM the
backbone of the engine. `engine.transcribe()` becomes an HTTP client. The model
is loaded once at daemon startup and stays resident, so per-call cost drops to
inference only — and `large-v3` becomes affordable, improving ru/uk accuracy.

Keep the engine behind a single `transcribe(wav_path, language) -> str` contract
so a different engine can be swapped in one place. Run a **Parakeet TDT v3**
benchmark to decide whether Parakeet replaces Whisper long-term.

Rejected alternatives:

- **Parakeet immediately** — most modern model, but ru/uk word-error-rate vs
  `whisper-large-v3` is unverified for the user's voice. Benchmark first.
- **whisper-server only, no benchmark** — safe, but leaves the biggest 2026
  speed/accuracy lever (Parakeet) unexplored.

## Architecture

```
Automator → SIGUSR1 → daemon (state machine)
                         │  owns ↓
                         │   WhisperServer (resident, large-v3 in RAM)   ← NEW
                         ├─ Recorder (ffmpeg record → wave-based trim)    ← trim simplified
                         ├─ engine.transcribe() = HTTP POST /inference    ← was subprocess
                         ├─ injector (unchanged)
                         └─ feedback (unchanged)
```

## Components

### `config.py`

- `MODEL_PATH` → `models/ggml-large-v3.bin` (already present on disk).
- Add `WHISPER_SERVER` — path to `vendor/whisper.cpp/build/bin/whisper-server`.
- Add `SERVER_HOST = "127.0.0.1"`.
- Add `SERVER_PORT = 8181` (avoids common 8080 clashes).
- Add `ENGINE = "whisper"` — single switch for engine selection.

### `engine.py` — HTTP client (replaces subprocess)

- `transcribe(wav_path, language) -> str`:
  - POST multipart to `http://{SERVER_HOST}:{SERVER_PORT}/inference`.
  - Form fields: `file` (the WAV bytes), `language`, `response_format=text`,
    `temperature=0`.
  - On HTTP 200: return `response.text.strip()`.
  - On non-200 or connection error: return `""` (feeds the existing error-sound
    path — no behavioral change for the caller).
- New dependency: `requests` (clean multipart upload). Added to
  `requirements.txt`.

### `server.py` — lifecycle (NEW)

A `WhisperServer` class owned by the daemon:

- `build_server_cmd() -> list[str]` — pure, testable function mirroring
  `recorder.build_ffmpeg_cmd`. Produces:
  `whisper-server -m <large-v3> --host 127.0.0.1 --port 8181 -l auto -nt`.
- `start()` — `subprocess.Popen` the server, then poll `GET /` until it responds
  (timeout ~30 s, to cover the 3 GB model load) before returning. Raises/returns
  failure if it never comes up.
- `stop()` — terminate the server process. Called from a `finally` / `atexit`
  hook so no orphaned server survives the daemon.

### `dictate.py`

- `main()` starts the `WhisperServer` before entering the SIGUSR1 loop and stops
  it on exit (alongside the existing `_check_prerequisites`).
- If the server fails to start within the timeout, print a clear message and
  exit non-zero (consistent with the existing prerequisite checks).
- State machine unchanged; the `transcribing` state now performs the HTTP
  round-trip instead of a subprocess call.

### `recorder.py` — drop the second ffmpeg pass

- Replace the `areverse,atrim,areverse` ffmpeg subprocess (`_trim_tail`) with a
  stdlib `wave`-based trim: open the recorded WAV, drop the last 250 ms of
  frames, rewrite. Same result, one fewer process spawn, no external dependency.
- The tail trim itself stays — the trailing click is real keyboard noise from the
  shortcut; only its implementation changes.

## Parakeet benchmark (exploratory)

Not shipped into the daemon path. Used to decide whether to later flip
`ENGINE = "parakeet"`.

- `scripts/benchmark.py` — runs a small set of recorded ru/uk/en sample WAVs
  through both:
  - (a) the running `whisper-server` (via `engine.transcribe`), and
  - (b) `parakeet-cli` with `ggml-parakeet-tdt-0.6b-v3.bin`,

  printing **wall-time + transcript** side by side for the user to judge speed
  and accuracy.
- `setup.sh` gains an optional step to download the Parakeet model
  (`ggml-parakeet-tdt-0.6b-v3.bin`).
- Outcome: if Parakeet wins on speed without losing ru/uk accuracy, a future
  change flips `ENGINE` and adds a `parakeet`-backed `transcribe()` behind the
  same contract — a one-file swap.

## Error handling

- Server fails to come up within timeout → daemon prints a clear message and
  exits non-zero (like the existing prerequisite checks).
- Server dies mid-session → `transcribe()` connection error → returns `""` →
  error sound; daemon does not crash.

## Testing

- `engine`: monkeypatch `requests.post` → assert text parsing on 200 and `""` on
  error/non-200 (replaces the current subprocess mock).
- `server`: unit-test `build_server_cmd()` (no real spawn).
- `recorder`: test the `wave`-based trim drops the expected number of frames.
- Existing `dictate` / `injector` / `feedback` tests remain green.

## Expected outcome

- After-stop latency drops to inference-only — the model never reloads.
- Accuracy improves by moving from `medium` to `large-v3`, paid for by the
  removed reload cost.
- Parakeet remains one benchmark away from becoming the production engine, behind
  an unchanged caller contract.
