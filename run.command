#!/bin/bash
# Double-click to setup/sync Modal.com backend and start Raza-AI WhatsApp bridge.
# Stays online (and keeps Modal warm) until you close this window or press Ctrl+C.
cd "$(dirname "$0")" || exit 1

export PATH="$HOME/.local/node/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

for cmd in node modal; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "❌ '$cmd' not found. Please install it first."
    read -r -p "Press Enter to close..." _; exit 1
  fi
done

if [ ! -f .env ] || ! grep -q '^GROQ_API_KEY=.\+' .env; then
  echo "❌ .env is missing or GROQ_API_KEY is empty."
  read -r -p "Press Enter to close..." _; exit 1
fi

if [ ! -f "$HOME/.modal.toml" ]; then
  echo "🔑 Modal not logged in. Opening Modal auth..."
  modal token new || { read -r -p "Modal login failed. Press Enter to close..." _; exit 1; }
fi

if [ ! -d node_modules ]; then
  echo "📦 First run: installing Node packages..."
  npm install || { read -r -p "Install failed. Press Enter to close..." _; exit 1; }
fi

# Ensure MODAL_AUTH_TOKEN exists
if ! grep -q '^MODAL_AUTH_TOKEN=.\+' .env; then
  TOK=$(python3 -c "import secrets; print(secrets.token_hex(24))")
  grep -q '^MODAL_AUTH_TOKEN=' .env && sed -i '' "s/^MODAL_AUTH_TOKEN=.*/MODAL_AUTH_TOKEN=$TOK/" .env || echo "MODAL_AUTH_TOKEN=$TOK" >> .env
fi

set -a && . ./.env && set +a

echo "☁️  Syncing secrets & knowledge to Modal.com..."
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
  --force >/dev/null || { read -r -p "Modal secret sync failed. Press Enter to close..." _; exit 1; }

modal volume create wa-connect-data >/dev/null 2>&1 || true
modal volume put wa-connect-data knowledge /knowledge --force >/dev/null || { read -r -p "Modal volume upload failed. Press Enter to close..." _; exit 1; }

echo "🚀 Deploying Modal backend (CPU-only, scales to \$0 when closed)..."
DEPLOY_OUT=$(modal deploy modal_backend/app.py 2>&1) || { echo "$DEPLOY_OUT"; read -r -p "Modal deploy failed. Press Enter to close..." _; exit 1; }
ENDPOINT=$(echo "$DEPLOY_OUT" | grep -Eo 'https://[^[:space:]]+\.modal\.run' | head -1)
if [ -n "$ENDPOINT" ]; then
  if grep -q '^MODAL_ENDPOINT_URL=' .env; then
    sed -i '' "s#^MODAL_ENDPOINT_URL=.*#MODAL_ENDPOINT_URL=$ENDPOINT#" .env
  else
    echo "MODAL_ENDPOINT_URL=$ENDPOINT" >> .env
  fi
  echo "🔗 Modal endpoint: $ENDPOINT"
fi

if [ -d auth ] && [ -n "$(ls -A auth 2>/dev/null)" ]; then
  read -r -p "📱 WhatsApp is already linked. Connect a new number (discard old session & show new QR)? [y/N]: " RELINK
  case "$RELINK" in
    [yY]|[yY][eE][sS])
      rm -rf auth
      echo "🗑️  Old WhatsApp session removed. A new QR code will appear shortly."
      ;;
  esac
fi

echo "🎬 Raza-AI is starting. Keep this window open. Close it (or Ctrl+C) to stop."
caffeinate -i npm start
echo
read -r -p "Raza-AI stopped. Press Enter to close..." _
