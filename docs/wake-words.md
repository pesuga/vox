# Wake Word Setup

Vox supports two wake word engines. Porcupine is strongly recommended.

---

## Porcupine (recommended)

[Picovoice Porcupine](https://picovoice.ai/platform/porcupine/) is an on-device wake word engine used by commercial products. Free tier covers personal use.

### Setup

1. Sign up at [console.picovoice.ai](https://console.picovoice.ai)
2. Copy your **AccessKey** from the dashboard
3. Add to `vox.env`: `export PORCUPINE_KEY=your_key_here`

### Built-in wake words (no extra file needed)

Works out of the box with phrases like: `jarvis`, `alexa`, `hey siri`, `hey google`, `computer`, `porcupine`

```bash
# Uses built-in "jarvis"
export PORCUPINE_KEY=your_key
# PORCUPINE_PPN is optional
```

### Custom wake word (e.g. "Hey Claw")

1. Console → **Wake Word** → **Create Wake Word**
2. Enter your phrase, select **Linux x86_64**
3. Train → Download `.ppn` file
4. Add to `vox.env`:

```bash
export PORCUPINE_PPN=/path/to/Hey-Claw_en_linux_v4_0_0.ppn
```

---

## openwakeword (fallback)

[openwakeword](https://github.com/dscripka/openWakeWord) is fully open source. No account or API key needed.

Vox uses it automatically if `PORCUPINE_KEY` is not set.

**Built-in models:** `hey_jarvis`, `alexa`, `hey_mycroft`, `hey_marvin`

### Limitations
- Less accurate than Porcupine, especially in noisy environments
- No easy custom wake word training (requires ML knowledge)
- Some false positives/negatives

### Custom model

Place a compatible `.onnx` file in `~/.local/share/openwakeword/` — Vox will auto-detect it.
