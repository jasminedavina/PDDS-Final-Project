"""
build_db.py — build the SQLite database `steam.db` from the cleaned Steam data
(real + synthetic games) plus the synthetic country tables.

Pipeline:
  1. data.read_raw         reads the real Steam CSV (raw columns).
  2. make_synthetic_games  fabricates extra games in the same raw layout.
  3. data.clean_and_derive cleans the combined raw frame and adds the derived
                           columns (incl. the synthetic wishlist_players metric
                           and the hidden_gem flag) over real + synthetic together.
  4. make_synthetic        generates the synthetic countries + game_country_stats.
  5. schema.sql            defines the tables (+ a meta table) with keys.
  6. this script           maps genres to a dimension table, loads everything,
                           and records build metadata for the "last updated" line.

The DB is the single source the dashboard reads from (see data.load_from_db).

Run:  python build_db.py
"""

import os
import sqlite3
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from data import read_raw, clean_and_derive, genre_summary, WISHLIST_SEED
from make_synthetic import (
    make_countries, make_game_country_stats, make_synthetic_games,
    N_SYNTHETIC_GAMES, SEED,
)

HERE = os.path.dirname(__file__)
DATA_DIR = os.path.join(HERE, "data")
DB_PATH = os.path.join(DATA_DIR, "steam.db")
SCHEMA_PATH = os.path.join(HERE, "schema.sql")


def build_genres_table(games):
    """Genre dimension = genre_summary() plus a stable integer genre_id."""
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
        "release_month": games["release_month"],
        "price_usd": games["Price_USD"],
        "discount_pct": games["Discount_Pct"],
        "review_score_pct": games["Review_Score_Pct"],
        "total_reviews": games["Total_Reviews"],
        "months_since_release": games["months_since_release"],
        "reviews_per_month": games["reviews_per_month"],
        "wishlist_players": games["wishlist_players"],
        "is_synthetic": games["is_synthetic"].astype(int),
        # Store booleans as 0/1 ints (SQLite has no native boolean).
        "well_reviewed": games["well_reviewed"].astype(int),
        "hidden_gem": games["hidden_gem"].astype(int),
        "on_sale": games["on_sale"].astype(int),
        "sale_price": games["sale_price"],
        "ever_discounted": games["ever_discounted"].astype(int),
        "last_discount_end": games["last_discount_end"].dt.strftime("%Y-%m-%d").fillna(""),
    })
    return out


def main():
    # 1. Combine real + synthetic games at the RAW level, then clean together so
    #    genre medians and the hidden-gem test see every game.
    raw_real = read_raw(os.path.join(DATA_DIR, "steam_games_2026.csv"))
    syn_rng = np.random.default_rng(SEED)
    raw_syn = make_synthetic_games(N_SYNTHETIC_GAMES, syn_rng)
    raw = pd.concat([raw_real, raw_syn], ignore_index=True)

    games = clean_and_derive(raw, rng=np.random.default_rng(WISHLIST_SEED))

    n_real = int((games["is_synthetic"] == 0).sum())
    n_syn = int((games["is_synthetic"] == 1).sum())

    # 2. Synthetic country tables.
    countries = make_countries()
    rng = np.random.default_rng(SEED)
    stats = make_game_country_stats(games, countries, rng)

    # 3. Genre dimension + id lookup, then the games table.
    genres = build_genres_table(games)
    genre_id_by_name = dict(zip(genres["genre_name"], genres["genre_id"]))
    games_tbl = build_games_table(games, genre_id_by_name)

    # 4. Build metadata (shown as the dashboard's "data last updated" line).
    built_at = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    meta = pd.DataFrame({
        "key": ["built_at", "snapshot_date", "n_games", "n_real", "n_synthetic"],
        "value": [built_at, "2026-03-20", str(len(games_tbl)),
                  str(n_real), str(n_syn)],
    })

    # 5. Create the schema fresh, then load each table (parents first).
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    with sqlite3.connect(DB_PATH) as conn:
        with open(SCHEMA_PATH, encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.execute("PRAGMA foreign_keys = ON;")

        genres.to_sql("genres", conn, if_exists="append", index=False)
        countries.to_sql("countries", conn, if_exists="append", index=False)
        games_tbl.to_sql("games", conn, if_exists="append", index=False)
        stats.to_sql("game_country_stats", conn, if_exists="append", index=False)
        meta.to_sql("meta", conn, if_exists="append", index=False)

        problems = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if problems:
            raise RuntimeError(f"Foreign key check failed: {problems}")

        counts = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ["genres", "games", "countries", "game_country_stats"]
        }

    print(f"Built {os.path.relpath(DB_PATH, HERE)}  (built_at {built_at})")
    print(f"  games: {n_real} real + {n_syn} synthetic = {len(games_tbl)}")
    for t, n in counts.items():
        print(f"  {t:<20} {n:>6} rows")
    print("  foreign_key_check     OK")


if __name__ == "__main__":
    main()
