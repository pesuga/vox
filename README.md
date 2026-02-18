# Vox 🎙️

**Local-first voice assistant for Linux desktops.**  
Say your wake word, speak naturally, get a spoken response — powered by any OpenAI-compatible AI backend.

No cloud mic. No always-on data stream to big tech. Your voice stays local.

---

## How it works

```
Mic → Wake word (Porcupine/openwakeword) → Record
    → Whisper STT (local GPU) → OpenClaw / OpenAI / Ollama
    → ElevenLabs TTS → Speakers
```

Only the *text* of your request leaves your machine. Audio never does.

---

## Quick start

**Requirements:** Python 3.10+, `ffmpeg`, a working microphone, PipeWire or PulseAudio.

```bash
# 1. Clone
git clone https://github.com/pesuga/vox.git
cd vox

# 2. Install dependencies
bash setup.sh

# 3. Configure
cp vox.env.example vox.env
nano vox.env   # fill in your API URL + token

# 4. Run
source vox.env
venv/bin/python3 vox.py
```

Say your wake word (default: "Hey Jarvis" — or "Hey Claw" with a custom model).  
Wait for the 🔴 prompt, then speak your command.

---

## Configuration

All config lives in `vox.env`. See [`docs/configuration.md`](docs/configuration.md) for full reference.

| Variable | Required | Description |
|---|---|---|
| `VOX_API_URL` | ✅ | Chat completions endpoint |
| `VOX_API_TOKEN` | ✅ | Bearer token or API key |
| `VOX_MODEL` | ✅ | Model name (e.g. `openclaw:main`, `gpt-4o`) |
| `PORCUPINE_KEY` | Recommended | Free key at picovoice.ai for reliable wake word |
| `PORCUPINE_PPN` | Optional | Custom `.ppn` wake word file |
| `VOX_WHISPER_URL` | ✅ | Whisper-compatible transcription endpoint |
| `ELEVENLABS_API_KEY` | Optional | ElevenLabs for high-quality TTS |
| `QUIET` | Optional | `1` to suppress level meter |

---

## Wake word

Vox supports two wake word engines:

**Porcupine (recommended)** — accurate, fast, supports custom wake words.  
1. Get a free access key at [picovoice.ai](https://picovoice.ai)
2. Optionally train a custom wake word (e.g. "Hey Claw") at console.picovoice.ai
3. Set `PORCUPINE_KEY` and optionally `PORCUPINE_PPN` in `vox.env`

**openwakeword (fallback)** — fully open source, no account needed.  
Built-in phrases: "Hey Jarvis", "Alexa", "Hey Mycroft", "Hey Marvin"  
Less accurate but zero signup required.

See [`docs/wake-words.md`](docs/wake-words.md) for details.

---

## Backend compatibility

Vox works with any OpenAI-compatible chat completions API:

| Backend | VOX_API_URL | Notes |
|---|---|---|
| **OpenClaw** | `https://your-host.ts.net/v1/chat/completions` | Full memory + tools |
| **OpenAI** | `https://api.openai.com/v1/chat/completions` | GPT-4o, etc. |
| **Ollama** | `http://localhost:11434/v1/chat/completions` | Local models |
| **LM Studio** | `http://localhost:1234/v1/chat/completions` | Local models |

---

## Features

- 🔁 **Follow-up mode** — if the AI asks a question, keep listening without wake word
- 📡 **Streaming TTS** — speaks sentence-by-sentence as the response generates
- 📊 **Metrics** — logs latency per stage to `vox-metrics.jsonl`
- 🎛️ **Adaptive noise floor** — calibrates silence threshold on startup
- 🔇 **Trivial phrase filter** — ignores short accidental triggers
- ♻️ **Auto-restart** — recovers from audio/network failures automatically

---

## OpenClaw skill

If you use OpenClaw, there's an agent skill to install and manage Vox automatically:

```
# In your OpenClaw chat:
Install Vox on my machine
```

See [`skills/vox-install/SKILL.md`](skills/vox-install/SKILL.md).

---

## License

MIT — see [LICENSE](LICENSE).  
Built by [Pesu](https://github.com/pesuga) & Claw 🐾
