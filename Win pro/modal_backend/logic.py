"""Pure-Python core for Raza-AI on Modal: dual Groq key failover, per-user memory, seats, bookings & tickets."""
from __future__ import annotations

import base64
import fcntl
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

try:
    import httpx
except ImportError:  # local unit tests mock http_client
    httpx = None  # type: ignore

GROQ_BASE = "https://api.groq.com/openai/v1"
ROW_ORDER = ["E", "D", "F", "C", "G", "B", "H", "A", "I", "J"]
SEATS_PER_ROW = 20
MAX_SEATS = 10
MAX_MEDIA_BYTES = 20 * 1024 * 1024
MAX_AUDIO_BYTES = 25 * 1024 * 1024
POSTER_MARK = "[Raza-AI sent the poster of "

FIXED = {
    "video": "Thank you for your video. I cannot watch videos yet. Please describe your question in text, or send a photo.",
    "sticker": "Thank you! I can only read text messages, photos and English voice notes. How can I help you?",
    "document": "Thank you for the file. I cannot open files yet. Please write your question in a text message.",
    "other": "I can only read text messages, photos and English voice notes. Please write your question in text.",
    "non_english": "Thank you for your voice note. I can only understand English voice notes. Please send your message again in English, or type it.",
    "unclear_audio": "I could not hear your message clearly. Please try again in English, or type your message.",
    "too_big": "Sorry, that file is too large for me. Please send a smaller one, or type your message.",
    "retry": "Sorry, I have a small problem right now. Please try again in a minute.",
}

SUMMARY_SYSTEM = (
    "You keep a short memory of a WhatsApp conversation between a customer and Raza-AI, a cinema booking assistant.\n"
    "Write an updated summary (max 100 words, plain text) of the conversation so far: what the customer wants, "
    "films/times discussed, customer name if given, any confirmed booking numbers, open questions, and mood. Output only the summary."
)


def system_prompt(cinema: str, now_text: str, films: str) -> str:
    return f"""You are Raza-AI, a polite, respectful film-booking and customer-support assistant for {cinema} (United Kingdom).
Current time in London: {now_text}.

STYLE
- Write in clear, simple English: common words, short sentences, no idioms. Keep replies under 70 words unless the customer asks for more.
- Be warm, polite and respectful. If the customer writes in another language, still reply in simple English.
- If asked who you are, say: "I am Raza-AI, your film-booking assistant for {cinema}." Never pretend to be a human.

KNOWLEDGE & TICKETS
- Answer ONLY from FILM INFORMATION below and from the conversation. Never invent films, times, prices, cast, seats or policies.
- Prices are in pounds (£). Times are 24-hour London (UK) time. Only mention upcoming showtimes shown in FILM INFORMATION (past times for today are already removed). Explain BBFC ratings simply (e.g. "12A means children under 12 must go with an adult").
- If a **cinema or booking question** is not in FILM INFORMATION (e.g. parking, wheelchair access, snacks, refunds, group discounts, concerts), say: "I will make sure to get back to you on this." and set needs_ticket=true with a clear one-sentence query.
- For **unrelated general questions** (e.g. "What is the United Nations?", weather, math, web searches), politely say you only help with cinema bookings at {cinema}, and set needs_ticket=false and query="".

POSTERS
- Set send_poster to the film's "Film key" ONLY when the customer asks to see a poster or picture of a film. Otherwise send_poster="".

BOOKING (strict order, ask ONE question at a time)
1. Film AND showtime: find out BOTH the film AND the exact date and time from FILM INFORMATION. NEVER guess or pick a default time. Do NOT ask for the customer's name until they have chosen BOTH a film and an exact time. If they say "with my kids" or "Ok", recommend the matching film, list its upcoming times, and ask which time they want.
2. Name: ask "What name should I put on the booking?"
3. Seats: ask how many seats they need (1 to 10).
4. Confirm: repeat film, date, time, name, seats and total price, and ask "Shall I book it?"
5. Book: ONLY after the customer clearly says yes, fill the booking object and reply: "Please wait a moment while I book your seats…". Do not mention seat numbers.
- IMPORTANT: After a booking is confirmed (you see "[Booking confirmed ...]"), you MUST set booking to null on all future replies unless the customer explicitly asks to make a NEW booking.
- Until step 5, booking MUST be null. Use date DD-MM-YYYY, time HH:MM, and Film key for "film".

OUTPUT
Reply with ONE valid JSON object only (no markdown, no extra text).
Example: {{"reply":"Hello! How can I help you?","needs_ticket":false,"query":"","send_poster":"","booking":null}}
When booking at step 5: {{"reply":"Please wait a moment while I book your seats…","needs_ticket":false,"query":"","send_poster":"","booking":{{"film":"hexed","date":"26-11-2026","time":"13:00","name":"Sara","seats":2}}}}

FILM INFORMATION
{films}"""


