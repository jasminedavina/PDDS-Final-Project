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
  * Wishlist ratio = SUM(wishlists_added) / SUM(purchases) over the last 6 months
  * Growth / Demand score = percentile of growth% / wishlist ratio among candidates
  * Final score = (growth score + demand score) / 2
  * Featured   = the top N candidates by final score (N chosen by the user)
  * Revenue    = monthly purchases x price x (1 - discount), summed (derived here)
"""

import numpy as np
import pandas as pd

TRUST_SCORE = 80
TRUST_REVIEWS = 1000


def all_months(conn):
    """Distinct months present in the data, oldest -> newest.

    Read from the database (not hardcoded) so the dashboard adapts to whatever
    history make_db.py generated — 12 months, 36 months, or any range."""
    return [r[0] for r in conn.execute(
        "SELECT DISTINCT month FROM Game_Country_Month ORDER BY month")]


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


def compute(conn, genre="All", country="All", n=10):
    """Return the full per-game frame with every metric + flag for the filter.

    genre:   genre_name or "All".
    country: country_id (int) or "All".
    n:        how many games to feature (the top N candidates by final score).
    """
    conds, params = [], []
    if genre and genre != "All":
        conds.append("ge.genre_name = ?")
        params.append(genre)
    if country not in (None, "All"):
        conds.append("m.country_id = ?")
        params.append(int(country))
    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    # Growth = "now vs 6 months ago": the latest month's players against the
    # month six months earlier (clamped if the history is shorter).
    months = all_months(conn)
    n_months = max(1, len(months))
    cur_month = months[-1]
    base_month = months[max(0, len(months) - 7)]
    # Demand uses the SAME recency idea as Growth: the wishlist-to-sales ratio
    # over the last 6 months only (not the game's whole history), so both scores
    # describe recent momentum. recent_start is the earliest of those 6 months.
    recent_start = months[max(0, len(months) - 6)]

    sql = f"""
        SELECT g.game_id, g.game_name, ge.genre_name AS genre,
               g.price_usd, g.discount_pct, g.review_score_pct, g.total_reviews,
               g.is_synthetic,
               SUM(m.players)        AS sum_players,
               SUM(m.playtime_hours) AS sum_hours,
               SUM(CASE WHEN m.month >= ? THEN m.wishlists_added ELSE 0 END)
                                     AS recent_wish,
               SUM(CASE WHEN m.month >= ? THEN m.purchases ELSE 0 END)
                                     AS recent_purch,
               SUM(m.purchases)      AS sum_purch,
               SUM(CASE WHEN m.month = ? THEN m.players ELSE 0 END) AS cur_players,
               SUM(CASE WHEN m.month = ? THEN m.players ELSE 0 END) AS base_players
        FROM Game g
        JOIN Genre ge ON ge.genre_id = g.genre_id
        JOIN Game_Country_Month m ON m.game_id = g.game_id
        {where}
        GROUP BY g.game_id
    """
    df = pd.read_sql(sql, conn,
                     params=[recent_start, recent_start, cur_month, base_month]
                     + params)

    # Raw derived values.
    df["avg_players"] = df["sum_players"] / n_months
    df["hours_per_player"] = np.where(df["sum_players"] > 0,
                                      df["sum_hours"] / df["sum_players"], 0.0)
    df["growth_pct"] = np.where(df["base_players"] > 0,
                                (df["cur_players"] - df["base_players"])
                                / df["base_players"] * 100.0, 0.0)
    # Demand = wishlists-to-sales over the LAST 6 MONTHS (recent momentum), to
    # match the Growth window; a game's whole-history total is no longer used.
    df["wishlist_ratio"] = np.where(df["recent_purch"] > 0,
                                    df["recent_wish"] / df["recent_purch"],
                                    df["recent_wish"].astype(float))
    # Revenue derived from purchases and the store price (no stored revenue).
    df["revenue_total"] = (df["sum_purch"] * df["price_usd"]
                           * (1.0 - df["discount_pct"] / 100.0))
    df["review_label"] = df["review_score_pct"].apply(review_label)
    df["trusted"] = (df["review_score_pct"] >= TRUST_SCORE) & (df["total_reviews"] >= TRUST_REVIEWS)
    df["on_sale"] = df["discount_pct"] > 0

    # Percentiles among trusted games in this filter.
    df["players_pct"] = np.nan
    df["hours_pct"] = np.nan
    tmask = df["trusted"]
    df.loc[tmask, "players_pct"] = _pct(df.loc[tmask, "avg_players"])
    df.loc[tmask, "hours_pct"] = _pct(df.loc[tmask, "hours_per_player"])

    # Free-to-play games (price $0) are excluded from the recommendation: there
    # is no store revenue to gain by featuring them, so they can be Trusted
    # (shown in the review chart) but never become candidates or get featured.
    df["candidate"] = (df["trusted"] & (df["hours_pct"] >= 50)
                       & (df["players_pct"] < 50) & (df["price_usd"] > 0))

    # Scores among candidates.
    df["growth_score"] = np.nan
    df["demand_score"] = np.nan
    df["final_score"] = np.nan
    cmask = df["candidate"]
    df.loc[cmask, "growth_score"] = _pct(df.loc[cmask, "growth_pct"])
    df.loc[cmask, "demand_score"] = _pct(df.loc[cmask, "wishlist_ratio"])
    df.loc[cmask, "final_score"] = (df.loc[cmask, "growth_score"] + df.loc[cmask, "demand_score"]) / 2.0

    # The featured set: the top N candidates by final score.
    df["featured"] = False
    top = df[cmask].sort_values("final_score", ascending=False).head(int(n))
    df.loc[top.index, "featured"] = True
    return df


# --- per-chart helpers -------------------------------------------------------
def card_counts(frame):
    n_trusted = int(frame["trusted"].sum())
    n_candidate = int(frame["candidate"].sum())
    n_featured = int(frame["featured"].sum())
    return n_trusted, n_candidate, n_featured


def featured_table(frame):
    """The featured games, highest final score first."""
    cols = ["game_id", "game_name", "genre", "price_usd", "discount_pct",
            "review_score_pct", "growth_pct", "wishlist_ratio",
            "growth_score", "demand_score", "final_score", "on_sale",
            "is_synthetic"]
    return (frame[frame["featured"]].sort_values("final_score", ascending=False)[cols]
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
            "candidate", "featured"]
    return frame[frame["trusted"]][cols].reset_index(drop=True)


def top_candidates_by(frame, col, n=15):
    """Top n candidates by a column (growth_pct or wishlist_ratio)."""
    c = frame[frame["candidate"]].copy()
    return (c.sort_values(col, ascending=False).head(n)
            [["game_name", col, "featured", "on_sale"]].reset_index(drop=True))


def monthly_series(conn, game_ids, country="All"):
    """Per game, per month: players and derived revenue, over all MONTHS.

    Used by Tab 3's player-growth and revenue line charts.  Revenue =
    purchases x price x (1 - discount).  country: country_id or "All".
    """
    empty = pd.DataFrame(columns=["game_id", "game_name", "month", "players",
                                  "new_players", "revenue", "new_revenue",
                                  "players_growth_pct", "revenue_growth_pct",
                                  "wishlists", "wishlist_growth_pct",
                                  "new_wishlists"])
    ids = [int(i) for i in game_ids]
    if not ids:
        return empty
    marks = ",".join("?" * len(ids))
    params = list(ids)
    country_clause = ""
    if country not in (None, "All"):
        country_clause = "AND m.country_id = ?"
        params.append(int(country))
    df = pd.read_sql(
        f"""SELECT m.game_id, g.game_name, m.month,
                   SUM(m.players)        AS players,
                   SUM(m.purchases)      AS purchases,
                   SUM(m.wishlists_added) AS wishlists,
                   g.price_usd, g.discount_pct
            FROM Game_Country_Month m
            JOIN Game g ON g.game_id = m.game_id
            WHERE m.game_id IN ({marks}) {country_clause}
            GROUP BY m.game_id, m.month""",
        conn, params=params)
    if df.empty:
        return empty
    df["revenue"] = df["purchases"] * df["price_usd"] * (1.0 - df["discount_pct"] / 100.0)
    # Keep month order stable, then derive NET NEW players month-over-month
    # (players[m] - players[m-1]); the first month per game is NaN (no prior).
    df["month"] = pd.Categorical(df["month"], categories=all_months(conn), ordered=True)
    df = df.sort_values(["game_name", "month"]).reset_index(drop=True)
    df["new_players"] = df.groupby("game_name", observed=True)["players"].diff()
    # Revenue GROWTH: change in revenue vs the previous month (this - last).
    # Positive = this month beat last month; negative = it fell back. The first
    # month per game is NaN (no prior month), same as new_players.
    df["new_revenue"] = df.groupby("game_name", observed=True)["revenue"].diff()
    # Month-over-month % growth — scale-free, so games of any size compare on one
    # axis (Tab 3). First month per game is NaN; divide-by-zero becomes NaN too.
    g = df.groupby("game_name", observed=True)
    df["players_growth_pct"] = (g["players"].pct_change() * 100.0
                                ).replace([np.inf, -np.inf], np.nan)
    df["revenue_growth_pct"] = (g["revenue"].pct_change() * 100.0
                                ).replace([np.inf, -np.inf], np.nan)
    # Demand path: month-over-month % change in wishlists added, so the line
    # rises when more people are lining up to buy and falls when fewer are.
    # new_wishlists is the raw change (this - last), shown alongside % on hover.
    df["wishlist_growth_pct"] = (g["wishlists"].pct_change() * 100.0
                                 ).replace([np.inf, -np.inf], np.nan)
    df["new_wishlists"] = g["wishlists"].diff()
    return df


SCORECARD_COLS = ["Rating", "Players", "Revenue", "Growth", "Demand"]


def placement_scorecard(frame):
    """For the featured games, the REAL figure per ordering criterion (so the
    scorecard reads as plain numbers: rating %, players, revenue, growth %,
    wishlist ratio).

    Rows are sorted by a 'placement' score — the mean percentile across Rating,
    Revenue, Growth and Demand (not Players, since a small player base is the
    whole point). The percentile is used only to order the rows; it is never
    shown. The top row is the recommended first slot on the home page.
    """
    f = frame[frame["featured"]].copy()
    if f.empty:
        return pd.DataFrame(columns=["game_name"] + SCORECARD_COLS + ["placement"])

    # Real values shown in each cell.
    f["Rating"] = f["review_score_pct"]
    f["Players"] = f["avg_players"]
    f["Revenue"] = f["revenue_total"]
    f["Growth"] = f["growth_pct"]
    f["Demand"] = f["wishlist_ratio"]

    # Ordering only: percentile (0–100) within the featured set, averaged over
    # the four banner criteria. Higher = stronger all-round -> nearer the top.
    def pct(s):
        return (s.rank(pct=True) * 100.0) if len(s) > 1 else s * 0 + 100.0

    f["placement"] = pd.concat(
        [pct(f["Rating"]), pct(f["Revenue"]), pct(f["Growth"]), pct(f["Demand"])],
        axis=1).mean(axis=1)
    cols = ["game_name"] + SCORECARD_COLS + ["placement"]
    return f.sort_values("placement", ascending=False)[cols].reset_index(drop=True)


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
