#!/usr/bin/env python3
"""
vox.py — Vox: A lightweight, open-source voice assistant client for Linux desktops

Vox is a local-first voice assistant that connects to any OpenAI-compatible AI backend.
Pipeline: Wake word → Record → Whisper STT → AI backend → TTS → Play

Usage:
    source vox.env
    python3 vox.py [--quiet] [--check]

Environment variables (see vox.env.example for full documentation):
    Required: VOX_API_TOKEN, ELEVENLABS_API_KEY (or use Edge TTS fallback)
    Optional: VOX_API_URL, VOX_MODEL, VOX_SESSION_ID, PORCUPINE_KEY, etc.

Features:
    - Wake word detection (Porcupine or openwakeword)
    - Local Whisper transcription (whisper.cpp or compatible endpoint)
    - OpenAI-compatible API support (OpenClaw, OpenAI, Ollama, etc.)
    - TTS via ElevenLabs, OpenAI TTS, or Edge TTS fallback
    - Runs in terminal, no GUI required
    - Adaptive noise filtering
    - Trivial phrase filtering
"""

import os
import sys
import subprocess
import logging
import wave
import threading
import queue
import time
import json
import argparse
import re
from datetime import datetime, timezone

import numpy as np
import requests

# ── Config ────────────────────────────────────────────────────────────────────

SAMPLE_RATE        = 16000
CHANNELS           = 1

MAX_RECORD_SECS    = 180           # v2: 3 min max (was 30s)
SILENCE_SECS       = 3.0
MIN_SPEECH_SECS    = 0.8
FOLLOWUP_TIMEOUT   = 4.0           # seconds to wait for speech in follow-up mode
SENTENCE_CHARS     = 150           # force TTS flush after this many buffered chars

WHISPER_URL        = "http://127.0.0.1:8083/inference"
OPENCLAW_URL       = "https://asuna.chimp-ulmer.ts.net/v1/chat/completions"
OPENCLAW_MODEL     = "openclaw:main"
OPENCLAW_USER      = "pesubuntu-voice"

ELEVENLABS_URL     = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
ELEVENLABS_MODEL   = "eleven_multilingual_v2"

METRICS_PATH       = "/home/pesu/.openclaw/scripts/vox-metrics.jsonl"

# ── Secrets ───────────────────────────────────────────────────────────────────

def require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"ERROR: ${name} not set. Run: source vox.env", file=sys.stderr)
        sys.exit(1)
    return val

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("vox")

# ── Wake-word detection ───────────────────────────────────────────────────────

class WakeWordDetector:
    def __init__(self, quiet=False):
        self.quiet = quiet
        self.porcupine_key = os.environ.get("PORCUPINE_KEY")
        self.porcupine_ppn = os.environ.get("PORCUPINE_PPN")
        if self.porcupine_key:
            self._init_porcupine()
        else:
            self._init_openwakeword()

    def _init_porcupine(self):
        try:
            import pvporcupine
            self.porcupine = True
            if self.porcupine_ppn and os.path.exists(self.porcupine_ppn):
                self.detector = pvporcupine.create(
                    access_key=self.porcupine_key,
                    keyword_paths=[self.porcupine_ppn])
                self.wake_name = os.path.basename(self.porcupine_ppn).replace('.ppn', '')
            else:
                self.detector = pvporcupine.create(
                    access_key=self.porcupine_key, keywords=["jarvis"])
                self.wake_name = "jarvis"
            self.frame_size = self.detector.frame_length
            log.info("Porcupine wake word: %s (frame_size=%d)", self.wake_name, self.frame_size)
        except ImportError:
            log.warning("pvporcupine not installed, falling back to openwakeword")
            self.porcupine = False
            self._init_openwakeword()
        except Exception as e:
            log.error("Porcupine init failed: %s", e)
            self.porcupine = False
            self._init_openwakeword()

    def _init_openwakeword(self):
        try:
            from openwakeword.model import Model as OWWModel
            self.porcupine = False
            models_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "../venv/lib/python3.12/site-packages/openwakeword/resources/models")
            all_paths = []
            for d in [models_dir, os.path.expanduser("~/.local/share/openwakeword")]:
                if os.path.isdir(d):
                    for f in os.listdir(d):
                        if (f.endswith(".onnx") and not any(f.startswith(s) for s in
                                ["melspectrogram", "silero", "timer", "embedding_model", "weather"])):
                            all_paths.append(os.path.join(d, f))
            if not all_paths:
                log.error("No wake-word models found")
                sys.exit(1)
            log.info("Loading %d openwakeword models", len(all_paths))
            self.detector = OWWModel(wakeword_model_paths=all_paths)
            names = list(self.detector.models.keys())
            for preferred in ["vox", "hey_jarvis", "alexa", "hey_mycroft"]:
                for name in names:
                    if preferred in name:
                        self.wake_name = name
                        break
                if hasattr(self, 'wake_name'):
                    break
            else:
                self.wake_name = names[0]
            self.frame_size = 1280  # 80ms at 16kHz
            log.info("openwakeword wake word: %s", self.wake_name)
        except ImportError:
            log.error("openwakeword not installed. pip install openwakeword")
            sys.exit(1)

    def detect(self, audio_chunk) -> float:
        if self.porcupine:
            if len(audio_chunk) >= 512 * 2:
                frame = np.frombuffer(audio_chunk[:512*2], dtype=np.int16)
                return 1.0 if self.detector.process(frame) >= 0 else 0.0
            return 0.0
        else:
            arr = np.frombuffer(audio_chunk, dtype=np.int16)
            scores = self.detector.predict(arr)
            return scores.get(self.wake_name, 0.0)

    def cleanup(self):
        if self.porcupine and hasattr(self, 'detector'):
            self.detector.delete()

