---
name: vox-install
description: Install, configure, and manage Vox — a local-first voice assistant for Linux. Use this skill when asked to install Vox, set up voice input, configure wake words, or troubleshoot the Vox voice interface.
---

# Vox Install Skill

This skill installs and configures Vox on a Linux machine. Vox is a local-first voice assistant that connects to any OpenAI-compatible AI backend.

## Before you start

Collect the following from the user:
- Target machine hostname or IP (SSH must be available, or run locally)
- Backend API URL (OpenClaw URL, OpenAI, Ollama, etc.)
- Backend API token
- Porcupine access key (optional but recommended) — get free at picovoice.ai

## Installation steps

### 1. Check requirements

```bash
# On target machine:
python3 --version    # need 3.10+
ffmpeg -version      # need ffmpeg
pactl info           # need PulseAudio or PipeWire
```

If Python < 3.10: install via deadsnakes PPA.  
If ffmpeg missing: `sudo apt install ffmpeg`

### 2. Clone or copy Vox

```bash
git clone https://github.com/pesuga/vox.git ~/vox
cd ~/vox
```

Or copy from an existing installation:
```bash
rsync -a /path/to/vox/ user@target:~/vox/
```

### 3. Run setup

```bash
cd ~/vox
bash setup.sh
```

### 4. Configure

```bash
cp vox.env.example vox.env
```

Edit `vox.env` with the values collected above. Minimum required:
- `VOX_API_URL`
- `VOX_API_TOKEN`
- `VOX_WHISPER_URL`

### 5. Test run

```bash
cd ~/vox
source vox.env
venv/bin/python3 vox.py --check    # verify imports
venv/bin/python3 vox.py            # run it
```

On startup, Vox will:
1. Show mic test (avg RMS > 0 = working)
2. Print the active wake word engine (Porcupine or openwakeword)
3. Wait for wake word

### 6. Optional: systemd service (auto-start on login)

Create `~/.config/systemd/user/vox.service`:

```ini
[Unit]
Description=Vox Voice Assistant
After=graphical-session.target

[Service]
Type=simple
EnvironmentFile=%h/vox/vox.env
ExecStart=%h/vox/venv/bin/python3 %h/vox/vox.py --quiet
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

Enable:
```bash
systemctl --user enable vox
systemctl --user start vox
```

## Troubleshooting

See `docs/troubleshooting.md` in the Vox directory, or ask the user to paste the error output.

Common issues:
- **RMS = 0**: Run from desktop session, not SSH
- **Wake word never fires**: Check Porcupine key, try different phrase
- **Timeout errors**: Check Tailscale / network to backend
- **ffplay not found**: `sudo apt install ffmpeg`

## Verification

Ask the user to:
1. Say the wake word
2. Ask a simple question: "What time is it?"
3. Confirm they hear a spoken response

If all three work, Vox is installed successfully.
