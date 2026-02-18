#!/usr/bin/env bash
# Vox setup script — Ubuntu/Debian
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SCRIPT_DIR/venv"

echo ""
echo "🎙️  Vox Setup"
echo "============="
echo ""

# ── System deps ───────────────────────────────────────────────────────────────
echo "[1/4] Checking system dependencies..."

MISSING=()
for pkg in ffmpeg python3 python3-venv portaudio19-dev; do
    if ! dpkg -s "$pkg" &>/dev/null; then
        MISSING+=("$pkg")
    fi
done

if [ ${#MISSING[@]} -gt 0 ]; then
    echo "  Installing: ${MISSING[*]}"
    sudo apt-get install -y "${MISSING[@]}" 2>&1 | grep -E "^(Setting up|Unpacking|Get)" || true
else
    echo "  ✓ System packages OK"
fi

# ── Python venv ───────────────────────────────────────────────────────────────
echo ""
echo "[2/4] Setting up Python virtual environment..."

if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
    echo "  ✓ Created venv at $VENV"
else
    echo "  ✓ venv exists"
fi

# ── Python packages ───────────────────────────────────────────────────────────
echo ""
echo "[3/4] Installing Python packages..."

"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q \
    numpy \
    requests \
    openwakeword

# Porcupine (optional, only if PORCUPINE_KEY is set)
if [ -n "${PORCUPINE_KEY:-}" ]; then
    "$VENV/bin/pip" install -q pvporcupine
    echo "  ✓ pvporcupine installed (Porcupine key detected)"
else
    echo "  ℹ  pvporcupine skipped (set PORCUPINE_KEY in vox.env to enable)"
fi

echo "  ✓ Python packages installed"

# ── Env file ──────────────────────────────────────────────────────────────────
echo ""
echo "[4/4] Checking configuration..."

ENV_FILE="$SCRIPT_DIR/vox.env"
if [ ! -f "$ENV_FILE" ]; then
    cp "$SCRIPT_DIR/vox.env.example" "$ENV_FILE"
    echo "  ✓ Created vox.env from example"
    echo "  ⚠️  Edit $ENV_FILE with your API credentials before running"
else
    echo "  ✓ vox.env exists"
fi

# ── Check Whisper endpoint ────────────────────────────────────────────────────
WHISPER_URL="${VOX_WHISPER_URL:-http://127.0.0.1:8083}"
echo ""
echo "Checking Whisper endpoint ($WHISPER_URL/health)..."
if curl -sf "$WHISPER_URL/health" > /dev/null 2>&1; then
    echo "  ✓ Whisper is reachable"
else
    echo "  ⚠️  Whisper not reachable at $WHISPER_URL"
    echo "     Set VOX_WHISPER_URL in vox.env or start whisper.cpp"
fi

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo "✅ Setup complete!"
echo ""
echo "To run Vox:"
echo "  source $ENV_FILE"
echo "  $VENV/bin/python3 $SCRIPT_DIR/vox.py"
echo ""
echo "Docs: $SCRIPT_DIR/docs/"
echo ""
