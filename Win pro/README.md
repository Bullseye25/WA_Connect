<div align="center">

# 🎬 WA_Connect — Raza-AI (Windows Edition)

**A WhatsApp film-booking assistant for Windows powered by Modal.com and GroqCloud**

</div>

> [!NOTE]
> **MVP Notice:** This project is an **MVP (demo)**. It shows how a WhatsApp CRM tool for booking film tickets works. All showtimes, prices (`£`), and booking tickets (`Booking/*.txt`) are **fake/example data**. No real cinema tickets are bought.

---

## 🚀 Step-by-Step Guide to Get Started (Windows)

### Step 1: Get Your Free Accounts and Keys
1. Create a free account at **[Modal.com](https://modal.com)**.
2. Create a free API key at **[GroqCloud (console.groq.com)](https://console.groq.com)**.
   - *(Optional)* Create a second Groq key as a backup.

### Step 2: Open `Win pro` and Double-Click `run.bat`
1. Open the **`Win pro`** folder.
2. Double-click **`run.bat`**.

`run.bat` automatically handles everything:
1. **Installs Tools:** Installs **Node.js** and the **Modal SDK** if they are missing.
2. **Modal Login:** Opens your browser to log in to your **Modal.com** account (first time only).
3. **Groq API Key:** Asks for your GroqCloud API key (and optional backup key).
4. **Phone Numbers:** Asks for the WhatsApp phone number(s) the bot should answer (saved in `allowed_numbers.txt`).
5. **Cloud Setup:** Uploads the film list and posters to your Modal.com account and starts the server.
6. **Keeps Windows Awake:** Stops your PC from sleeping while the window is open. When you close the window, Modal sleeps after ~5 minutes (\$0 cost).

### Step 3: Connect Your WhatsApp
1. A **QR code** appears in the window.
2. On your phone, open **WhatsApp → Settings → Linked Devices → Link a Device** and scan it.
3. Next time you open `run.bat`, it will ask if you want to keep your current WhatsApp number or connect a new one.

---

## 📱 Add or Remove Numbers & Keys
- **Allowed Numbers:** Edit `allowed_numbers.txt` (one number per line with country code). Changes work right away without restarting.
- **GroqCloud Keys:** Edit `GROQ_API_KEY` and `GROQ_API_KEY_2` in `.env`, then restart `run.bat`.

---

## 🧪 Run Tests
```powershell
npm run typecheck
npm test
python -m unittest modal_backend/test_backend.py
```
