# Vox Configuration Reference

All configuration is done via environment variables, typically sourced from `vox.env`.

## Backend

| Variable | Default | Description |
|---|---|---|
| `VOX_API_URL` | — | Chat completions endpoint URL |
| `VOX_API_TOKEN` | — | Bearer token or API key |
| `VOX_MODEL` | `openclaw:main` | Model identifier |
| `VOX_SESSION_ID` | `vox-user` | Session ID for conversation memory (OpenClaw) |
| `OPENCLAW_URL` | alias for VOX_API_URL | Backward compat |
| `OPENCLAW_TOKEN` | alias for VOX_API_TOKEN | Backward compat |

## Wake word

| Variable | Default | Description |
|---|---|---|
| `PORCUPINE_KEY` | — | Picovoice access key. If set, uses Porcupine. |
| `PORCUPINE_PPN` | — | Path to custom `.ppn` wake word file. If unset, uses built-in "Jarvis". |

Without `PORCUPINE_KEY`, Vox falls back to openwakeword (open source, less accurate).

## Transcription

| Variable | Default | Description |
|---|---|---|
| `VOX_WHISPER_URL` | `http://127.0.0.1:8083/inference` | Whisper-compatible STT endpoint |

Compatible with: whisper.cpp server, OpenAI Whisper API (`https://api.openai.com/v1/audio/transcriptions`).

## TTS

| Variable | Default | Description |
|---|---|---|
| `ELEVENLABS_API_KEY` | — | ElevenLabs API key. If unset, no TTS (text only). |
| `ELEVENLABS_VOICE_ID` | `2UMI2FME0FFUFMlUoRER` | ElevenLabs voice ID |

## Audio

| Variable | Default | Description |
|---|---|---|
| `PULSE_SOURCE` | `default` | PulseAudio/PipeWire source name. Run `pactl list sources short` to list available. |

## Behaviour

| Variable | Default | Description |
|---|---|---|
| `QUIET` | `0` | Set `1` to suppress the live level meter |
| `FOLLOW_UP` | `1` | Set `0` to always require wake word between exchanges |
| `METRICS_FILE` | `/tmp/vox-metrics.jsonl` | Path to metrics log. Set empty to disable. |
