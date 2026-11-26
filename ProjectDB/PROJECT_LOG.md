# Project Log

_Generated 2026-11-26 18:30:34_

**Status:** done: 23

## Open items

_none_

## Completed

- #1 [feature] **Project scaffold, run.command, .env** (done, infra) 
- #2 [feature] **WhatsApp connection (Baileys) + sender filter** (done, whatsapp) 
- #3 [feature] **Memory: 15-msg buffer + summary call** (done, memory) 
- #4 [feature] **Groq client: summarize, reply JSON, whisper, vision** (done, groq) 
- #5 [feature] **Media handling: voice (English only), images, unsupported** (done, media) 
- #6 [feature] **Films-Daily.txt + posters (TMDB)** (done, knowledge) 
- #7 [feature] **Booking: seat picker + Booking files** (done, booking) 
- #8 [feature] **Tickets for unanswered questions + notifications** (done, tickets) 
- #9 [task] **Tests and verification** (done, qa) 
- #10 [task] **README and walkthrough** (done, docs) 
- #11 [bug] **Groq 400 json_validate_failed when model answers in plain text** (done, groq) 
- #12 [bug] **Model reply contained literal backslash-n** (done, groq) 
- #13 [bug] **Failed turns left user message without assistant reply in memory** (done, memory) 
- #14 [bug] **Llama models from plan not available on this Groq key** (done, groq) 
- #15 [bug] **Duplicate booking triggered on Thank you** (done, booking) 
- #16 [bug] **Model guessed 15:30 showtime when user had not picked a time** (done, groq) 
- #17 [bug] **Off-topic general questions created support tickets** (done, tickets) 
- #18 [feature] **Editable allowed_numbers.txt with hot-reload** (done, whatsapp) 
- #19 [feature] **Modal.com backend (CPU-only, Volume, dual Groq key failover)** (done, modal) 
- #20 [feature] **Lean Mac bridge with per-user parallel queues & keep-alive** (done, whatsapp) 
- #21 [task] **Cleanup old local AI code & verify Modal live deployment** (done, infra) 
- #22 [feature] **Turnkey run.command onboarding + MVP banner** (done, infra) 
- #23 [feature] **Windows version in Win pro/ (run.bat, run.ps1, Windows notifications)** (done, infra) 

## Bugs and fixes

- #11 **Groq 400 json_validate_failed when model answers in plain text** [done]
  - Steps: Ask 'Tell me about the horror film' in live check
  - Cause: gpt-oss in JSON mode sometimes writes plain text; Groq rejects the request, bot sent error fallback
  - Fix: Catch 400 failed_generation: parse it, retry up to 3 times, else use the plain text as reply
- #12 **Model reply contained literal backslash-n** [done]
  - Steps: Live check: ticket reply
  - Cause: Model double-escaped newlines in JSON string
  - Fix: parseReply converts literal \n to real newlines
- #13 **Failed turns left user message without assistant reply in memory** [done]
  - Steps: Force model error
  - Cause: Fallback message not stored
  - Fix: Store fallback reply in memory
- #14 **Llama models from plan not available on this Groq key** [done]
  - Steps: GET /models
  - Cause: Account lists gpt-oss-120b/20b, qwen3.8-27b, whisper only
  - Fix: Use openai/gpt-oss-120b (reply), gpt-oss-20b (summary), qwen/qwen3.8-27b (vision), whisper-large-v3-turbo
- #15 **Duplicate booking triggered on Thank you** [done]
  - Steps: User said Thank you after BKG-0001
  - Cause: Model repeated booking object; no duplicate guard in Bot
  - Fix: Added lastBookedKey guard in Bot and explicit prompt rule
- #16 **Model guessed 15:30 showtime when user had not picked a time** [done]
  - Steps: User said Ok, name, 4 seats
  - Cause: Prompt allowed moving to name/seats before exact time was chosen
  - Fix: Strict step 1 rule + JSON example in prompts.ts
- #17 **Off-topic general questions created support tickets** [done]
  - Steps: User asked What is United Nations?
  - Cause: Prompt created ticket for any unknown info
  - Fix: Restrict tickets to cinema/booking questions only

## Recent changes

- 2026-11-26 18:30:34: Created self-contained Windows edition in Win pro/ with run.bat/run.ps1 auto-setup, PowerShell notifications, and Windows Baileys profile (Win pro/*)
- 2026-11-26 18:03:55: Removed extra 1.5-3s sleep on replies, tightened booking step 1 prompt, and added reset/new chat memory command (src/index.ts,modal_backend/logic.py)
- 2026-11-26 16:38:37: Simplified run.command prompt (keep current vs new WhatsApp number) and added voice/ignored-message diagnostic logging in bridge (run.command,src/index.ts)
- 2026-11-26 16:24:41: Filter out past UK showtimes before prompting LLM and save explicit UK booking timestamp in Booking files (modal_backend/logic.py,modal_backend/test_backend.py)
- 2026-11-26 15:48:43: Rewrote README.md in simple English with step-by-step getting started guide and MVP notice (README.md)
- 2026-11-26 15:47:20: Made run.command turnkey (auto-install Node/Modal SDK, Modal login, .env wizard, interactive allowed_numbers.txt, MVP summary banner) and git-ignored personal allowed_numbers.txt (run.command,README.md,.gitignore,allowed_numbers.example.txt)
- 2026-11-26 15:31:11: Created modern README.md and initialized git repository on branch main (README.md,.gitignore)
- 2026-11-26 11:43:19: Prompt in run.command to discard old WhatsApp auth and show a new QR code (run.command)
- 2026-11-26 11:31:22: Attach film poster image to booking confirmation message and verify all 5 posters (modal_backend/logic.py,src/modalClient.ts,src/index.ts,modal_backend/test_backend.py,tests/basics.test.ts)
- 2026-11-26 11:30:12: Migrated AI/Groq/memory/booking/tickets to Modal.com (CPU-only 0.25 vCPU, Volume, dual Groq key failover), added allowed_numbers.txt, per-user parallel queues, and keep-alive (modal_backend/*,src/*,allowed_numbers.txt,run.command,README.md)
- 2026-11-26 11:12:00: Improved prompt rules (no time guessing, no off-topic tickets, JSON example), added duplicate-booking guard, and added voice/ignored-message logging (src/prompts.ts,src/bot.ts,src/filter.ts,src/index.ts,src/tickets.ts,tests/bot.test.ts)
- 2026-11-26 10:40:43: Fetched 5 UK films + posters from TMDB (Hexed, Hunger Games Sunrise on the Reaping, Focker In-Law, Clayface, You Can See Everything) (knowledge/*,scripts/fetch_posters.py)
- 2026-11-26 10:40:42: Core bot built: Baileys 7.0.0-rc14 listener, filter, memory, Groq client, media, bookings, tickets, notifications, posters (src/*,knowledge/*,run.command)
- 2026-11-26 10:31:54: Created ProjectDB (schema, CLI, tests); installed Node v26.13.1 to ~/.local/node because Homebrew is missing (ProjectDB/*)

## Session summaries

- 2026-11-26 11:30:13: Migrated WA_Connect heavy lifting to Modal.com with dual Groq key failover, allowed_numbers.txt, per-user parallel queues, keep-alive while CLI open (zsh when closed), and cleaned up local codebase.
- 2026-11-26 10:46:18: Built WA_Connect (Raza-AI WhatsApp film-booking assistant), ProjectDB tracker, TMDB UK film data & posters, and verified with unit + live Groq tests.