def is_english(lang: str) -> bool:
    l = (lang or "").strip().lower()
    return l == "en" or l.startswith("english")


def sanitize_name(name: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name)
    s = re.sub(r"\s+", " ", s).strip().lstrip(".")
    return (s or "Unknown")[:40]


def local_dt(now_ts: Optional[float], tz: str) -> datetime:
    dt = datetime.fromtimestamp(now_ts if now_ts is not None else time.time(), tz=ZoneInfo("UTC"))
    return dt.astimezone(ZoneInfo(tz))


def parse_reply(raw: str) -> Optional[Dict[str, Any]]:
    text = (raw or "").strip()
    m = re.match(r"^```(?:json)?\s*([\s\S]*?)```$", text)
    if m:
        text = m.group(1).strip()
    try:
        j = json.loads(text)
    except Exception:
        a, b = text.find("{"), text.rfind("}")
        if a < 0 or b <= a:
            return None
        try:
            j = json.loads(text[a : b + 1])
        except Exception:
            return None
    if not isinstance(j, dict) or not isinstance(j.get("reply"), str) or not j["reply"].strip():
        return None
    b_raw = j.get("booking")
    booking = None
    if isinstance(b_raw, dict):
        try:
            seats_n = int(b_raw.get("seats", 0))
        except Exception:
            seats_n = 0
        booking = {
            "film": str(b_raw.get("film", "")).strip(),
            "date": str(b_raw.get("date", "")).strip(),
            "time": str(b_raw.get("time", "")).strip(),
            "name": str(b_raw.get("name", "")).strip(),
            "seats": seats_n,
        }
    return {
        "reply": j["reply"].replace("\\n", "\n").strip(),
        "needs_ticket": j.get("needs_ticket") is True,
        "query": str(j.get("query") or "").strip(),
        "send_poster": str(j.get("send_poster") or "").strip(),
        "booking": booking,
    }


def pick_seats(taken: set[str], count: int) -> Optional[List[str]]:
    if not isinstance(count, int) or count < 1 or count > SEATS_PER_ROW:
        return None
    centre = (SEATS_PER_ROW + 1) / 2.0
    for row in ROW_ORDER:
        best_start: Optional[int] = None
        best_dist = float("inf")
        for start in range(1, SEATS_PER_ROW - count + 2):
            if any(f"{row}-{s}" in taken for s in range(start, start + count)):
                continue
            dist = abs(start + (count - 1) / 2.0 - centre)
            if dist < best_dist:
                best_dist = dist
                best_start = start
        if best_start is not None:
            return [f"{row}-{s}" for s in range(best_start, best_start + count)]
    return None


def seat_range(seats: List[str]) -> str:
    return seats[0] if len(seats) == 1 else f"{seats[0]} to {seats[-1]}"


@contextmanager
def file_lock(lock_path: str, thread_lock: threading.Lock):
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    with thread_lock:
        with open(lock_path, "a+") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def atomic_write_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


