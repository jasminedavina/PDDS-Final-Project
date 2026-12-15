"""
metrics.py — all calculations for the Home Page Dashboard (v4).

The database stores RAW VALUES ONLY. Every metric below is computed here:
raw sums come from SQL (with JOINs); percentiles and scores are done in pandas.

Key definitions (plan section 6):
  * Trusted   = review_score_pct >= 80 AND total_reviews >= 1000
  * Players   = average monthly players over the 6 months
  * Hours/pl. = SUM(playtime_hours) / SUM(players)
  * Candidate = trusted AND hours-per-player pct >= 50 AND players pct < 50
                (percentiles among trusted games in the current filter)
  * Growth %  = (players last 3 months - prev 3 months) / prev 3 months * 100
  * Wishlist ratio = SUM(wishlists_added) / SUM(purchases)
  * Growth / Demand score = percentile of growth% / wishlist ratio among candidates
  * Final score = (growth score + demand score) / 2
  * Top 10    = 10 candidates with the highest final score
"""

import numpy as np
import pandas as pd

MONTHS = ["2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03"]
LAST3 = ("2026-01", "2026-02", "2026-03")
PREV3 = ("2025-10", "2025-11", "2025-12")

TRUST_SCORE = 80
TRUST_REVIEWS = 1000


def review_label(pct):
    if pct >= 95:
        return "Overwhelmingly Positive"
    if pct >= 80:
        return "Very Positive"
    if pct >= 70:
        return "Mostly Positive"
    if pct >= 40:
        return "Mixed"
    return "Negative"


LABEL_ORDER = ["Overwhelmingly Positive", "Very Positive", "Mostly Positive",
               "Mixed", "Negative"]


def _pct(series):
    """Percentile rank 0-100 (empty-safe)."""
    if len(series) == 0:
        return series
    return series.rank(pct=True) * 100.0


def compute(conn, genre="All", country="All"):
    """Return the full per-game frame with every metric + flag for the filter.

    genre:   genre_name or "All".
    country: country_id (int) or "All".
    """
    conds, params = [], []
    if genre and genre != "All":
        conds.append("ge.genre_name = ?")
        params.append(genre)
    if country not in (None, "All"):
        conds.append("m.country_id = ?")
        params.append(int(country))
    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    sql = f"""
        SELECT g.game_id, g.game_name, ge.genre_name AS genre,
               g.price_usd, g.discount_pct, g.review_score_pct, g.total_reviews,
               SUM(m.players)        AS sum_players,
               SUM(m.playtime_hours) AS sum_hours,
               SUM(m.wishlists_added)AS sum_wish,
               SUM(m.purchases)      AS sum_purch,
               SUM(CASE WHEN m.month IN {LAST3} THEN m.players ELSE 0 END) AS last3,
               SUM(CASE WHEN m.month IN {PREV3} THEN m.players ELSE 0 END) AS prev3
        FROM Game g
        JOIN Genre ge ON ge.genre_id = g.genre_id
        JOIN Game_Country_Month m ON m.game_id = g.game_id
        {where}
        GROUP BY g.game_id
    """
    df = pd.read_sql(sql, conn, params=params)

    # Raw derived values.
    df["avg_players"] = df["sum_players"] / len(MONTHS)
    df["hours_per_player"] = np.where(df["sum_players"] > 0,
                                      df["sum_hours"] / df["sum_players"], 0.0)
    df["growth_pct"] = np.where(df["prev3"] > 0,
                                (df["last3"] - df["prev3"]) / df["prev3"] * 100.0, 0.0)
    df["wishlist_ratio"] = np.where(df["sum_purch"] > 0,
                                    df["sum_wish"] / df["sum_purch"],
                                    df["sum_wish"].astype(float))
    df["review_label"] = df["review_score_pct"].apply(review_label)
    df["trusted"] = (df["review_score_pct"] >= TRUST_SCORE) & (df["total_reviews"] >= TRUST_REVIEWS)
    df["on_sale"] = df["discount_pct"] > 0

    # Percentiles among trusted games in this filter.
    df["players_pct"] = np.nan
    df["hours_pct"] = np.nan
    tmask = df["trusted"]
    df.loc[tmask, "players_pct"] = _pct(df.loc[tmask, "avg_players"])
    df.loc[tmask, "hours_pct"] = _pct(df.loc[tmask, "hours_per_player"])

    df["candidate"] = (df["trusted"] & (df["hours_pct"] >= 50) & (df["players_pct"] < 50))

    # Scores among candidates.
    df["growth_score"] = np.nan
    df["demand_score"] = np.nan
    df["final_score"] = np.nan
    cmask = df["candidate"]
    df.loc[cmask, "growth_score"] = _pct(df.loc[cmask, "growth_pct"])
    df.loc[cmask, "demand_score"] = _pct(df.loc[cmask, "wishlist_ratio"])
    df.loc[cmask, "final_score"] = (df.loc[cmask, "growth_score"] + df.loc[cmask, "demand_score"]) / 2.0

    # Top 10 candidates by final score.
    df["top10"] = False
    top = df[cmask].sort_values("final_score", ascending=False).head(10)
    df.loc[top.index, "top10"] = True
    return df


