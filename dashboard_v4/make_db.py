"""
make_db.py — build steam.db for the Home Page Dashboard (v4).

Loads the REAL game/genre data from the CSV, then generates the SYNTHETIC
monthly country history (players, playtime, wishlists, purchases). Stores RAW
VALUES ONLY — every metric is computed later in metrics.py.

Run:  python make_db.py
"""

import os
import sqlite3

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "data", "steam_games_2026.csv")
DB_PATH = os.path.join(HERE, "steam.db")
SCHEMA_PATH = os.path.join(HERE, "schema.sql")

SEED = 42

# The 6 months up to the March-2026 snapshot (oldest -> newest).
MONTHS = ["2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03"]

# Countries (name, iso3, market weight). US & China largest.
COUNTRIES = [
    ("United States", "USA", 1.00),
    ("China",         "CHN", 1.00),
    ("Germany",       "DEU", 0.50),
    ("United Kingdom","GBR", 0.45),
    ("Brazil",        "BRA", 0.40),
    ("Russia",        "RUS", 0.40),
    ("Japan",         "JPN", 0.60),
    ("Taiwan",        "TWN", 0.30),
    ("France",        "FRA", 0.40),
    ("Canada",        "CAN", 0.35),
]

# Reviews-to-players factor by genre (Casual players review less -> higher factor).
RP_FACTOR = {
    "Casual": 55, "Indie": 48, "Simulation": 45, "Adventure": 40, "Racing": 38,
    "Sports": 40, "Early Access": 45, "RPG": 35, "Strategy": 32,
    "Massively Multiplayer": 30, "Action": 28, "Unknown": 35,
}
# Hours-per-player base by genre (RPG/Strategy/Sim/MMO higher; Casual lower).
HPP_BASE = {
    "RPG": 60, "Strategy": 55, "Simulation": 50, "Massively Multiplayer": 70,
    "Action": 25, "Adventure": 20, "Indie": 18, "Casual": 6, "Racing": 22,
    "Sports": 15, "Early Access": 25, "Unknown": 20,
}
# Per-country wishlist propensity: price-sensitive markets wishlist and wait for
# a sale more (higher wishlists per purchase), so the map shows real variation.
COUNTRY_WL = {
    "USA": 0.85, "CHN": 1.35, "DEU": 1.00, "GBR": 0.95, "BRA": 1.55,
    "RUS": 1.45, "JPN": 1.10, "TWN": 1.25, "FRA": 1.00, "CAN": 0.90,
}

# Per-country genre preference multiplier (default 1.0 for unlisted).
GENRE_PREF = {
    "USA": {"Action": 1.3, "Sports": 1.4, "Racing": 1.2},
    "CHN": {"RPG": 1.4, "Massively Multiplayer": 1.5, "Strategy": 1.2},
    "DEU": {"Strategy": 1.6, "Simulation": 1.5},
    "GBR": {"Action": 1.1, "Racing": 1.2, "Sports": 1.2},
    "BRA": {"Action": 1.4, "Casual": 1.2},
    "RUS": {"Strategy": 1.5, "Action": 1.2},
    "JPN": {"Casual": 1.5, "RPG": 1.4},
    "TWN": {"Casual": 1.4, "Massively Multiplayer": 1.3},
    "FRA": {"Adventure": 1.3, "Indie": 1.3},
    "CAN": {"Action": 1.1, "Indie": 1.2, "Simulation": 1.1},
}

DEF_RP = 35
DEF_HPP = 20
NOISE_SIGMA = 0.75     # strong lognormal noise so players != a copy of reviews