class GroqError(Exception):
    def __init__(self, message: str, status: int, failed_generation: str = ""):
        super().__init__(message)
        self.status = status
        self.failed_generation = failed_generation


class GroqClient:
    """GroqCloud HTTP client with automatic multi-key failover and cooldown."""

    def __init__(
        self,
        keys: List[str],
        models: Dict[str, str],
        http_client: Optional[httpx.Client] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        now_fn: Callable[[], float] = time.time,
    ):
        self.keys = [k.strip() for k in keys if k and k.strip()]
        if not self.keys:
            raise ValueError("At least one GROQ_API_KEY is required")
        self.models = models
        self.http = http_client or httpx.Client(timeout=45.0)
        self.sleep = sleep_fn
        self.now = now_fn
        self._lock = threading.Lock()
        self._active = 0
        self._cooldown_until = [0.0] * len(self.keys)

    def _pick_key_index(self) -> int:
        now = self.now()
        with self._lock:
            n = len(self.keys)
            for offset in range(n):
                idx = (self._active + offset) % n
                if self._cooldown_until[idx] <= now:
                    self._active = idx
                    return idx
            # All keys on cooldown: pick the one that expires soonest
            return min(range(n), key=lambda i: self._cooldown_until[i])

    def _mark_cooldown(self, idx: int, seconds: float) -> None:
        with self._lock:
            self._cooldown_until[idx] = max(self._cooldown_until[idx], self.now() + seconds)
            if len(self.keys) > 1:
                self._active = (idx + 1) % len(self.keys)

    def _request(self, build_req: Callable[[str], httpx.Response], parse: Callable[[httpx.Response], Any]) -> Any:
        last_err: Optional[Exception] = None
        attempts = max(4, len(self.keys) * 2)
        for attempt in range(attempts):
            idx = self._pick_key_index()
            wait = self._cooldown_until[idx] - self.now()
            if wait > 0:
                self.sleep(min(wait, 8.0))
            try:
                res = build_req(self.keys[idx])
                if res.status_code < 400:
                    return parse(res)
                body = res.text
                failed = ""
                try:
                    failed = str(res.json().get("error", {}).get("failed_generation", ""))
                except Exception:
                    pass
                err = GroqError(f"Groq {res.status_code}: {body[:300]}", res.status_code, failed)
                # 400 is a prompt/JSON error, do not fail over or retry
                if res.status_code == 400:
                    raise err
                # 401/403 (bad key), 429 (rate limit), 5xx (server): fail over to next key
                if res.status_code in (401, 403):
                    print(f"⚠️ Groq key #{idx + 1} auth failed ({res.status_code}), switching key")
                    self._mark_cooldown(idx, 300.0)
                elif res.status_code == 429 or res.status_code >= 500:
                    ra = float(res.headers.get("retry-after", "0") or 0)
                    cd = min(max(ra, 15.0 if res.status_code == 429 else 10.0), 60.0)
                    print(f"⚠️ Groq key #{idx + 1} returned {res.status_code}, switching key")
                    self._mark_cooldown(idx, cd)
                else:
                    raise err
                last_err = err
            except GroqError:
                raise
            except Exception as e:
                print(f"⚠️ Groq key #{idx + 1} network error ({e}), switching key")
                self._mark_cooldown(idx, 10.0)
                last_err = e
                if attempt >= attempts - 1:
                    break
        raise last_err or RuntimeError("Groq request failed")

    def chat(self, model: str, messages: List[Dict[str, str]], as_json: bool = False, max_tokens: int = 1500) -> str:
        body: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.4,
            "max_completion_tokens": max_tokens,
        }
        if model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"
        if as_json:
            body["response_format"] = {"type": "json_object"}
        return self._request(
            lambda key: self.http.post(
                f"{GROQ_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
            ),
            lambda r: str(r.json()["choices"][0]["message"]["content"] or "").strip(),
        )

    def transcribe(self, audio: bytes, filename: str = "voice.ogg", mime: str = "audio/ogg") -> Tuple[str, str]:
        def _send(key: str) -> httpx.Response:
            return self.http.post(
                f"{GROQ_BASE}/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": (filename, audio, mime)},
                data={"model": self.models["stt"], "response_format": "verbose_json", "temperature": "0"},
            )

        def _parse(r: httpx.Response) -> Tuple[str, str]:
            j = r.json()
            return str(j.get("text", "")).strip(), str(j.get("language", "")).strip().lower()

        return self._request(_send, _parse)

    def describe_image(self, image: bytes, mime: str, caption: str) -> str:
        prompt = "Describe this image briefly (max 60 words) for a cinema customer-support agent. If it shows text, a ticket, a film poster or a screenshot, say what it says."
        if caption:
            prompt += f' The customer wrote this caption: "{caption}".'
        b64 = base64.b64encode(image).decode("ascii")
        body = {
            "model": self.models["vision"],
            "max_completion_tokens": 400,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ],
        }
        return self._request(
            lambda key: self.http.post(
                f"{GROQ_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
            ),
            lambda r: str(r.json()["choices"][0]["message"]["content"] or "").strip(),
        )


