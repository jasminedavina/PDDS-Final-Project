"""
data.py — load and clean the Steam dataset, add the derived columns the
dashboard needs, and summarise genres.

The REAL Steam data (steam_games_2026.csv) is cleaned here. We also attach a
synthetic **wishlist players** demand signal (Steam does not publish wishlist
counts), which is the dashboard's headline popularity metric — see below. The
per-country synthetic tables are still built separately in make_synthetic.py.

Key ideas (see README for the full rationale):
  - wishlist_players : synthetic estimate of how many people have a game on their
                       wishlist = our proxy for how much demand / interest a game
                       has. This REPLACES the old "reviews stand in for players"
                       estimate as the headline metric.
  - reviews_per_month: kept as a secondary signal (review velocity).
  - well_reviewed    : high score AND enough reviews to trust the score.
  - hidden_gem       : well reviewed but with FEWER wishlist players than the
                       median game of its genre — a loved game still flying under
                       the radar.
"""

import sqlite3

import numpy as np
import pandas as pd

# --- Constants (no magic numbers scattered through the code) ----------------
# Snapshot date: the newest reviewed release is 2026-03-13, so we pretend the
# data was pulled on 2026-03-20. Everything "months since release" counts back
# from here.
SNAPSHOT = pd.Timestamp("2026-03-20")
MIN_MONTHS = 3                 # ignore games younger than this (too new to judge)
WELL_REVIEWED_SCORE = 85       # minimum review score % to count as well reviewed
WELL_REVIEWED_MIN_REVIEWS = 1000   # minimum reviews to trust that score
MIN_GENRE_SIZE = 20            # genres smaller than this get merged into "Other"

DAYS_PER_MONTH = 30.44         # average days in a month

# Wishlist-players synthetic signal.
WISHLIST_SEED = 2026           # fixed seed so wishlist_players is reproducible
WISHLIST_PER_RPM = 480         # scales review velocity -> a plausible wishlist count
WISHLIST_NOISE_SIGMA = 0.55    # lognormal spread so the metric is not just rpm*k


def read_raw(path):
    """Read the raw Steam CSV exactly as stored, tagging every row as real.

    Kept separate from cleaning so synthetic games (same raw columns) can be
    concatenated BEFORE cleaning — that way genre medians, thresholds and the
    hidden-gem test are computed over the real + synthetic games together.
    """
    # encoding="utf-8-sig" strips the byte-order-mark the file starts with.
    df = pd.read_csv(path, encoding="utf-8-sig")
    if "is_synthetic" not in df.columns:
        df["is_synthetic"] = 0
    return df


def add_wishlist_players(df, rng):
    """Attach the synthetic `wishlist_players` demand signal (one per game).

    It scales with review velocity (popular games are wishlisted more) plus a
    lognormal shock, so it is correlated with — but not a deterministic multiple
    of — reviews_per_month. This keeps the hidden-gem test meaningful: being
    well reviewed does NOT by itself inflate wishlist players.
    """
    n = len(df)
    shock = rng.lognormal(0.0, WISHLIST_NOISE_SIGMA, n)
    wishlist = df["reviews_per_month"].to_numpy() * WISHLIST_PER_RPM * shock
    df["wishlist_players"] = np.clip(np.round(wishlist), 1, None).astype(int)
    return df


