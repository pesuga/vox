# Troubleshooting

## Mic test shows avg RMS: 0

**Cause:** ffmpeg can't connect to PulseAudio/PipeWire.  
**Fix:** Make sure you're running Vox from a desktop session (not SSH). PipeWire is session-scoped.

```bash
# Check PipeWire is running
pactl info

# List available sources
pactl list sources short

# Set a specific source
export PULSE_SOURCE=alsa_input.usb-...
```

## Wake word never triggers

1. Check the live level meter — if RMS is 0, it's a mic issue (see above)
2. With Porcupine: try a different built-in phrase (`jarvis`, `alexa`)
3. With openwakeword: say the phrase slowly and clearly 5+ times
4. Lower sensitivity: edit `WAKE_THRESHOLD` in vox.py (default 0.3 for openwakeword)

## OpenClaw unreachable / timeout

```
ERROR: OpenClaw unreachable: Read timed out.
```

- Check Tailscale is connected: `tailscale status`
- Verify OpenClaw is running on the target machine
- Vox retries once automatically — persistent failures mean a network issue

## Double-command / speech captured twice

Restart Vox. This is fixed in recent versions (shared ffmpeg stream).

## ffplay not found (TTS silent)

```bash
sudo apt install ffmpeg
```

## ElevenLabs TTS errors

- Check your API key is valid and has credits
- Voice ID must exist on your account

## Whisper returns empty transcript

- Check whisper.cpp is running: `curl http://127.0.0.1:8083/health`
- Test manually: `curl -X POST http://127.0.0.1:8083/inference -F file=@test.wav`
- If using a different Whisper endpoint, verify it accepts `multipart/form-data`

## Porcupine: Invalid argument

Your `.ppn` file may be for the wrong platform/architecture. Re-download for **Linux x86_64** from console.picovoice.ai.
