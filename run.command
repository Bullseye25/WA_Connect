#!/bin/bash
# Turnkey launcher for WA_Connect (Raza-AI).
# Sets up Node.js, Modal SDK, Modal account, .env, allowed_numbers.txt, Modal storage & deploy, then runs WhatsApp bridge.
cd "$(dirname "$0")" || exit 1

export PATH="$PWD/.venv/bin:$HOME/.local/node/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

pause_exit() {
  echo
  read -r -p "${1:-Press Enter to close...}" _
  exit 1
}

set_env_var() {
  python3 - "$1" "$2" <<'EOF'
import sys
k, v = sys.argv[1], sys.argv[2]
lines = open(".env", encoding="utf-8").read().splitlines()
out, found = [], False
for line in lines:
    if line.startswith(k + "="):
        out.append(f"{k}={v}")
        found = True
    else:
        out.append(line)
if not found:
    out.append(f"{k}={v}")
open(".env", "w", encoding="utf-8").write("\n".join(out) + "\n")
EOF
}

clear 2>/dev/null || true
cat <<'BANNER'
======================================================================
  🎬 WA_Connect — Raza-AI (WhatsApp Film-Booking CRM Assistant)
======================================================================
  How Raza-AI assists your customers:
   • Links to your WhatsApp and replies only to numbers in allowed_numbers.txt
   • Answers in polite, simple English using GroqCloud (hosted on Modal.com)
   • Remembers the last 15 messages + a rolling conversation summary
   • Understands English voice notes (Whisper) & images (Vision)
   • Sends film details & posters on request, picks adjacent seats, and
     creates support tickets (Tickets/) for unanswered cinema questions

  ⚠️  MVP NOTICE:
   This is an MVP demo showing how a WhatsApp CRM film-booking tool works.
   All showtimes, prices, and booked tickets (Booking/*.txt) are DUMMY /
   SIMULATED data — no real cinema tickets are purchased.
======================================================================
BANNER
echo

# 1. Node.js auto-setup
if ! command -v node >/dev/null 2>&1; then
  echo "📦 Node.js not found. Installing Node.js LTS to ~/.local/node ..."
  ARCH=$(uname -m)
  NODE_ARCH="x64"; [ "$ARCH" = "arm64" ] && NODE_ARCH="arm64"
  NODE_VER=$(curl -fsSL https://nodejs.org/dist/index.json | python3 -c "import json,sys; print([x['version'] for x in json.load(sys.stdin) if x['lts']][0])") || pause_exit "❌ Failed to look up Node.js version."
  mkdir -p "$HOME/.local"
  curl -fsSL "https://nodejs.org/dist/${NODE_VER}/node-${NODE_VER}-darwin-${NODE_ARCH}.tar.gz" -o /tmp/node-lts.tgz || pause_exit "❌ Failed to download Node.js."
  tar -xzf /tmp/node-lts.tgz -C "$HOME/.local" && rm -f /tmp/node-lts.tgz
  ln -sfn "$HOME/.local/node-${NODE_VER}-darwin-${NODE_ARCH}" "$HOME/.local/node"
  export PATH="$HOME/.local/node/bin:$PATH"
  echo "✅ Installed Node $(node -v)"
fi

# 2. Modal SDK auto-setup
if ! command -v modal >/dev/null 2>&1; then
  echo "📦 Modal CLI not found. Installing Modal SDK into .venv ..."
  python3 -m venv .venv || pause_exit "❌ Python 3 is required to install Modal SDK."
  .venv/bin/pip install --quiet --upgrade pip modal || pause_exit "❌ Failed to install Modal SDK."
  export PATH="$PWD/.venv/bin:$PATH"
  echo "✅ Modal SDK installed."
fi

# 3. Modal account login
if [ ! -f "$HOME/.modal.toml" ]; then
  echo "🔑 Modal account not configured. Opening browser to log in to Modal.com..."
  modal token new || pause_exit "❌ Modal login failed."
fi

# 4. .env & Groq API keys setup
if [ ! -f .env ]; then
  cp .env.example .env
  echo "📝 Created .env from .env.example."
fi

set -a && . ./.env && set +a
if [ -z "${GROQ_API_KEY:-}" ]; then
  echo "🔑 Enter your GroqCloud API key (from https://console.groq.com):"
  read -r -p "   GROQ_API_KEY: " INPUT_KEY
  [ -z "$INPUT_KEY" ] && pause_exit "❌ GROQ_API_KEY is required."
  set_env_var "GROQ_API_KEY" "$INPUT_KEY"
  read -r -p "   Optional backup GROQ_API_KEY_2 (press Enter to skip): " INPUT_KEY2
  [ -n "$INPUT_KEY2" ] && set_env_var "GROQ_API_KEY_2" "$INPUT_KEY2"
fi

if ! grep -q '^MODAL_AUTH_TOKEN=.\+' .env; then
  TOK=$(python3 -c "import secrets; print(secrets.token_hex(24))")
  set_env_var "MODAL_AUTH_TOKEN" "$TOK"
fi
set -a && . ./.env && set +a

# 5. Interactive allowed_numbers.txt setup
if [ ! -f allowed_numbers.txt ]; then
  cp allowed_numbers.example.txt allowed_numbers.txt 2>/dev/null || : > allowed_numbers.txt
fi
CURRENT_NUMS=$(grep -v '^[[:space:]]*#' allowed_numbers.txt | tr -cd '0-9\n' | grep -E '.{7,}' | tr '\n' ' ')
if [ -z "$CURRENT_NUMS" ]; then
  echo "📱 No allowed WhatsApp numbers configured yet."
  read -r -p "   Enter phone number(s) with country code (e.g. 447700900123, space/comma separated): " RAW_NUMS
  [ -z "$RAW_NUMS" ] && pause_exit "❌ At least one phone number is required."
  python3 - "$RAW_NUMS" <<'EOF'
import re, sys
nums = [re.sub(r"\D", "", x) for x in re.split(r"[\s,]+", sys.argv[1]) if len(re.sub(r"\D", "", x)) >= 7]
header = "# Add one WhatsApp phone number per line (with country code).\n# Lines starting with # are ignored. Changes apply immediately (no restart needed).\n"
open("allowed_numbers.txt", "w").write(header + "\n".join(nums) + "\n")
EOF
else
  echo "📱 Allowed WhatsApp number(s): $CURRENT_NUMS"
  read -r -p "   Press Enter to keep, or type 'a' to add more / 'r' to replace: " NUM_CHOICE
  case "$NUM_CHOICE" in
    [aA])
      read -r -p "   Enter number(s) to add (with country code): " MORE_NUMS
      python3 - "$MORE_NUMS" <<'EOF'
import re, sys
nums = [re.sub(r"\D", "", x) for x in re.split(r"[\s,]+", sys.argv[1]) if len(re.sub(r"\D", "", x)) >= 7]
if nums:
    with open("allowed_numbers.txt", "a") as f:
        f.write("\n".join(nums) + "\n")
EOF
      ;;
    [rR])
      read -r -p "   Enter new number(s) (with country code): " NEW_NUMS
      python3 - "$NEW_NUMS" <<'EOF'
import re, sys
nums = [re.sub(r"\D", "", x) for x in re.split(r"[\s,]+", sys.argv[1]) if len(re.sub(r"\D", "", x)) >= 7]
header = "# Add one WhatsApp phone number per line (with country code).\n# Lines starting with # are ignored. Changes apply immediately (no restart needed).\n"
open("allowed_numbers.txt", "w").write(header + "\n".join(nums) + "\n")
EOF
      ;;
  esac
fi
echo "💡 Tip: You can always add or remove numbers anytime in allowed_numbers.txt (no restart needed)."
echo

# 6. Node dependencies
if [ ! -d node_modules ]; then
  echo "📦 First run: installing Node packages..."
  npm install || pause_exit "❌ npm install failed."
fi

# 7. Sync secrets & knowledge to user's Modal.com account, then deploy
echo "☁️  Syncing secrets & film knowledge to your Modal.com account..."
modal secret create wa-connect-secrets \
  GROQ_API_KEY="$GROQ_API_KEY" \
  GROQ_API_KEY_2="${GROQ_API_KEY_2:-}" \
  MODAL_AUTH_TOKEN="$MODAL_AUTH_TOKEN" \
  REPLY_MODEL="${REPLY_MODEL:-openai/gpt-oss-120b}" \
  SUMMARY_MODEL="${SUMMARY_MODEL:-openai/gpt-oss-20b}" \
  VISION_MODEL="${VISION_MODEL:-qwen/qwen3.8-27b}" \
  STT_MODEL="${STT_MODEL:-whisper-large-v3-turbo}" \
  TIMEZONE="${TIMEZONE:-Europe/London}" \
  WINDOW_SIZE="${WINDOW_SIZE:-15}" \
  --force >/dev/null || pause_exit "❌ Modal secret sync failed."

modal volume create wa-connect-data >/dev/null 2>&1 || true
modal volume put wa-connect-data knowledge /knowledge --force >/dev/null || pause_exit "❌ Modal volume upload failed."

echo "🚀 Deploying Modal backend (CPU-only, scales to \$0 when closed)..."
DEPLOY_OUT=$(modal deploy modal_backend/app.py 2>&1) || { echo "$DEPLOY_OUT"; pause_exit "❌ Modal deploy failed."; }
ENDPOINT=$(echo "$DEPLOY_OUT" | grep -Eo 'https://[^[:space:]]+\.modal\.run' | head -1)
if [ -n "$ENDPOINT" ]; then
  set_env_var "MODAL_ENDPOINT_URL" "$ENDPOINT"
  echo "🔗 Modal endpoint: $ENDPOINT"
fi

# 8. WhatsApp session prompt & launch
if [ -d auth ] && [ -n "$(ls -A auth 2>/dev/null)" ]; then
  read -r -p "📱 WhatsApp is already linked. Connect a new number (discard old session & show new QR)? [y/N]: " RELINK
  case "$RELINK" in
    [yY]|[yY][eE][sS])
      rm -rf auth
      echo "🗑️  Old WhatsApp session removed. A new QR code will appear shortly."
      ;;
  esac
fi

echo "🎬 Starting Raza-AI WhatsApp Bridge... Close this window (or Ctrl+C) to stop."
caffeinate -i npm start
echo
read -r -p "Raza-AI stopped. Press Enter to close..." _
