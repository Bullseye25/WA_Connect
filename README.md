<div align="center">

# 🎬 WA_Connect — Raza-AI

**Multi-User WhatsApp Film-Booking & Support Assistant powered by Modal.com & GroqCloud**

> [!NOTE]
> **MVP Notice:** This project is an **MVP** demonstrating how a WhatsApp CRM tool for film-ticket booking works. All showtimes, GBP (`£`) prices, and generated booking tickets (`Booking/*.txt`) are **dummy/simulated data** — no real cinema tickets are purchased.

[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Modal](https://img.shields.io/badge/Modal.com-Serverless-00D26A?style=for-the-badge)](https://modal.com/)
[![GroqCloud](https://img.shields.io/badge/GroqCloud-LLM%20%2B%20Whisper%20%2B%20Vision-F55036?style=for-the-badge)](https://console.groq.com/)
[![Baileys](https://img.shields.io/badge/WhatsApp-Baileys%207.0-25D366?style=for-the-badge&logo=whatsapp&logoColor=white)](https://github.com/WhiskeySockets/Baileys)

</div>

---

## ✨ Features

- **☁️ Cloud-Offloaded AI (`Modal.com`)**: Runs all LLM, speech-to-text, vision, memory, seat-picking, booking, and ticket logic on a tiny **CPU-only** Modal container (`0.25 vCPU`, `256 MiB`, no GPU).
- **⚡ Zero Cold-Starts While Running, \$0 When Closed**: The Mac bridge pings `GET /health` every 2 minutes while `run.command` is open (`scaledown_window=300`). Close the terminal and Modal scales to `0` containers automatically.
- **🔁 Dual GroqCloud Key Failover**: Automatically switches from `GROQ_API_KEY` to `GROQ_API_KEY_2` on `429` rate limits, `401`/`403`, or `5xx` errors with per-key cooldowns.
- **👥 Non-Blocking Multi-User Concurrency**: Per-user queues (`Map<phone, Promise>`) process different users in parallel while keeping each user's messages in strict order. Isolated `memory/<phone>.json` + `fcntl.flock` seat/ticket locks prevent double-booking.
- **📋 Hot-Reload Allow-List (`allowed_numbers.txt`)**: Add or remove WhatsApp numbers (one per line, `#` comments supported) with **no restart required**.
- **🧠 Two-Call Rolling Memory**: Summarizes conversation context (`openai/gpt-oss-20b`) before generating polite **B1 English** JSON replies (`openai/gpt-oss-120b`), keeping the last 15 messages per user.
- **🎙️ Voice Notes & 🖼️ Images**:
  - English voice notes transcribed via `whisper-large-v3-turbo`; non-English voice notes politely ask for English.
  - Images analyzed via `qwen/qwen3.8-27b`.
- **🎟️ Smart Seat Picker & Poster Attachments**: Picks adjacent centre seats (e.g. `E-9 to E-12`), attaches the booked film's poster image to the WhatsApp confirmation, saves local mirrors in `Booking/` & `Tickets/`, and triggers macOS desktop notifications.
- **🗄️ ProjectDB**: Built-in SQLite development tracker (`ProjectDB/projectdb.py`) logging tasks, bugs, changes, and `ProjectDB/PROJECT_LOG.md`.

---

## 🏗️ Architecture

```mermaid
flowchart LR
  WA["WhatsApp Users<br/>(allowed_numbers.txt)"] <-->|WebSocket| MAC["Mac Bridge (run.command)<br/>Baileys + Per-User Queues"]
  MAC -->|"HTTPS POST /handle<br/>+ GET /health every 2m"| MOD["Modal.com FastAPI<br/>(0.25 CPU, 256MB, No GPU)"]
  MOD -->|"Key 1 -> Key 2 failover"| GROQ["GroqCloud API<br/>(Summary, Reply, Whisper, Vision)"]
  MOD <--> VOL[("Modal Volume<br/>memory/, bookings, tickets, films")]
  MOD -->|"reply, poster, booking/ticket"| MAC
  MAC -->|"Local Booking/ Tickets/ + osascript"| NOTIF["macOS Notification"]
```

---

## 🚀 Quick Start

### 1. Prerequisites
- **macOS** with **Python 3.9+** (Node.js and the Modal SDK are installed automatically by `run.command` if missing)
- A free **Modal.com** account and **GroqCloud API key(s)** from [console.groq.com](https://console.groq.com)

### 2. Launch (Zero-Config Setup)
Clone the repo and double-click **`run.command`** (or run `./run.command` in Terminal).

On launch, `run.command` automatically handles everything:
1. Displays the **MVP summary** of how Raza-AI assists customers.
2. Installs **Node.js** (`~/.local/node`) and the **Modal SDK** (`.venv`) if not already installed.
3. Logs into your **Modal.com** account (`modal token new`) if needed.
4. Creates `.env` from `.env.example` and asks for your **GroqCloud API key(s)** if missing.
5. Asks for the **WhatsApp phone number(s)** (`allowed_numbers.txt`) the AI should respond to (you can add more anytime without restarting).
6. Creates `wa-connect-secrets` & `wa-connect-data` Volume on your Modal.com account, uploads `knowledge/`, and deploys `modal_backend/app.py`.
7. Prompts whether to keep your existing WhatsApp session or discard `auth/` for a **new QR code**, then starts the bot with `caffeinate -i`.

---

## 📁 Project Structure

```text
WA_Connect/
├── run.command              # One-click macOS setup, Modal deploy & WhatsApp launcher
├── allowed_numbers.txt      # Hot-reloading phone number allow-list
├── src/                     # Lean TypeScript WhatsApp bridge
│   ├── index.ts             # Baileys socket, per-user queues, keep-alive, notifications
│   ├── filter.ts            # 1:1 & media-type filtering + LID resolution
│   ├── allowlist.ts         # mtime-cached allowed_numbers.txt loader
│   ├── modalClient.ts       # Typed client for Modal /handle & /health
│   ├── notify.ts            # macOS osascript notification helper
│   └── config.ts            # Environment & path configuration
├── modal_backend/           # Serverless Python backend on Modal.com
│   ├── app.py               # Modal FastAPI app, Volume & Secret bindings
│   ├── logic.py             # Dual-key Groq client, memory, seat picker, bookings, tickets
│   └── test_backend.py      # Backend unit tests
├── knowledge/               # UK film catalog, showtimes.json & TMDB posters
├── scripts/                 # fetch_posters.py (TMDB UK film & poster fetcher)
├── ProjectDB/               # SQLite task/bug tracker & auto-generated PROJECT_LOG.md
└── tests/                   # TypeScript bridge unit tests
```

---

## 🧪 Running Tests

```bash
# TypeScript typecheck & bridge tests
npm run typecheck
npm test

# Modal backend unit tests (no Modal/Groq network calls required)
python3 -m unittest modal_backend/test_backend.py

# ProjectDB tracker tests
python3 ProjectDB/tests_pdb.py
```

---

## ⚠️ Important Notes

- **Simulated Bookings:** Seat bookings (`Booking/*.txt`) are simulated for CRM/demo purposes—no real cinema tickets are purchased. Showtimes and GBP (`£`) prices in `knowledge/films-Daily.txt` are `SAMPLE` data.
- **WhatsApp ToS:** Baileys uses the unofficial WhatsApp Web protocol. Keep `allowed_numbers.txt` limited to trusted numbers.
- **Secrets:** `.env`, `auth/`, `data/`, `Booking/`, and `Tickets/` are git-ignored. Never commit API keys or session credentials.