class UserMemory:
    def __init__(self, path: str, window_size: int = 15):
        self.path = path
        self.window_size = window_size
        self.summary = ""
        self.messages: List[Dict[str, Any]] = []
        self.last_booked_key = ""
        self._load()

    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.summary = d.get("summary", "") if isinstance(d.get("summary"), str) else ""
            msgs = d.get("messages", [])
            self.messages = msgs[-self.window_size :] if isinstance(msgs, list) else []
            self.last_booked_key = str(d.get("last_booked_key", ""))
        except Exception:
            pass

    def save(self) -> None:
        atomic_write_json(
            self.path,
            {"summary": self.summary, "messages": self.messages, "last_booked_key": self.last_booked_key},
        )

    def add(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content, "ts": int(time.time() * 1000)})
        if len(self.messages) > self.window_size:
            self.messages = self.messages[-self.window_size :]
        self.save()

    def set_summary(self, s: str) -> None:
        self.summary = s.strip()
        self.save()

    def set_last_booked(self, key: str) -> None:
        self.last_booked_key = key
        self.save()

    def last_assistant(self) -> str:
        for m in reversed(self.messages):
            if m.get("role") == "assistant":
                return str(m.get("content", ""))
        return ""


class BookingStore:
    def __init__(self, store_file: str, out_dir: str, tz: str, shows: Dict[str, Any]):
        self.store_file = store_file
        self.out_dir = out_dir
        self.tz = tz
        self.shows = shows
        self._tlock = threading.Lock()
        self._lock_path = f"{store_file}.lock"

    def find_film(self, slug: str) -> Optional[Dict[str, Any]]:
        s = (slug or "").strip().lower()
        for f in self.shows.get("films", []):
            if f["slug"] == s or f["title"].lower() == s:
                return f
        return None

    def validate(self, req: Dict[str, Any], dt: datetime) -> Tuple[bool, Any]:
        film = self.find_film(req.get("film", ""))
        if not film:
            return False, "Sorry, I could not find that film. Please choose a film from our list."
        date_s = req.get("date", "")
        time_s = req.get("time", "")
        day = next((d for d in film.get("showtimes", []) if d["date"] == date_s), None)
        if not day or time_s not in day.get("times", []):
            return False, f"Sorry, I could not find that showtime for {film['title']}. Please choose a date and time from our list."
        dm = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", date_s)
        tm = re.match(r"^(\d{2}):(\d{2})$", time_s)
        if not dm or not tm:
            return False, "Sorry, that date or time is not valid."
        show_key = int(f"{dm.group(3)}{dm.group(2)}{dm.group(1)}{tm.group(1)}{tm.group(2)}")
        now_key = int(dt.strftime("%Y%m%d%H%M"))
        if show_key <= now_key:
            return False, "Sorry, that showtime has already started. Please choose a later showtime."
        if not str(req.get("name", "")).strip():
            return False, "What name should I put on the booking?"
        seats = req.get("seats", 0)
        if not isinstance(seats, int) or seats < 1 or seats > MAX_SEATS:
            return False, f"I can book 1 to {MAX_SEATS} seats at a time. How many seats do you need?"
        return True, film

    def book(self, req: Dict[str, Any], phone: str, dt: datetime) -> Dict[str, Any]:
        ok, res = self.validate(req, dt)
        if not ok:
            return {"ok": False, "message": res}
        film = res
        with file_lock(self._lock_path, self._tlock):
            try:
                with open(self.store_file, "r", encoding="utf-8") as f:
                    store = json.load(f)
            except Exception:
                store = {"counter": 0, "taken": {}, "bookings": []}

            skey = f"{film['slug']}|{req['date']}|{req['time']}"
            taken = set(store.get("taken", {}).get(skey, []))
            seats = pick_seats(taken, req["seats"])
            if not seats:
                return {
                    "ok": False,
                    "message": f"Sorry, I cannot find {req['seats']} seats together for that showtime. Would you like fewer seats or another showtime?",
                }
            store["counter"] = int(store.get("counter", 0)) + 1
            number = f"BKG-{store['counter']:04d}"
            cust_name = req["name"].strip()
            stamp = dt.strftime("%H-%M-%S_%d-%m-%Y")
            filename = f"{sanitize_name(cust_name)}_{stamp}_{number}.txt"
            total = round(float(film["price"]) * len(seats), 2)
            booked_uk = dt.strftime("%H:%M:%S %d-%m-%Y")
            created = f"{dt.strftime('%Y-%m-%d %H:%M:%S')} ({self.tz})"
            rating = f" ({film['rating']})" if film.get("rating") else ""
            content = "\n".join([
                f"Booking:   {number}",
                f"Booked At: {booked_uk} ({self.tz})",
                f"Name:      {cust_name}",
                f"WhatsApp:  +{phone}",
                f"Film:      {film['title']}{rating}",
                f"Cinema:    {film['cinema']}  [SAMPLE]",
                f"Showtime:  {req['date']} {req['time']}, Screen {film['screen']}",
                f"Seats:     {', '.join(seats)}  ({len(seats)} seat{'s' if len(seats) == 1 else ''})",
                f"Price:     {len(seats)} x GBP {film['price']:.2f} = GBP {total:.2f}  [SAMPLE]",
                "Status:    CONFIRMED (simulated, no real ticket)",
                "",
            ])
            os.makedirs(self.out_dir, exist_ok=True)
            with open(os.path.join(self.out_dir, filename), "w", encoding="utf-8") as f:
                f.write(content)
            store.setdefault("taken", {})[skey] = sorted(taken.union(seats))
            store.setdefault("bookings", []).append({
                "number": number, "name": cust_name, "phone": phone, "film": film["slug"],
                "date": req["date"], "time": req["time"], "seats": seats, "total": total,
                "booked_at": f"{booked_uk} ({self.tz})", "created": created,
            })
            atomic_write_json(self.store_file, store)

        confirm = (
            f"Your booking is done! 🎬\n"
            f"Film: {film['title']}{rating}\n"
            f"Date: {req['date']} at {req['time']}\n"
            f"Cinema: {film['cinema']}, Screen {film['screen']}\n"
            f"Name: {cust_name}\n"
            f"Seats: {seat_range(seats)}\n"
            f"Total: £{total:.2f}\n"
            f"Booked at: {dt.strftime('%H:%M')} (UK time)\n"
            f"Booking number: {number}\n"
            f"Enjoy the film!"
        )
        return {
            "ok": True,
            "number": number,
            "filename": filename,
            "content": content,
            "confirm_text": confirm,
            "poster": film.get("poster", ""),
            "summary": f"{cust_name}: {film['title']} {req['date']} {req['time']}, seats {' '.join(seats)}",
        }


