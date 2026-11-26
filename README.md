<div align="center">

# 🎬 WA_Connect — Raza-AI

**A WhatsApp film-booking assistant powered by Modal.com and GroqCloud**

[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Modal](https://img.shields.io/badge/Modal.com-Serverless-00D26A?style=for-the-badge)](https://modal.com/)
[![GroqCloud](https://img.shields.io/badge/GroqCloud-LLM%20%2B%20Whisper%20%2B%20Vision-F55036?style=for-the-badge)](https://console.groq.com/)
[![Baileys](https://img.shields.io/badge/WhatsApp-Baileys%207.0-25D366?style=for-the-badge&logo=whatsapp&logoColor=white)](https://github.com/WhiskeySockets/Baileys)

</div>

> [!NOTE]
> **MVP Notice:** This project is an **MVP (demo)**. It shows how a WhatsApp CRM tool for booking film tickets works. All showtimes, prices (`£`), and booking tickets (`Booking/*.txt`) are **fake/example data**. No real cinema tickets are bought.

---

## ✨ What This Project Does

- **Answers Only Selected People:** Reads `allowed_numbers.txt` and replies only to the phone numbers in that file. You can add or remove numbers at any time without restarting.
- **Speaks Clear, Simple English:** Uses short, clear, polite sentences as **Raza-AI**.
- **Remembers the Chat:** Keeps the last 15 messages and makes a short summary of older messages for each user.
- **Understands Voice Notes and Photos:**
  - English voice notes are turned into text. If a voice note is not in English, the bot politely asks the user to send it in English.
  - Photos are described and answered.
- **Books Seats (Demo):** Picks seats next to each other (for example `E-9 to E-12`), sends the film poster with the booking details, and saves a `.txt` file in `Booking/`.
- **Creates Support Tickets:** If the bot does not know the answer to a cinema question, it says *"I will make sure to get back to you on this"* and saves a ticket in `Tickets/`.
- **Runs in the Cloud (Modal.com):** All AI calls and heavy work run on a small CPU server on Modal.com. When you close the terminal window, Modal turns off after about 5 minutes so you pay **\$0**.
- **Backup API Key:** If your first GroqCloud API key stops working or hits a limit, the bot switches to your second key automatically.

---

## 🏗️ How It Works

```mermaid
flowchart LR
  WA["WhatsApp Users<br/>(allowed_numbers.txt)"] <-->|Chat| MAC["Your Mac (run.command)<br/>WhatsApp Bridge"]
  MAC -->|"Sends message + keeps Modal awake"| MOD["Modal.com Server<br/>(Small CPU, No GPU)"]
  MOD -->|"Key 1 -> Key 2 backup"| GROQ["GroqCloud API<br/>(Chat, Voice, Image)"]
  MOD <--> VOL[("Modal Storage<br/>Memory, Bookings, Tickets, Films")]
  MOD -->|"Reply, Poster, Booking/Ticket"| MAC
  MAC -->|"Saves files + Mac alert"| NOTIF["Booking/ Tickets/ & Notification"]
```

---

## 🚀 Step-by-Step Guide to Get Started

Follow these simple steps on your **Mac**:

### Step 1: Get Your Free Accounts and Keys
1. Create a free account at **[Modal.com](https://modal.com)**.
2. Create a free API key at **[GroqCloud (console.groq.com)](https://console.groq.com)**.
   - *(Optional)* Create a second Groq key as a backup.

### Step 2: Download This Project
Open **Terminal** on your Mac and run:
```bash
git clone https://github.com/Bullseye25/WA_Connect.git
cd WA_Connect
```

### Step 3: Start the Program
Double-click **`run.command`** in Finder (or run `./run.command` in Terminal).

The program will guide you through everything automatically:
1. **Installs Tools:** If Node.js or Modal is missing, it installs them for you.
2. **Modal Login:** If you are not logged in to Modal, a browser window opens. Log in to connect your Modal account.
3. **Groq API Key:** Paste your GroqCloud API key when asked. (You can also paste a second backup key, or press Enter to skip.)
4. **Phone Numbers:** Type the WhatsApp phone number(s) the bot should answer, with the country code (for example `447700900123`). You can add more numbers later in `allowed_numbers.txt`.
5. **Cloud Setup:** It uploads the film list and posters to your Modal account and starts the server.

### Step 4: Connect Your WhatsApp (First Time Only)
1. A **QR code** will appear in the Terminal window.
2. Open **WhatsApp** on your phone.
3. Go to **Settings → Linked Devices → Link a Device**.
4. Scan the QR code on your screen.

> If you open `run.command` again later, it will ask if you want to keep your WhatsApp or scan a new QR code for a different number.

### Step 5: Test the Bot
Send a WhatsApp message from one of the numbers in `allowed_numbers.txt`:
- *"Hi, who are you?"* → Raza-AI introduces itself.
- *"What films are showing today?"* → Lists the 5 sample UK films.
- *"Can I see the poster of Hexed?"* → Sends the poster image.
- *"I want to book Hexed"* → Asks for the time, your name, and number of seats, then sends your booking details with the film poster.
- *"Do you have free parking?"* → Creates a support ticket in `Tickets/` and shows a Mac notification.

### Step 6: Stop the Program
Close the Terminal window (or press `Ctrl + C`). The bot stops, and your Modal.com server sleeps after 5 minutes.

---

## 📁 Important Files and Folders

| File / Folder | What It Is For |
|---|---|
| `run.command` | Double-click this file to set up and start the bot. |
| `allowed_numbers.txt` | Put one phone number per line here. Changes work right away. |
| `knowledge/films-Daily.txt` | List of films, times, and prices (`SAMPLE` data). |
| `knowledge/posters/` | Poster images for each film. |
| `Booking/` | Saved booking `.txt` files (created when a booking finishes). |
| `Tickets/` | Saved support ticket `.txt` files (for unanswered cinema questions). |
| `modal_backend/` | Python code that runs on Modal.com. |
| `src/` | TypeScript code that connects WhatsApp on your Mac. |
| `ProjectDB/` | Small SQLite database that tracks project tasks and bug fixes. |

---

## 🧪 Run Tests (For Developers)

```bash
npm run typecheck
npm test
python3 -m unittest modal_backend/test_backend.py
python3 ProjectDB/tests_pdb.py
```

---

## ⚠️ Important Rules

- **Unofficial WhatsApp Tool:** This project uses Baileys (like WhatsApp Web), which is not an official Meta API. Only use it with trusted numbers in `allowed_numbers.txt`.
- **Keep Secrets Private:** Never share or upload `.env` or the `auth/` folder. They contain your API keys and WhatsApp login.