def load_real():
    """Read + clean the real CSV. Returns the cleaned games frame."""
    df = pd.read_csv(CSV_PATH, encoding="utf-8-sig")
    n0 = len(df)

    # Drop unusable columns (see plan section 3).
    df = df.drop(columns=[c for c in
                 ["Estimated_Owners", "Steam_Deck_Status", "24h_Peak_Players", "All_Tags"]
                 if c in df.columns])

    # Drop rows missing the fields we rely on.
    before = len(df)
    df = df.dropna(subset=["Name", "Primary_Genre", "Review_Score_Pct", "Total_Reviews"])
    dropped_missing = before - len(df)

    # Parse release date; clip discount to 0-100.
    df["release_date"] = pd.to_datetime(df["Release_Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["Discount_Pct"] = df["Discount_Pct"].fillna(0).clip(0, 100).astype(int)
    df["Price_USD"] = df["Price_USD"].fillna(0).clip(lower=0).astype(float)
    df["Total_Reviews"] = df["Total_Reviews"].astype(int)
    df["Review_Score_Pct"] = df["Review_Score_Pct"].clip(0, 100).astype(float)

    print(f"Loaded {n0} rows; dropped {dropped_missing} with missing "
          f"Name/Genre/Review_Score/Total_Reviews; kept {len(df)}.")
    return df.reset_index(drop=True)


def make_synthetic(games, rng):
    """Generate the synthetic Game_Country_Month rows (vectorized).

    Returns a long DataFrame with columns game_id, country_id, month, players,
    playtime_hours, wishlists_added, purchases.
    """
    n = len(games)
    genre = games["Primary_Genre"].to_numpy()
    reviews = games["Total_Reviews"].to_numpy().astype(float)
    score = games["Review_Score_Pct"].to_numpy().astype(float)

    rp = np.array([RP_FACTOR.get(g, DEF_RP) for g in genre], dtype=float)
    hpp = np.array([HPP_BASE.get(g, DEF_HPP) for g in genre], dtype=float)

    # 1. Month-0 all-country base players: reviews x genre factor x strong noise.
    noise_p = rng.lognormal(0.0, NOISE_SIGMA, n)
    p0 = reviews * rp * noise_p / 10.0        # /10 keeps monthly actives sensible

    # 2. Monthly growth trend: ~15% of games grow 8-25%/mo, rest flat/slow decline.
    grow = rng.random(n) < 0.15
    monthly_factor = np.where(grow, 1.0 + rng.uniform(0.08, 0.25, n),
                              rng.uniform(0.97, 1.02, n))
    exp = np.arange(len(MONTHS))                       # 0..5
    monthly_total = p0[:, None] * (monthly_factor[:, None] ** exp[None, :])  # (n,6)

    # 3. Hours per player: genre-based, drawn INDEPENDENTLY of players.
    hpp_game = hpp * rng.lognormal(0.0, 0.40, n)       # (n,)

    # 4. Purchase rate per game (2-8% of monthly players).
    purchase_rate = rng.uniform(0.02, 0.08, n)         # (n,)

    # 5. Wishlist multiplier: well-reviewed games with FEW players get more
    #    wishlists relative to purchases (real waiting demand to find).
    p_rank = pd.Series(p0).rank(pct=True).to_numpy()   # 0=fewest players
    score_norm = np.clip((score - 80.0) / 15.0, 0.0, 1.5)
    wl_mult = (0.8 + 1.6 * (1.0 - p_rank)) * (1.0 + score_norm) * rng.lognormal(0.0, 0.30, n)

    # Country split weights per game (market weight x genre preference), normalized.
    mkt = np.array([w for (_, _, w) in COUNTRIES], dtype=float)
    iso = [i for (_, i, _) in COUNTRIES]
    pref = np.ones((n, len(COUNTRIES)))
    for ci, code in enumerate(iso):
        table = GENRE_PREF.get(code, {})
        pref[:, ci] = [table.get(g, 1.0) for g in genre]
    share = mkt[None, :] * pref                         # (n,10)
    share = share / share.sum(axis=1, keepdims=True)

    # Per-country momentum: in a country where a genre is favoured, that genre's
    # games gain share month over month -> their growth% is higher in that
    # country, so the top 10 changes when you switch countries.
    cg_rate = (pref - 1.0) * 0.08                        # (n,10), 0 where neutral

    # Country wishlist-propensity row vector.
    country_wl = np.array([COUNTRY_WL.get(i, 1.0) for i in iso], dtype=float)  # (10,)

    # Assemble rows.
    rows = []
    game_ids = games["AppID"].to_numpy().astype(int)
    country_ids = np.arange(1, len(COUNTRIES) + 1)
    for mi, month in enumerate(MONTHS):
        country_factor = (1.0 + cg_rate) ** mi            # (n,10)
        month_players = monthly_total[:, mi][:, None] * share * country_factor  # (n,10)
        players = np.rint(month_players).astype(int)
        players = np.clip(players, 0, None)
        playtime = np.rint(players * hpp_game[:, None] * 10) / 10.0        # 1 decimal
        purchases = np.rint(players * purchase_rate[:, None]).astype(int)
        wishlists = np.rint(purchases * wl_mult[:, None] * country_wl[None, :]).astype(int)
        for ci, cid in enumerate(country_ids):
            rows.append(pd.DataFrame({
                "game_id": game_ids,
                "country_id": cid,
                "month": month,
                "players": players[:, ci],
                "playtime_hours": playtime[:, ci],
                "wishlists_added": np.clip(wishlists[:, ci], 0, None),
                "purchases": np.clip(purchases[:, ci], 0, None),
            }))
    return pd.concat(rows, ignore_index=True)


def main():
    rng = np.random.default_rng(SEED)
    games = load_real()

    # Build dimension tables.
    genres = sorted(games["Primary_Genre"].unique())
    genre_id = {g: i + 1 for i, g in enumerate(genres)}

    game_rows = pd.DataFrame({
        "game_id": games["AppID"].astype(int),
        "game_name": games["Name"].astype(str),
        "genre_id": games["Primary_Genre"].map(genre_id).astype(int),
        "release_date": games["release_date"],
        "price_usd": games["Price_USD"].astype(float),
        "discount_pct": games["Discount_Pct"].astype(int),
        "review_score_pct": games["Review_Score_Pct"].astype(float),
        "total_reviews": games["Total_Reviews"].astype(int),
    })

    gcm = make_synthetic(games, rng)

    # Write the database.
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        with open(SCHEMA_PATH, encoding="utf-8") as fh:
            conn.executescript(fh.read())

        conn.executemany("INSERT INTO Genre VALUES (?,?)",
                         [(gid, name) for name, gid in genre_id.items()])
        conn.executemany("INSERT INTO Country VALUES (?,?,?)",
                         [(i + 1, name, iso) for i, (name, iso, _) in enumerate(COUNTRIES)])
        game_rows.to_sql("Game", conn, if_exists="append", index=False)
        gcm.to_sql("Game_Country_Month", conn, if_exists="append", index=False)
        conn.commit()

        # --- build summary -----------------------------------------------
        print("\nRows per table:")
        for t in ["Genre", "Country", "Game", "Game_Country_Month"]:
            n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"  {t:20s} {n:,}")

    # Chart-2 box counts (trusted games, all genres, all countries).
    import metrics
    with sqlite3.connect(DB_PATH) as conn:
        frame = metrics.compute(conn, "All", "All")
    t = frame[frame["trusted"]]
    tl = ((t["players_pct"] < 50) & (t["hours_pct"] >= 50)).sum()
    tr = ((t["players_pct"] >= 50) & (t["hours_pct"] >= 50)).sum()
    bl = ((t["players_pct"] < 50) & (t["hours_pct"] < 50)).sum()
    br = ((t["players_pct"] >= 50) & (t["hours_pct"] < 50)).sum()
    print("\nChart-2 grid (trusted games):")
    print(f"  Engaged, few players (feature) : {tl}")
    print(f"  Popular and engaged            : {tr}")
    print(f"  Low priority                   : {bl}")
    print(f"  Many players, low engagement   : {br}")
    print(f"\nTrusted: {int(t.shape[0])} | Candidates: {int(frame['candidate'].sum())}")
    print(f"\nWrote {DB_PATH}")


if __name__ == "__main__":
    main()
