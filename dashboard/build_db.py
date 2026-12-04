"""
build_db.py — build the SQLite database `steam.db` from the cleaned Steam data
plus the synthetic country tables.

Pipeline:
  1. data.py          cleans the real Steam CSV (-> flat games frame).
  2. make_synthetic   generates the synthetic countries + game_country_stats.
  3. schema.sql       defines the four tables (genres, games, countries,
                      game_country_stats) with primary/foreign keys.
  4. this script      maps genres to a dimension table and loads everything in.

The DB is the single source the dashboard reads from (see data.load_from_db).

Run:  python build_db.py
"""

import os
import sqlite3

import pandas as pd

from data import load_data, genre_summary
from make_synthetic import make_countries, make_game_country_stats
import numpy as np

SEED = 42

HERE = os.path.dirname(__file__)
DATA_DIR = os.path.join(HERE, "data")
DB_PATH = os.path.join(DATA_DIR, "steam.db")
SCHEMA_PATH = os.path.join(HERE, "schema.sql")


def build_genres_table(games):
    """Genre dimension = genre_summary() plus a stable integer genre_id."""
    # Sort by genre name so genre_id assignment is stable across rebuilds.
    genres = genre_summary(games).sort_values("genre").reset_index(drop=True)
    genres.insert(0, "genre_id", range(1, len(genres) + 1))
    genres = genres.rename(columns={"genre": "genre_name"})
    return genres


def build_games_table(games, genre_id_by_name):
    """Shape the flat cleaned frame into the `games` table columns."""
    out = pd.DataFrame({
        "game_id": games["AppID"],
        "name": games["Name"],
        "genre_id": games["genre"].map(genre_id_by_name),
        "primary_genre": games["Primary_Genre"],
        "release_date": games["release_date"].dt.strftime("%Y-%m-%d"),
        "release_year": games["release_year"],
        "price_usd": games["Price_USD"],
        "discount_pct": games["Discount_Pct"],
        "review_score_pct": games["Review_Score_Pct"],
        "total_reviews": games["Total_Reviews"],
        "months_since_release": games["months_since_release"],
        "reviews_per_month": games["reviews_per_month"],
        # Store booleans as 0/1 ints (SQLite has no native boolean).
        "well_reviewed": games["well_reviewed"].astype(int),
        "hidden_gem": games["hidden_gem"].astype(int),
        "on_sale": games["on_sale"].astype(int),
        "sale_price": games["sale_price"],
    })
    return out


def main():
    # 1. Real data + synthetic data.
    games = load_data(os.path.join(DATA_DIR, "steam_games_2026.csv"))
    countries = make_countries()
    rng = np.random.default_rng(SEED)
    stats = make_game_country_stats(games, countries, rng)

    # 2. Genre dimension + id lookup, then the games table.
    genres = build_genres_table(games)
    genre_id_by_name = dict(zip(genres["genre_name"], genres["genre_id"]))
    games_tbl = build_games_table(games, genre_id_by_name)

    # 3. Create the schema fresh, then load each table (parents first).
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    with sqlite3.connect(DB_PATH) as conn:
        with open(SCHEMA_PATH, encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.execute("PRAGMA foreign_keys = ON;")

        # append into the pre-created tables so the schema constraints stand.
        genres.to_sql("genres", conn, if_exists="append", index=False)
        countries.to_sql("countries", conn, if_exists="append", index=False)
        games_tbl.to_sql("games", conn, if_exists="append", index=False)
        stats.to_sql("game_country_stats", conn, if_exists="append", index=False)

        # Verify foreign keys all resolve (empty list == OK).
        problems = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if problems:
            raise RuntimeError(f"Foreign key check failed: {problems}")

        counts = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ["genres", "games", "countries", "game_country_stats"]
        }

    print(f"Built {os.path.relpath(DB_PATH, HERE)}")
    for t, n in counts.items():
        print(f"  {t:<20} {n:>6} rows")
    print("  foreign_key_check     OK")


if __name__ == "__main__":
    main()
