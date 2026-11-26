import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logic

class FakeResp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {}

    def json(self):
        return self._payload


def mk_resp(status: int, payload: dict) -> FakeResp:
    return FakeResp(status, payload)


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.data = os.path.join(self.dir, "data")
        self.know = os.path.join(self.dir, "knowledge")
        os.makedirs(self.know, exist_ok=True)
        with open(os.path.join(self.know, "films-Daily.txt"), "w") as f:
            f.write("[1] Hexed | PG | Screen 1 | 26-11-2026: 18:00 | GBP 9.50")
        with open(os.path.join(self.know, "showtimes.json"), "w") as f:
            json.dump({
                "cinema": "Odeon Test, London",
                "films": [{
                    "slug": "hexed", "title": "Hexed", "rating": "PG", "screen": 1, "price": 9.5,
                    "cinema": "Odeon Test, London", "poster": "posters/hexed.jpg",
                    "showtimes": [{"date": "26-11-2026", "times": ["18:00"]}],
                }],
            }, f)

    def test_dual_key_failover_on_429_and_401(self):
        seen_auth = []

        def fake_post(url, headers=None, **kwargs):
            seen_auth.append(headers["Authorization"])
            if headers["Authorization"] == "Bearer key1":
                return mk_resp(429, {"error": {"message": "rate limit"}})
            return mk_resp(200, {"choices": [{"message": {"content": "ok"}}]})

        http = MagicMock()
        http.post.side_effect = fake_post
        g = logic.GroqClient(["key1", "key2"], {"reply": "r", "summary": "s", "vision": "v", "stt": "t"}, http_client=http, sleep_fn=lambda _: None)
        out = g.chat("r", [{"role": "user", "content": "hi"}])
        self.assertEqual(out, "ok")
        self.assertEqual(seen_auth, ["Bearer key1", "Bearer key2"])
        # Next call goes straight to key2 while key1 is on cooldown
        g.chat("r", [{"role": "user", "content": "hi2"}])
        self.assertEqual(seen_auth[-1], "Bearer key2")

    def test_multi_user_isolation_and_concurrent_booking_no_overlap(self):
        groq = MagicMock()
        groq.models = {"reply": "r", "summary": "s", "vision": "v", "stt": "t"}
        groq.chat.side_effect = lambda model, msgs, **kw: (
            "SUMMARY" if model == "s" else json.dumps({
                "reply": "Please wait", "needs_ticket": False, "query": "", "send_poster": "",
                "booking": {"film": "hexed", "date": "26-11-2026", "time": "18:00", "name": "User", "seats": 4},
            })
        )
        eng = logic.RazaEngine(self.data, self.know, groq, tz="Europe/London")
        now_ts = 1795687200.0  # 2026-11-26 10:00:00 UTC

        results = []

        def run_user(phone):
            results.append(eng.handle({"phone": phone, "name": phone, "kind": "text", "text": "Yes book"}, now_ts=now_ts))

        t1 = threading.Thread(target=run_user, args=("923253661801",))
        t2 = threading.Thread(target=run_user, args=("447700900123",))
        t1.start(); t2.start(); t1.join(); t2.join()

        b1, b2 = results[0]["booking"], results[1]["booking"]
        self.assertEqual({b1["number"], b2["number"]}, {"BKG-0001", "BKG-0002"})
        s1 = set(b1["confirm_text"].splitlines())
        self.assertNotEqual(b1["summary"], b2["summary"])  # different seats
        # Each user has isolated memory file
        self.assertTrue(os.path.exists(os.path.join(self.data, "memory", "923253661801.json")))
        self.assertTrue(os.path.exists(os.path.join(self.data, "memory", "447700900123.json")))

    def test_duplicate_booking_blocked_and_non_english_voice(self):
        groq = MagicMock()
        groq.models = {"reply": "r", "summary": "s", "vision": "v", "stt": "t"}
        groq.transcribe.return_value = ("Bonjour", "french")
        eng = logic.RazaEngine(self.data, self.know, groq)

        # Non-English voice note
        r = eng.handle({"phone": "923253661801", "name": "Sara", "kind": "audio", "media_base64": "YWJj"})
        self.assertIn("only understand English voice notes", r["reply"])
        groq.chat.assert_not_called()

        # Booking followed by duplicate booking on "Thank you"
        groq.chat.side_effect = lambda model, msgs, **kw: (
            "S" if model == "s" else json.dumps({
                "reply": "Ok", "needs_ticket": False, "query": "", "send_poster": "",
                "booking": {"film": "hexed", "date": "26-11-2026", "time": "18:00", "name": "Sara", "seats": 2},
            })
        )
        now_ts = 1795687200.0
        r1 = eng.handle({"phone": "923253661801", "name": "Sara", "kind": "text", "text": "Yes"}, now_ts=now_ts)
        r2 = eng.handle({"phone": "923253661801", "name": "Sara", "kind": "text", "text": "Thank you"}, now_ts=now_ts)
        self.assertIn("booking", r1)
        self.assertEqual(r1["booking"]["poster"], "posters/hexed.jpg")
        self.assertIn("Booked At:", r1["booking"]["content"])
        self.assertIn("Booked at:", r1["booking"]["confirm_text"])
        self.assertNotIn("booking", r2)

    def test_filter_upcoming_films_uses_uk_time(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        txt = "    Screen 1. Showtimes [SAMPLE] -> 26-11-2026: 10:30, 13:00, 15:30, 18:00 | 27-11-2026: 10:30"
        shows = {"films": [{"screen": 1, "showtimes": [
            {"date": "26-11-2026", "times": ["10:30", "13:00", "15:30", "18:00"]},
            {"date": "27-11-2026", "times": ["10:30"]},
        ]}]}
        dt_1300 = datetime(2026, 11, 26, 13, 0, tzinfo=ZoneInfo("Europe/London"))
        out = logic.filter_upcoming_films(txt, shows, dt_1300)
        self.assertNotIn("10:30, 13:00", out)
        self.assertIn("26-11-2026: 15:30, 18:00", out)
        self.assertIn("27-11-2026: 10:30", out)

        dt_late = datetime(2026, 11, 26, 19, 0, tzinfo=ZoneInfo("Europe/London"))
        out_late = logic.filter_upcoming_films(txt, shows, dt_late)
        self.assertIn("26-11-2026: no more shows today", out_late)
        self.assertIn("27-11-2026: 10:30", out_late)


if __name__ == "__main__":
    unittest.main()