def clean_and_derive(df, rng=None):
    """Clean a raw Steam frame and add every derived column the app needs.

    Parameters
    ----------
    df : pd.DataFrame
        Raw rows in the CSV's column layout (optionally with `is_synthetic`).
    rng : np.random.Generator, optional
        Source of randomness for the synthetic wishlist signal. Defaults to a
        fixed-seed generator so results are reproducible.

    Returns
    -------
    pd.DataFrame
        One row per kept game, with the derived columns documented in the
        module docstring.
    """
    if rng is None:
        rng = np.random.default_rng(WISHLIST_SEED)
    if "is_synthetic" not in df.columns:
        df = df.assign(is_synthetic=0)

    # 1. Parse release dates. Junk values ("April 2026", blank) -> NaT -> dropped.
    df = df.copy()
    df["release_date"] = pd.to_datetime(
        df["Release_Date"], format="%Y-%m-%d", errors="coerce"
    )
    df = df.dropna(subset=["release_date"])

    # 2. Drop unreleased / unreviewed games (Total_Reviews == 0, ~10% of rows).
    df = df[df["Total_Reviews"] > 0]

    # 3. Age of each game in months, then drop anything younger than MIN_MONTHS.
    df["months_since_release"] = (
        (SNAPSHOT - df["release_date"]).dt.days / DAYS_PER_MONTH
    )
    df = df[df["months_since_release"] >= MIN_MONTHS]

    df = df.copy()

    # 4. Review velocity: reviews gathered per month of life (secondary signal).
    df["reviews_per_month"] = df["Total_Reviews"] / df["months_since_release"]

    # 5. Well reviewed = genuinely liked AND enough reviews to trust the score.
    df["well_reviewed"] = (
        (df["Review_Score_Pct"] >= WELL_REVIEWED_SCORE)
        & (df["Total_Reviews"] >= WELL_REVIEWED_MIN_REVIEWS)
    )

    # 6. Genre = Primary_Genre, but merge tiny genres into "Other".
    genre_counts = df["Primary_Genre"].value_counts()
    small_genres = genre_counts[genre_counts < MIN_GENRE_SIZE].index
    df["genre"] = df["Primary_Genre"].where(
        ~df["Primary_Genre"].isin(small_genres), "Other"
    )

    # 7. Synthetic wishlist-players demand signal (the headline metric).
    df = add_wishlist_players(df, rng)

    # 8. Median wishlist players within each genre (the genre's "normal" demand).
    df["genre_median_wishlist"] = df.groupby("genre")["wishlist_players"].transform(
        "median"
    )

    # 9. Hidden gem = well reviewed but with FEWER wishlist players than its
    #    genre's median — a loved game still under the radar.
    df["hidden_gem"] = df["well_reviewed"] & (
        df["wishlist_players"] < df["genre_median_wishlist"]
    )

    # 10. Pricing / promotion helpers.
    df["on_sale"] = df["Discount_Pct"] > 0
    df["sale_price"] = df["Price_USD"] * (1 - df["Discount_Pct"] / 100)

    # 11. Synthetic discount HISTORY (the CSV only has a current snapshot).
    #     ever_discounted   : has the game ever been on sale?
    #     last_discount_end : when its most recent discount ended (NaT if never,
    #                         or if a discount is running right now).
    #     Used to prioritise games never discounted / last discounted >= 60 days
    #     ago (see the Top-10 table).
    n = len(df)
    on_sale_arr = df["on_sale"].to_numpy()
    ever = on_sale_arr | (rng.random(n) < 0.6)
    days_ago = rng.integers(10, 540, n)
    past_ends = (SNAPSHOT - pd.to_timedelta(days_ago, unit="D")).to_numpy()
    # Past end only for games that were discounted before but are not on sale now.
    last_end = np.where(ever & ~on_sale_arr, past_ends,
                        np.datetime64("NaT"))
    df["ever_discounted"] = ever
    df["last_discount_end"] = pd.to_datetime(last_end)
    df["days_since_discount"] = (SNAPSHOT - df["last_discount_end"]).dt.days

    # 12. Release year and month (used by the month+year filter in the app).
    df["release_year"] = df["release_date"].dt.year
    df["release_month"] = df["release_date"].dt.month

    return df.reset_index(drop=True)


def load_data(path, rng=None):
    """Convenience: read the real CSV and clean it in one call."""
    return clean_and_derive(read_raw(path), rng=rng)


