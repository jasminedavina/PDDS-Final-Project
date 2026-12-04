"""
data.py — load and clean the Steam dataset, add the derived columns the
dashboard needs, and summarise genres.

Only the REAL Steam data is handled here. The synthetic country tables are
built separately in make_synthetic.py.

Key ideas (see dashboard_plan.md / README for the full rationale):
  - reviews_per_month : how fast a game collects reviews = a proxy for how
                        many people are actually playing it.
  - well_reviewed     : high score AND enough reviews to trust the score.
  - hidden_gem        : well reviewed but under-played for its genre.
"""

import sqlite3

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


def load_data(path):
    """Load the Steam CSV, clean it, and return a DataFrame with derived columns.

    Parameters
    ----------
    path : str
        Path to steam_games_2026.csv.

    Returns
    -------
    pd.DataFrame
        One row per kept game, with the extra columns listed below.
    """
    # encoding="utf-8-sig" strips the byte-order-mark the file starts with.
    df = pd.read_csv(path, encoding="utf-8-sig")

    # 1. Parse release dates. Two rows are junk ("April 2026", blank) -> NaT.
    #    coerce turns anything unparseable into NaT so we can drop it.
    df["release_date"] = pd.to_datetime(
        df["Release_Date"], format="%Y-%m-%d", errors="coerce"
    )
    df = df.dropna(subset=["release_date"])

    # 2. Drop unreleased / unreviewed games (Total_Reviews == 0, ~10% of rows).
    df = df[df["Total_Reviews"] > 0]

    # 3. Age of each game in months, then drop anything younger than MIN_MONTHS
    #    (not enough time to gather reviews to be judged fairly).
    df["months_since_release"] = (
        (SNAPSHOT - df["release_date"]).dt.days / DAYS_PER_MONTH
    )
    df = df[df["months_since_release"] >= MIN_MONTHS]

    # Work on a fresh copy so later column assignments don't warn about views.
    df = df.copy()

    # 4. Review velocity: reviews gathered per month of life. Our play proxy.
    df["reviews_per_month"] = df["Total_Reviews"] / df["months_since_release"]

    # 5. Well reviewed = genuinely liked AND enough reviews to trust the score.
    df["well_reviewed"] = (
        (df["Review_Score_Pct"] >= WELL_REVIEWED_SCORE)
        & (df["Total_Reviews"] >= WELL_REVIEWED_MIN_REVIEWS)
    )

    # 6. Genre = Primary_Genre, but merge tiny genres into "Other" so medians
    #    and shares are computed on enough games to be meaningful.
    genre_counts = df["Primary_Genre"].value_counts()
    small_genres = genre_counts[genre_counts < MIN_GENRE_SIZE].index
    df["genre"] = df["Primary_Genre"].where(
        ~df["Primary_Genre"].isin(small_genres), "Other"
    )

    # 7. Median reviews_per_month within each genre (the genre's "normal" pace).
    df["genre_median_rpm"] = df.groupby("genre")["reviews_per_month"].transform(
        "median"
    )

    # 8. Hidden gem = well reviewed but playing slower than its genre's median,
    #    i.e. a good game that is under-played for its type.
    df["hidden_gem"] = df["well_reviewed"] & (
        df["reviews_per_month"] < df["genre_median_rpm"]
    )

    # 9. Pricing / promotion helpers.
    df["on_sale"] = df["Discount_Pct"] > 0
    df["sale_price"] = df["Price_USD"] * (1 - df["Discount_Pct"] / 100)

    # 10. Release year (used by the year range slider in the app).
    df["release_year"] = df["release_date"].dt.year

    return df.reset_index(drop=True)


def genre_summary(df):
    """One row per genre with the headline metrics used by the Q1/Q3 charts.

    Returns columns:
        genre, n_games, well_reviewed_share, median_rpm,
        discount_coverage, n_hidden_gems
    """
    summary = (
        df.groupby("genre")
        .agg(
            n_games=("genre", "size"),
            well_reviewed_share=("well_reviewed", "mean"),
            median_rpm=("reviews_per_month", "median"),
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
    This builds that one wide frame so those functions don't each re-join.
    """
    game_cols = games[[
        "AppID", "Name", "genre", "hidden_gem", "well_reviewed", "on_sale",
        "Review_Score_Pct", "reviews_per_month", "Price_USD",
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

    Returns the SAME columns as load_data() (original CSV names for the raw
    fields plus the derived columns), so figures.py / app.py can use either
    source interchangeably. genre_median_rpm is joined in from the genres table.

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
                   g.price_usd          AS Price_USD,
                   g.discount_pct       AS Discount_Pct,
                   g.review_score_pct   AS Review_Score_Pct,
                   g.total_reviews      AS Total_Reviews,
                   g.months_since_release,
                   g.reviews_per_month,
                   g.well_reviewed,
                   g.hidden_gem,
                   g.on_sale,
                   g.sale_price,
                   ge.genre_name        AS genre,
                   ge.median_rpm        AS genre_median_rpm
            FROM games g
            JOIN genres ge ON ge.genre_id = g.genre_id
            """,
            conn,
        )
        countries = pd.read_sql("SELECT * FROM countries", conn)
        stats = pd.read_sql("SELECT * FROM game_country_stats", conn)

    # Restore pandas types the figures expect.
    games["release_date"] = pd.to_datetime(games["release_date"])
    for col in ["well_reviewed", "hidden_gem", "on_sale"]:
        games[col] = games[col].astype(bool)

    return games, countries, stats


# Quick manual check: `python data.py` prints the genre summary.
if __name__ == "__main__":
    import os

    csv_path = os.path.join(os.path.dirname(__file__), "data", "steam_games_2026.csv")
    games = load_data(csv_path)
    print(f"Kept {len(games)} games after cleaning.\n")
    pd.set_option("display.width", 120)
    pd.set_option("display.max_columns", None)
    print(genre_summary(games).sort_values("well_reviewed_share", ascending=False))
