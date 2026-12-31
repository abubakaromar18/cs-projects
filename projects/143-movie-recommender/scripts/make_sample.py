"""Regenerate data/movies.csv and data/ratings.csv.

The sample is synthetic: 40 invented film titles in four genres and 80 users,
each with a hidden taste profile over those genres.  Users mostly rate films
from genres they like, so collaborative filtering has real structure to find.
Run:  python scripts/make_sample.py
"""

import csv
import random
from pathlib import Path

GENRES = {
    "SciFi": ["Orbit of Ash", "The Last Relay", "Neon Tide", "Signal Zero", "Glass Planet",
              "Starfall Protocol", "Quantum Harbor", "Echoes of Io", "Cold Fusion", "Halo Drift"],
    "Romance": ["Letters in June", "The Paris Window", "Second Spring", "Harbor Lights",
                "A Year of Sundays", "Paper Hearts", "Tidewater", "The Long Dance",
                "Almost Yours", "Bluebell Lane"],
    "Horror": ["The Cellar Door", "Hollow Pines", "Night Shift", "The Ninth Bell",
               "Static", "Grave Weather", "Below the Mill", "The Quiet House",
               "Ash Creek", "Lantern Eyes"],
    "Animation": ["Pip and the Moon", "Clockwork Fox", "Cloud Bakery", "The Tiny Knight",
                  "Robo Pals", "Sea of Crayons", "Marble Kingdom", "Wobble",
                  "Lily's Dragon", "Paper Boats"],
}


def main() -> None:
    rng = random.Random(143)
    root = Path(__file__).resolve().parent.parent / "data"
    root.mkdir(exist_ok=True)
    movies = []
    for genre, titles in GENRES.items():
        for t in titles:
            movies.append((str(len(movies) + 1), t, genre))
    with open(root / "movies.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["movieId", "title", "genres"])
        w.writerows(movies)

    genres = list(GENRES)
    quality = {m[0]: rng.gauss(0, 0.4) for m in movies}
    rows = []
    for u in range(1, 81):
        loves = rng.sample(genres, 2)
        taste = {g: (1.3 if g == loves[0] else 0.6 if g == loves[1] else -1.2) for g in genres}
        harsh = rng.gauss(0, 0.3)
        for mid, _title, g in movies:
            # Users watch mostly what they like, plus a little exploration.
            p_watch = 0.55 if g in loves else 0.12
            if rng.random() < p_watch:
                r = 3.2 + taste[g] + quality[mid] + harsh + rng.gauss(0, 0.5)
                r = min(5.0, max(0.5, round(r * 2) / 2))  # half-star scale
                rows.append((str(u), mid, r))
    with open(root / "ratings.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["userId", "movieId", "rating"])
        w.writerows(rows)
    print(f"wrote {len(movies)} movies, {len(rows)} ratings")


if __name__ == "__main__":
    main()