def genre_summary(df):
    """One row per genre with the headline metrics used by the Q1/Q3 charts.

    Returns columns:
        genre, n_games, well_reviewed_share, median_wishlist,
        discount_coverage, n_hidden_gems
    """
    summary = (
        df.groupby("genre")
        .agg(
            n_games=("genre", "size"),
            well_reviewed_share=("well_reviewed", "mean"),
            median_wishlist=("wishlist_players", "median"),
            discount_coverage=("on_sale", "mean"),
            n_hidden_gems=("hidden_gem", "sum"),
        )
        .reset_index()
    )
    return summary


def enrich_stats(games, countries, stats):
    """Join the per-game-country stats onto game and country attributes.

    The Q4 map and the top-10 table both need the synthetic demand rows
    alongside each game's genre / hidden-gem flags and each country's iso3.
    """
    game_cols = games[[
        "AppID", "Name", "genre", "hidden_gem", "well_reviewed", "on_sale",
        "Review_Score_Pct", "reviews_per_month", "wishlist_players", "Price_USD",
    ]].rename(columns={"AppID": "game_id"})

    country_cols = countries[[
        "country_id", "country_name", "iso3", "region", "market_weight",
    ]]

    return (
        stats.merge(game_cols, on="game_id", how="left")
        .merge(country_cols, on="country_id", how="left")
    )


def load_from_db(db_path):
    """Read the games table back from steam.db as a flat DataFrame.

    Returns the SAME columns as clean_and_derive() (original CSV names for the
    raw fields plus the derived columns), so figures.py / app.py can use either
    source interchangeably. genre_median_wishlist is joined in from the genres
    table.

    Returns
    -------
    (games, countries, stats) : tuple of DataFrames
    """
    with sqlite3.connect(db_path) as conn:
        games = pd.read_sql(
            """
            SELECT g.game_id            AS AppID,
                   g.name               AS Name,
                   g.primary_genre      AS Primary_Genre,
                   g.release_date,
                   g.release_year,
                   g.release_month,
                   g.price_usd          AS Price_USD,
                   g.discount_pct       AS Discount_Pct,
                   g.review_score_pct   AS Review_Score_Pct,
                   g.total_reviews      AS Total_Reviews,
                   g.months_since_release,
                   g.reviews_per_month,
                   g.wishlist_players,
                   g.is_synthetic,
                   g.well_reviewed,
                   g.hidden_gem,
                   g.on_sale,
                   g.sale_price,
                   g.ever_discounted,
                   g.last_discount_end,
                   ge.genre_name        AS genre,
                   ge.median_wishlist   AS genre_median_wishlist
            FROM games g
            JOIN genres ge ON ge.genre_id = g.genre_id
            """,
            conn,
        )
        countries = pd.read_sql("SELECT * FROM countries", conn)
        stats = pd.read_sql("SELECT * FROM game_country_stats", conn)

    # Restore pandas types the figures expect.
    games["release_date"] = pd.to_datetime(games["release_date"])
    games["last_discount_end"] = pd.to_datetime(
        games["last_discount_end"].replace("", None), errors="coerce"
    )
    games["days_since_discount"] = (SNAPSHOT - games["last_discount_end"]).dt.days
    for col in ["well_reviewed", "hidden_gem", "on_sale", "ever_discounted"]:
        games[col] = games[col].astype(bool)

    return games, countries, stats


def read_meta(db_path):
    """Return the meta table as a {key: value} dict (built_at, n_real, ...)."""
    with sqlite3.connect(db_path) as conn:
        try:
            rows = conn.execute("SELECT key, value FROM meta").fetchall()
        except sqlite3.OperationalError:
            return {}
    return dict(rows)


# Quick manual check: `python data.py` prints the genre summary.
if __name__ == "__main__":
    import os

    csv_path = os.path.join(os.path.dirname(__file__), "data", "steam_games_2026.csv")
    games = load_data(csv_path)
    print(f"Kept {len(games)} games after cleaning.\n")
    pd.set_option("display.width", 120)
    pd.set_option("display.max_columns", None)
    print(genre_summary(games).sort_values("well_reviewed_share", ascending=False))