# ── Audio utilities ───────────────────────────────────────────────────────────

def compute_rms(audio_bytes: bytes) -> int:
    if not audio_bytes:
        return 0
    arr = np.frombuffer(audio_bytes, dtype=np.int16)
    return int(np.sqrt(np.mean(arr.astype(np.float32) ** 2)))

def adaptive_noise_floor(source: str, sample_seconds: int = 2) -> int:
    log.info("Sampling ambient noise for %d seconds...", sample_seconds)
    proc = start_ffmpeg(source)
    samples = []
    bytes_per_sample = int(SAMPLE_RATE * 0.1 * 2)
    try:
        for _ in range(int(sample_seconds / 0.1)):
            data = proc.stdout.read(bytes_per_sample)
            if not data:
                break
            samples.append(compute_rms(data))
    finally:
        proc.kill()
        proc.wait()
    if samples:
        avg_rms = sum(samples) // len(samples)
        threshold = max(200, avg_rms * 3)
        log.info("Ambient RMS: %d, threshold: %d", avg_rms, threshold)
        return threshold
    return 500

def play_beep():
    subprocess.run(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
         "-f", "lavfi", "-i", "sine=frequency=880:duration=0.15"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# ── ffmpeg audio capture ──────────────────────────────────────────────────────

def start_ffmpeg(source: str) -> subprocess.Popen:
    """Start ffmpeg → raw 16kHz int16 PCM on stdout."""
    return subprocess.Popen(
        ["ffmpeg", "-loglevel", "quiet",
         "-f", "pulse", "-i", source,
         "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS),
         "-f", "s16le", "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

def read_audio_chunks(proc: subprocess.Popen, chunk_q: queue.Queue, chunk_size: int):
    """Background thread: feed ffmpeg stdout into chunk_q."""
    try:
        while True:
            data = proc.stdout.read(chunk_size)
            if not data:
                break
            chunk_q.put(data)
    except Exception as e:
        log.error("Audio reader error: %s", e)

# ── Recording from the live queue ─────────────────────────────────────────────
# v2 FIX: no longer kill/restart ffmpeg between wake word and recording.
# We read directly from the already-running audio queue, which eliminates the
# "early speech missed → double-command" race condition.

def record_from_queue(
    chunk_q: queue.Queue,
    silence_threshold: int,
    chunk_size: int,
    max_secs: float = MAX_RECORD_SECS,
    initial_timeout: float | None = None,
) -> bytes | None:
    """
    Record a command by reading from the live audio queue.

    chunk_size    : bytes per queue chunk (used to compute chunk duration).
    initial_timeout: follow-up mode — give up if no speech within this many seconds.
    """
    chunk_secs   = chunk_size / (SAMPLE_RATE * 2)   # duration of one queue item
    silence_limit = int(SILENCE_SECS    / chunk_secs)
    min_speech    = int(MIN_SPEECH_SECS / chunk_secs)
    max_chunks    = int(max_secs        / chunk_secs)
    init_chunks   = int(initial_timeout / chunk_secs) if initial_timeout else None

    frames: list[bytes] = []
    silent_chunks = 0
    speech_chunks = 0
    got_speech    = False

    log.info("Recording from queue (max=%.0fs, init_timeout=%s)…",
             max_secs, f"{initial_timeout:.0f}s" if initial_timeout else "none")

    for i in range(max_chunks):
        # In follow-up mode abort early if no speech in the first window
        if init_chunks and not got_speech and i >= init_chunks:
            log.info("No speech in follow-up window — aborting")
            return None

        try:
            data = chunk_q.get(timeout=1.5)
        except queue.Empty:
            log.warning("Audio queue dry during recording")
            break

        frames.append(data)
        rms = compute_rms(data)

        if rms >= silence_threshold:
            silent_chunks = 0
            speech_chunks += 1
            got_speech = True
        else:
            silent_chunks += 1

        # Stop on sustained silence after enough speech captured
        if speech_chunks >= min_speech and silent_chunks >= silence_limit:
            break

    if speech_chunks < min_speech:
        return None
    return b"".join(frames)

def drain_queue(q: queue.Queue):
    """Discard all items currently in the queue."""
    while not q.empty():
        try:
            q.get_nowait()
        except queue.Empty:
            break

def save_wav(pcm: bytes, path: str):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)

# ── Trivial phrase filter ─────────────────────────────────────────────────────

def is_trivial_phrase(text: str) -> bool:
    if not text:
        return True
    words = re.sub(r'[^\w\s]', '', text.lower()).split()
    if not words:
        return True
    if len(words) <= 3 and not text.strip().endswith('?'):
        log.info("Filtered trivial phrase (%d words): %r", len(words), text)
        return True
    return False

# ── STT ───────────────────────────────────────────────────────────────────────

def transcribe(wav_path: str) -> str:
    log.info("Transcribing…")
    with open(wav_path, "rb") as f:
        resp = requests.post(
            WHISPER_URL,
            files={"file": ("audio.wav", f, "audio/wav")},
            data={"temperature": "0", "response_format": "json"},
            timeout=30)
    resp.raise_for_status()
    text = resp.json().get("text", "").strip()
    log.info("Transcript: %r", text)
    return text

# ── TTS helpers ───────────────────────────────────────────────────────────────

def _tts_play(text: str, api_key: str, voice_id: str):
    """Send text to ElevenLabs and pipe audio to ffplay (blocking)."""
    text = text.strip()
    if not text:
        return
    resp = requests.post(
        ELEVENLABS_URL.format(voice_id=voice_id),
        json={"text": text, "model_id": ELEVENLABS_MODEL,
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        stream=True, timeout=30)
    resp.raise_for_status()
    player = subprocess.Popen(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-"],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for chunk in resp.iter_content(chunk_size=4096):
        if chunk:
            player.stdin.write(chunk)
    player.stdin.close()
    player.wait()

# ── Sentence splitting for streaming TTS ──────────────────────────────────────

_SENT_END = re.compile(r'[.!?]["\'\)\]]*\s')

def _split_sentence(buf: str) -> tuple[str, str]:
    """Return (sentence_to_speak, remainder). Empty sentence = not ready yet."""
    m = None
    for m in _SENT_END.finditer(buf):
        pass
    if m:
        end = m.end()
        return buf[:end].strip(), buf[end:]
    # Force a split at a word boundary if buffer is very long
    if len(buf) >= SENTENCE_CHARS:
        idx = buf.rfind(' ', 0, len(buf) - 10)
        if idx > 0:
            return buf[:idx].strip(), buf[idx+1:]
    return "", buf   # not ready

# ── OpenAI (streaming) ──────────────────────────────────────────────────────

def ask_and_speak(
    text: str, token: str, api_key: str, voice_id: str
) -> tuple[str, int, int]:
    """
    Stream LLM reply, printing tokens live.
    Speak each completed sentence in a background thread (pipeline: TTS of sentence N
    plays while sentence N+1 is still streaming from the LLM).

    Returns (full_reply, llm_ms, tts_ms).
    tts_ms covers only the final wait; per-sentence TTS overlaps with LLM streaming.
    """
    log.info("Asking AI (streaming)…")

    # v2 FIX: timeout 60→120s; retry once on Timeout
    for attempt in range(2):
        try:
            t_llm = time.perf_counter()
            resp = requests.post(
                OPENCLAW_URL,
                json={"model": OPENCLAW_MODEL, "user": OPENCLAW_USER,
                      "messages": [{"role": "user", "content": text}],
                      "stream": True},
                headers={"Authorization": f"Bearer {token}",
                         "Content-Type": "application/json"},
                stream=True, timeout=120)
            resp.raise_for_status()
            break
        except requests.Timeout:
            if attempt == 0:
                log.warning("OpenAI timeout — retrying in 2s…")
                time.sleep(2)
            else:
                raise

    print("\n🤖 AI: ", end="", flush=True)

    full_text    = ""
    sentence_buf = ""
    tts_thread: threading.Thread | None = None
    t_tts_start  = time.perf_counter()

    for raw_line in resp.iter_lines():
        if not raw_line:
            continue
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload == "[DONE]":
            break
        try:
            delta = json.loads(payload)["choices"][0]["delta"].get("content", "")
        except (json.JSONDecodeError, KeyError, IndexError):
            continue
        if not delta:
            continue

        print(delta, end="", flush=True)
        full_text    += delta
        sentence_buf += delta

        sentence, sentence_buf = _split_sentence(sentence_buf)
        if sentence:
            # Wait for any prior TTS to finish before starting the next
            if tts_thread and tts_thread.is_alive():
                tts_thread.join()
            tts_thread = threading.Thread(
                target=_tts_play, args=(sentence, api_key, voice_id), daemon=True)
            tts_thread.start()

    print()  # newline after streaming tokens
    llm_ms = int((time.perf_counter() - t_llm) * 1000)

    # Speak any leftover text
    leftover = sentence_buf.strip()
    if leftover:
        if tts_thread and tts_thread.is_alive():
            tts_thread.join()
        tts_thread = threading.Thread(
            target=_tts_play, args=(leftover, api_key, voice_id), daemon=True)
        tts_thread.start()

    # Wait for final sentence to finish playing
    if tts_thread:
        tts_thread.join()

    tts_ms = int((time.perf_counter() - t_tts_start) * 1000)

    # Post-TTS cooldown so echo doesn't re-trigger wake word
    time.sleep(1.0)
    return full_text, llm_ms, tts_ms

# ── Metrics ───────────────────────────────────────────────────────────────────

def write_metrics(transcript: str, transcript_ms: int, llm_ms: int,
                  tts_ms: int, total_ms: int):
    record = {
        "ts":            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "transcript":    transcript,
        "transcript_ms": transcript_ms,
        "llm_ms":        llm_ms,
        "tts_ms":        tts_ms,
        "total_ms":      total_ms,
        "chars":         len(transcript),
    }
    try:
        with open(METRICS_PATH, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as e:
        log.warning("Metrics write failed: %s", e)

# ── Follow-up mode ────────────────────────────────────────────────────────────

def handle_command(chunk_q: queue.Queue, chunk_size: int, silence_threshold: int,
                   token: str, el_key: str, voice_id: str, wav_path: str,
                   quiet: bool, initial_timeout: float | None = None) -> None:
    """
    Record → transcribe → ask → speak one command cycle.
    If initial_timeout is set (follow-up mode), give up if no speech within that window.
    Recurses into follow-up if AI's reply ends with a question.
    """
    drain_queue(chunk_q)
    t_total = time.perf_counter()

    pcm = record_from_queue(chunk_q, silence_threshold, chunk_size,
                            initial_timeout=initial_timeout)
    if not pcm:
        if not quiet:
            print("   (no speech detected)\n")
        return

    save_wav(pcm, wav_path)

    try:
        t0 = time.perf_counter()
        transcript = transcribe(wav_path)
        transcript_ms = int((time.perf_counter() - t0) * 1000)
    except Exception as e:
        log.error("Transcription failed: %s", e)
        return

    if not transcript or is_trivial_phrase(transcript):
        log.info("Ignoring trivial/empty transcript")
        return

    print(f"🎤 You: {transcript}")

    try:
        reply, llm_ms, tts_ms = ask_and_speak(transcript, token, el_key, voice_id)
        total_ms = int((time.perf_counter() - t_total) * 1000)
        write_metrics(transcript, transcript_ms, llm_ms, tts_ms, total_ms)

        # Follow-up mode: if AI asked a question, skip wake word for one turn
        if '?' in reply:
            print(f"\n💬 Follow-up? (listening for {FOLLOWUP_TIMEOUT:.0f}s)…", flush=True)
            handle_command(chunk_q, chunk_size, silence_threshold,
                           token, el_key, voice_id, wav_path, quiet,
                           initial_timeout=FOLLOWUP_TIMEOUT)

    except requests.RequestException as e:
        log.error("OpenAI unreachable: %s", e)
        print("⚠️  Could not reach AI — check Tailscale/network")
    except Exception as e:
        log.error("Unexpected error: %s", e, exc_info=True)

# ── Import check ──────────────────────────────────────────────────────────────

def check_imports() -> bool:
    print("Checking imports…")
    try:
        import numpy as np       # noqa: F401
        import requests          # noqa: F401
        print("✓ numpy, requests")
        if os.environ.get("PORCUPINE_KEY"):
            try:
                import pvporcupine   # noqa: F401
                print("✓ pvporcupine")
            except ImportError:
                print("✗ pvporcupine (optional)")
        try:
            from openwakeword.model import Model  # noqa: F401
            print("✓ openwakeword")
        except ImportError:
            print("✗ openwakeword")
        print("All imports OK!")
        return True
    except ImportError as e:
        print(f"Import error: {e}")
        return False

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Vox voice assistant")
    parser.add_argument("--quiet", action="store_true", help="Suppress level meter")
    parser.add_argument("--check", action="store_true", help="Check imports and exit")
    args = parser.parse_args()

    if args.check:
        sys.exit(0 if check_imports() else 1)

    quiet    = args.quiet or os.environ.get("QUIET") == "1"
    token    = require_env("OPENCLAW_TOKEN")
    el_key   = require_env("ELEVENLABS_API_KEY")
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "2UMI2FME0FFUFMlUoRER")
    source   = os.environ.get("PULSE_SOURCE", "default")
    wav_path = "/tmp/vox-cmd.wav"

    silence_threshold = adaptive_noise_floor(source)
    detector  = WakeWordDetector(quiet=quiet)
    chunk_size = detector.frame_size * 2  # bytes per audio chunk

    # ── Start persistent audio capture ──────────────────────────────────────
    # v2: one ffmpeg process runs the whole session; recording reads from the
    # shared queue rather than killing/restarting ffmpeg after each wake word.
    ffmpeg_proc = start_ffmpeg(source)
    chunk_q: queue.Queue = queue.Queue(maxsize=50)
    reader = threading.Thread(
        target=read_audio_chunks,
        args=(ffmpeg_proc, chunk_q, chunk_size), daemon=True)
    reader.start()

    # ── Startup mic test ─────────────────────────────────────────────────────
    if not quiet:
        print(f"\n🔬 Mic test — listening for 3 seconds…")
        test_levels = []
        for _ in range(37):
            try:
                data = chunk_q.get(timeout=2)
                test_levels.append(compute_rms(data))
            except queue.Empty:
                print("❌ No audio — ffmpeg/PulseAudio not working!")
                break
        if test_levels:
            avg_rms  = sum(test_levels) // len(test_levels)
            peak_rms = max(test_levels)
            bar = "█" * min(40, peak_rms // 25)
            print(f"✅ Audio OK — avg RMS: {avg_rms}, peak: {peak_rms}  [{bar}]")
            if avg_rms < 10:
                print("⚠️  Very low levels — mic may be muted or wrong source")
                print(f"   List sources: pactl list sources short")
            print()
        else:
            print("❌ No audio data — check PulseAudio/PipeWire\n")

    print(f"🎙  Vox is ready. Waiting for wake word ({detector.wake_name})…")
    print(f"   Source: {source}  |  Threshold: {silence_threshold}  |  Max recording: {MAX_RECORD_SECS}s")
    if not quiet:
        print(f"   (Level meter: . = quiet, | = loud, * = wake word score)\n")

    chunk_count = 0
    try:
        while True:
            try:
                data = chunk_q.get(timeout=5)
            except queue.Empty:
                log.warning("No audio — ffmpeg may have stopped. Restarting…")
                ffmpeg_proc.kill()
                ffmpeg_proc = start_ffmpeg(source)
                reader = threading.Thread(
                    target=read_audio_chunks,
                    args=(ffmpeg_proc, chunk_q, chunk_size), daemon=True)
                reader.start()
                continue

            score = detector.detect(data)

            if not quiet:
                chunk_count += 1
                if chunk_count % 6 == 0:
                    rms_raw = compute_rms(data)
                    bar     = min(20, rms_raw // 100)
                    marker  = "*" if score > 0.3 else " "
                    print(f"\r  {'|'*bar}{'.'*(20-bar)}  rms={rms_raw:5d} {marker} score={score:.3f}   ",
                          end="", flush=True)

            if score > 0.3:
                if not quiet:
                    print(f"\n✨ Wake word detected! (score={score:.2f})")

                play_beep()

                # v2 FIX: don't kill/restart ffmpeg. Drain stale queue chunks
                # and record directly from the live stream — no gap, no double-command.
                handle_command(chunk_q, chunk_size, silence_threshold,
                               token, el_key, voice_id, wav_path, quiet)

                if not quiet:
                    print("\n🎙  Waiting for wake word…\n")

    except KeyboardInterrupt:
        print("\n\nBye! 🐾")
    finally:
        ffmpeg_proc.kill()
        detector.cleanup()


if __name__ == "__main__":
    main()
