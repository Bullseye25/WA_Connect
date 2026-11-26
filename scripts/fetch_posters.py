#!/usr/bin/env python3
"""Fetch film facts + posters from TMDB (UK) and generate knowledge/films-Daily.txt and knowledge/showtimes.json.

Film facts (cast, plot, release date, rating, runtime) come from TMDB. Showtimes and prices are SAMPLE data.
Reads TMDB_API_KEY from .env. Run: python3 scripts/fetch_posters.py
"""
import json
import os
import re
import urllib.request
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOW = os.path.join(ROOT, "knowledge")
POSTERS = os.path.join(KNOW, "posters")

FILMS = [  # (tmdb id, category label, kids, price GBP, screen, slug)
    (1538497, "Animation (Kids)", True, 9.50, 1, "hexed"),
    (1300968, "Action", False, 13.50, 2, "the-hunger-games-sunrise-on-the-reaping"),
    (1400336, "Comedy", False, 12.50, 3, "focker-in-law"),
    (1400940, "Horror", False, 12.50, 4, "clayface"),
    (1765072, "Documentary", False, 10.50, 5, "you-can-see-everything"),
]
TIMES = {1: ["10:30", "13:00", "15:30", "18:00"], 2: ["12:00", "15:00", "18:30", "21:00"],
         3: ["11:30", "14:00", "16:30", "19:00", "21:30"], 4: ["14:30", "17:00", "19:30", "22:00"],
         5: ["12:30", "15:00", "17:30", "20:00"]}
DAYS = 5
START = date(2026, 11, 26)
CINEMA = "Odeon Leicester Square, London"


def env():
    out = {}
    with open(os.path.join(ROOT, ".env")) as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                out[k] = v
    return out


def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()


def main():
    key = env()["TMDB_API_KEY"]
    os.makedirs(POSTERS, exist_ok=True)
    base = "https://api.themoviedb.org/3/movie/%d?language=en-GB&append_to_response=credits,release_dates&api_key=" + key
    lines = ["=== FILMS-DAILY (updated: %s, UK / London) ===" % date.today().strftime("%d-%m-%Y"),
             "Cinema: %s [SAMPLE: times, prices and screens are example data]" % CINEMA,
             "Age ratings are BBFC: U, PG, 12A, 15, 18. Prices are in GBP. Times are 24-hour, London time.", ""]
    showtimes = []
    for n, (tid, label, kids, price, screen, slug) in enumerate(FILMS, 1):
        d = json.loads(get(base % tid))
        cert = ""
        for c in d.get("release_dates", {}).get("results", []):
            if c["iso_3166_1"] == "GB":
                for r in c["release_dates"]:
                    if r.get("certification"):
                        cert = r["certification"]
                        break
        cast = ", ".join(p["name"] for p in d["credits"]["cast"][:5]) or "not listed"
        director = ", ".join(p["name"] for p in d["credits"]["crew"] if p["job"] == "Director") or "not listed"
        rel = d.get("release_date", "")
        rel_uk = "-".join(reversed(rel.split("-"))) if rel else "unknown"
        poster_file = ""
        if d.get("poster_path"):
            img = get("https://image.tmdb.org/t/p/w500" + d["poster_path"])
            poster_file = "posters/%s.jpg" % slug
            with open(os.path.join(KNOW, poster_file), "wb") as f:
                f.write(img)
            assert img[:2] == b"\xff\xd8", "poster is not a JPEG: " + slug
        days = [START + timedelta(days=i) for i in range(DAYS)]
        st = " | ".join("%s: %s" % (x.strftime("%d-%m-%Y"), ", ".join(TIMES[screen])) for x in days)
        lines += [
            "[%d] %s | %s | %s | Language: %s" % (n, d["title"], label, cert or "rating not listed", (d.get("original_language") or "en").upper()),
            "    Film key: %s" % slug,
            "    Released (UK): %s   Runtime: %s min   Director: %s" % (rel_uk, d.get("runtime") or "?", director),
            "    Genres: %s" % ", ".join(g["name"] for g in d.get("genres", [])),
            "    Cast: %s" % cast,
            "    About: %s" % re.sub(r"\s+", " ", d.get("overview") or "No description."),
            "    Screen %d. Showtimes [SAMPLE] -> %s" % (screen, st),
            "    Price [SAMPLE]: GBP %.2f per seat" % price,
            "    Poster: %s" % (poster_file or "none"),
            "",
        ]
        showtimes.append({"slug": slug, "title": d["title"], "rating": cert, "screen": screen, "price": price,
                          "cinema": CINEMA, "poster": poster_file,
                          "showtimes": [{"date": x.strftime("%d-%m-%Y"), "times": TIMES[screen]} for x in days]})
        print("ok", d["title"], cert, poster_file)
    lines.append("Source: TMDB (themoviedb.org), fetched %s. Please double-check facts before real use." % date.today().strftime("%d-%m-%Y"))
    with open(os.path.join(KNOW, "films-Daily.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(KNOW, "showtimes.json"), "w") as f:
        json.dump({"cinema": CINEMA, "films": showtimes}, f, indent=2)


if __name__ == "__main__":
    main()