# --- per-chart helpers -------------------------------------------------------
def card_counts(frame):
    n_trusted = int(frame["trusted"].sum())
    n_candidate = int(frame["candidate"].sum())
    n_featured = int(frame["top10"].sum())
    return n_trusted, n_candidate, n_featured


def top10_table(frame):
    """The featured games, highest final score first."""
    cols = ["game_id", "game_name", "genre", "price_usd", "discount_pct",
            "review_score_pct", "growth_pct", "wishlist_ratio",
            "growth_score", "demand_score", "final_score", "on_sale"]
    return (frame[frame["top10"]].sort_values("final_score", ascending=False)[cols]
            .reset_index(drop=True))


def review_label_counts(frame):
    counts = frame["review_label"].value_counts()
    return pd.DataFrame({"label": LABEL_ORDER,
                         "n": [int(counts.get(l, 0)) for l in LABEL_ORDER]})


def review_quality_counts(frame):
    """Per review-label counts split by the SECOND trust rule (1,000+ reviews).

    'trusted' = meets both rules (80%+ score AND 1,000+ reviews) -> can feature.
    'few'     = everything else in that bucket (low score, or too few reviews).
    This makes the 1,000-review rule visible on the chart, not just in the KPI.
    """
    rows = []
    for label in LABEL_ORDER:
        sub = frame[frame["review_label"] == label]
        trusted = int(((sub["review_score_pct"] >= TRUST_SCORE)
                       & (sub["total_reviews"] >= TRUST_REVIEWS)).sum())
        rows.append({"label": label, "trusted": trusted,
                     "few": int(len(sub) - trusted)})
    return pd.DataFrame(rows)


def scatter_trusted(frame):
    """Trusted games with their player/hours percentiles and flags."""
    cols = ["game_name", "genre", "players_pct", "hours_pct",
            "candidate", "top10"]
    return frame[frame["trusted"]][cols].reset_index(drop=True)


def top_candidates_by(frame, col, n=15):
    """Top n candidates by a column (growth_pct or wishlist_ratio)."""
    c = frame[frame["candidate"]].copy()
    return (c.sort_values(col, ascending=False).head(n)
            [["game_name", col, "top10", "on_sale"]].reset_index(drop=True))


def map_data(conn, top_ids):
    """Wishlist ratio per country for the current top-10 games (all countries)."""
    base = pd.read_sql(
        "SELECT country_id, country_name, iso3 FROM Country ORDER BY country_id", conn)
    if not top_ids:
        base["wishlist_ratio"] = 0.0
        return base
    marks = ",".join("?" * len(top_ids))
    agg = pd.read_sql(
        f"""SELECT m.country_id,
                   SUM(m.wishlists_added) AS w, SUM(m.purchases) AS p
            FROM Game_Country_Month m
            WHERE m.game_id IN ({marks})
            GROUP BY m.country_id""",
        conn, params=list(top_ids))
    out = base.merge(agg, on="country_id", how="left").fillna({"w": 0, "p": 0})
    out["wishlist_ratio"] = np.where(out["p"] > 0, out["w"] / out["p"], out["w"])
    return out