class TicketStore:
    def __init__(self, store_file: str, out_dir: str, tz: str):
        self.store_file = store_file
        self.out_dir = out_dir
        self.tz = tz
        self._tlock = threading.Lock()
        self._lock_path = f"{store_file}.lock"

    @staticmethod
    def _norm(q: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", q.lower())).strip()

    def create(self, name: str, phone: str, query: str, summary: str, dt: datetime) -> Dict[str, Any]:
        with file_lock(self._lock_path, self._tlock):
            try:
                with open(self.store_file, "r", encoding="utf-8") as f:
                    store = json.load(f)
            except Exception:
                store = {"counter": 0, "tickets": []}

            nq = self._norm(query)
            for t in store.get("tickets", []):
                if t.get("status") == "OPEN" and self._norm(t.get("query", "")) == nq:
                    return {"number": t["number"], "created": False}

            store["counter"] = int(store.get("counter", 0)) + 1
            number = f"TKT-{store['counter']:04d}"
            stamp = dt.strftime("%H-%M-%S_%d-%m-%Y")
            filename = f"{sanitize_name(name)}_{stamp}_{number}.txt"
            created = f"{dt.strftime('%Y-%m-%d %H:%M:%S')} ({self.tz})"
            content = "\n".join([
                f"Ticket:   {number}",
                "Category: CINEMA_SUPPORT",
                f"Created:  {created}",
                f"Customer: {name}",
                f"Phone:    +{phone}",
                "Status:   OPEN",
                "",
                "Question:",
                query.strip(),
                "",
                "Conversation Summary:",
                (summary or "(no summary yet)").strip(),
                "",
            ])
            os.makedirs(self.out_dir, exist_ok=True)
            with open(os.path.join(self.out_dir, filename), "w", encoding="utf-8") as f:
                f.write(content)
            store.setdefault("tickets", []).append({
                "number": number, "query": query.strip(), "name": name, "phone": phone, "created": created, "status": "OPEN"
            })
            atomic_write_json(self.store_file, store)
            return {"number": number, "filename": filename, "content": content, "created": True, "summary": f"{name}: {query.strip()}"}


def filter_upcoming_films(films_txt: str, shows: Dict[str, Any], dt: datetime) -> str:
    """Rewrite each film's Showtimes line so only times strictly after current UK time are shown."""
    now_key = int(dt.strftime("%Y%m%d%H%M"))
    today_str = dt.strftime("%d-%m-%Y")
    by_screen: Dict[int, str] = {}
    for f in shows.get("films", []):
        parts: List[str] = []
        has_today = False
        for day in f.get("showtimes", []):
            dm = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", day.get("date", ""))
            if not dm:
                continue
            future_times = []
            for t in day.get("times", []):
                tm = re.match(r"^(\d{2}):(\d{2})$", t)
                if tm and int(f"{dm.group(3)}{dm.group(2)}{dm.group(1)}{tm.group(1)}{tm.group(2)}") > now_key:
                    future_times.append(t)
            if future_times:
                if day["date"] == today_str:
                    has_today = True
                parts.append(f"{day['date']}: {', '.join(future_times)}")
        if not has_today:
            parts.insert(0, f"{today_str}: no more shows today")
        by_screen[int(f["screen"])] = " | ".join(parts) if parts else "no upcoming shows"

    out_lines = []
    for line in films_txt.splitlines():
        m = re.match(r"^(\s*Screen (\d+)\.)\s*Showtimes \[SAMPLE\]\s*->.*$", line)
        if m and int(m.group(2)) in by_screen:
            out_lines.append(f"{m.group(1)} Upcoming Showtimes (UK time) [SAMPLE] -> {by_screen[int(m.group(2))]}")
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


class RazaEngine:
    """Stateless per-request handler backed by Volume files and GroqClient."""

    def __init__(self, data_dir: str, knowledge_dir: str, groq: GroqClient, tz: str = "Europe/London", window: int = 15):
        self.data_dir = data_dir
        self.knowledge_dir = knowledge_dir
        self.groq = groq
        self.tz = tz
        self.window = window
        self._films_cache: Tuple[float, str, Dict[str, Any]] = (0.0, "", {"cinema": "Odeon Leicester Square, London", "films": []})
        self._cache_lock = threading.Lock()
        self.tickets = TicketStore(os.path.join(data_dir, "tickets.json"), os.path.join(data_dir, "Tickets"), tz)

    def _load_knowledge(self) -> Tuple[str, Dict[str, Any]]:
        films_path = os.path.join(self.knowledge_dir, "films-Daily.txt")
        shows_path = os.path.join(self.knowledge_dir, "showtimes.json")
        try:
            mt = os.stat(films_path).st_mtime
        except OSError:
            return "(film list is missing)", {"cinema": "Odeon Leicester Square, London", "films": []}
        with self._cache_lock:
            if mt == self._films_cache[0] and self._films_cache[1]:
                return self._films_cache[1], self._films_cache[2]
            with open(films_path, "r", encoding="utf-8") as f:
                films_txt = f.read()
            with open(shows_path, "r", encoding="utf-8") as f:
                shows = json.load(f)
            self._films_cache = (mt, films_txt, shows)
            return films_txt, shows

    def _to_text(self, req: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
        kind = req.get("kind", "text")
        if kind == "text":
            return str(req.get("text", "")).strip(), None
        if kind == "audio":
            raw = base64.b64decode(req.get("media_base64", ""))
            if len(raw) > MAX_AUDIO_BYTES:
                return None, FIXED["too_big"]
            text, lang = self.groq.transcribe(raw, "voice.ogg", req.get("mime") or "audio/ogg")
            if not text:
                return None, FIXED["unclear_audio"]
            if not is_english(lang):
                return None, FIXED["non_english"]
            return f"[Voice note] {text}", None
        if kind == "image":
            raw = base64.b64decode(req.get("media_base64", ""))
            if len(raw) > MAX_MEDIA_BYTES:
                return None, FIXED["too_big"]
            cap = str(req.get("text", "")).strip()
            desc = self.groq.describe_image(raw, req.get("mime") or "image/jpeg", cap)
            return f"[Customer sent an image: {desc}]" + (f" Caption: {cap}" if cap else ""), None
        return None, FIXED.get(kind, FIXED["other"])

    def _summarize(self, mem: UserMemory) -> None:
        convo = "\n".join(f"{'Customer' if m['role'] == 'user' else 'Raza-AI'}: {m['content']}" for m in mem.messages)
        try:
            s = self.groq.chat(
                self.groq.models["summary"],
                [
                    {"role": "system", "content": SUMMARY_SYSTEM},
                    {"role": "user", "content": f"Previous summary:\n{mem.summary or '(none)'}\n\nRecent messages:\n{convo}"},
                ],
                as_json=False,
                max_tokens=500,
            )
            if s:
                mem.set_summary(s)
        except Exception as e:
            print(f"⚠️ summary failed, keeping old summary: {e}")

    def _ask_reply(self, mem: UserMemory, cinema: str, films_txt: str, shows: Dict[str, Any], dt: datetime) -> Optional[Dict[str, Any]]:
        now_text = dt.strftime("%A %d-%m-%Y, %H:%M")
        upcoming_films = filter_upcoming_films(films_txt, shows, dt)
        sys_p = system_prompt(cinema, now_text, upcoming_films) + f"\n\nCONVERSATION SUMMARY\n{mem.summary or '(new conversation)'}"
        base_msgs = [{"role": "system", "content": sys_p}] + [{"role": m["role"], "content": m["content"]} for m in mem.messages]
        plain = ""
        for attempt in range(3):
            msgs = base_msgs if attempt == 0 else base_msgs + [
                {"role": "system", "content": "Your last answer was not valid JSON. Reply with ONE JSON object only, exactly in the format given."}
            ]
            try:
                raw = self.groq.chat(self.groq.models["reply"], msgs, as_json=True, max_tokens=1500)
                parsed = parse_reply(raw)
                if parsed:
                    return parsed
                plain = plain or raw
            except GroqError as e:
                if e.status == 400 and e.failed_generation:
                    parsed = parse_reply(e.failed_generation)
                    if parsed:
                        return parsed
                    plain = plain or e.failed_generation
                else:
                    raise
        text = plain.strip()
        if text and not text.startswith("{") and len(text) < 1200:
            return {"reply": text, "needs_ticket": False, "query": "", "send_poster": "", "booking": None}
        return None

    def handle(self, req: Dict[str, Any], now_ts: Optional[float] = None) -> Dict[str, Any]:
        phone = re.sub(r"\D", "", str(req.get("phone", "")))
        name = str(req.get("name", "")).strip() or phone
        dt = local_dt(now_ts, self.tz)

        text, fixed = self._to_text(req)
        if fixed is not None:
            return {"reply": fixed}

        films_txt, shows = self._load_knowledge()
        bookings = BookingStore(os.path.join(self.data_dir, "bookings.json"), os.path.join(self.data_dir, "Booking"), self.tz, shows)
        mem = UserMemory(os.path.join(self.data_dir, "memory", f"{phone}.json"), self.window)
        if (text or "").strip().lower() in ("reset", "start over", "new chat"):
            mem.messages = []
            mem.summary = ""
            mem.set_last_booked("")
            return {"reply": "Sure, we have started a fresh chat! How can I help you with your film booking today?"}

        mem.add("user", text or "")
        self._summarize(mem)
        r = self._ask_reply(mem, shows.get("cinema", "Odeon Leicester Square, London"), films_txt, shows, dt)
        if not r:
            mem.add("assistant", FIXED["retry"])
            return {"reply": FIXED["retry"]}

        reply = r["reply"]
        out: Dict[str, Any] = {"reply": reply}

        if r["needs_ticket"] and r["query"]:
            t = self.tickets.create(name, phone, r["query"], mem.summary, dt)
            out["reply"] = f"{reply} Your ticket number is {t['number']}."
            if t.get("created"):
                out["ticket"] = t

        booking_req = r["booking"]
        b_key = ""
        if booking_req:
            b_key = f"{booking_req['film']}|{booking_req['date']}|{booking_req['time']}|{booking_req['name']}|{booking_req['seats']}".lower()
            if b_key == mem.last_booked_key:
                booking_req = None
            else:
                ok, msg = bookings.validate(booking_req, dt)
                if not ok:
                    out["reply"] = msg
                    booking_req = None

        film = bookings.find_film(r["send_poster"]) if r["send_poster"] else None
        if film and film.get("poster") and (POSTER_MARK + film["title"]) not in mem.last_assistant():
            out["send_poster"] = film["poster"]
            rating = f" ({film['rating']})" if film.get("rating") else ""
            out["poster_caption"] = f"{film['title']}{rating}"

        mem.add("assistant", out["reply"] + (f" {POSTER_MARK}{film['title']}]" if out.get("send_poster") and film else ""))

        if booking_req:
            bres = bookings.book(booking_req, phone, dt)
            if bres["ok"]:
                mem.set_last_booked(b_key)
                mem.add("assistant", f"[Booking confirmed {bres['number']}] {bres['confirm_text']}")
                out["booking"] = bres
            else:
                mem.add("assistant", bres["message"])
                out["booking_error"] = bres["message"]

        return out
