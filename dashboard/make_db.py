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

# Synthetic monthly history, oldest -> newest, ending Nov 2026. Extended to a
# full 3 years (36 months) so Tab 3 can show multi-year trends, not just 2026.
N_MONTHS = 36
_END_MONTH = pd.Timestamp("2026-11-01")
MONTHS = [(_END_MONTH - pd.DateOffset(months=i)).strftime("%Y-%m")
          for i in range(N_MONTHS - 1, -1, -1)]

# Every genre must hold at least this many games; small genres are topped up
# with clearly-flagged synthetic games (is_synthetic = 1).
MIN_PER_GENRE = 15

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

    # Drop games whose genre is "Unknown" — they can't be filtered or reasoned
    # about by genre, so they are excluded from the dashboard entirely. (Done
    # before top-up, so the "Unknown" genre is never recreated.)
    before_unknown = len(df)
    df = df[df["Primary_Genre"].astype(str).str.strip() != "Unknown"]
    dropped_unknown = before_unknown - len(df)

    # Parse release date; clip discount to 0-100.
    df["release_date"] = pd.to_datetime(df["Release_Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["Discount_Pct"] = df["Discount_Pct"].fillna(0).clip(0, 100).astype(int)
    df["Price_USD"] = df["Price_USD"].fillna(0).clip(lower=0).astype(float)
    df["Total_Reviews"] = df["Total_Reviews"].astype(int)
    df["Review_Score_Pct"] = df["Review_Score_Pct"].clip(0, 100).astype(float)

    print(f"Loaded {n0} rows; dropped {dropped_missing} with missing "
          f"Name/Genre/Review_Score/Total_Reviews; dropped {dropped_unknown} "
          f"with Unknown genre; kept {len(df)}.")
    df = df.reset_index(drop=True)
    df["is_synthetic"] = 0
    return df


# Word lists for plausible synthetic game names.
_ADJ = ["Lost", "Hidden", "Neon", "Ancient", "Crimson", "Shattered", "Eternal",
        "Silent", "Frozen", "Rising", "Broken", "Golden", "Hollow", "Wandering",
        "Obsidian", "Radiant", "Starbound", "Verdant", "Drifting", "Iron"]
_NOUN = ["Realm", "Legacy", "Odyssey", "Frontier", "Empire", "Saga", "Horizon",
         "Chronicle", "Depths", "Ascent", "Requiem", "Covenant", "Expanse",
         "Vanguard", "Echoes", "Tidings", "Dominion", "Parade", "Circuit", "Haven"]


def topup_genres(games, rng):
    """Add synthetic games to any genre with fewer than MIN_PER_GENRE games.

    Synthetic rows carry is_synthetic = 1 and get a spread of review scores and
    counts (some high enough to be 'trusted'), so every genre can still yield
    hidden gems.  They use game ids above the real AppID range.
    """
    counts = games["Primary_Genre"].value_counts()
    next_id = int(games["AppID"].max()) + 1
    extra = []
    for genre, cnt in counts.items():
        for _ in range(max(0, MIN_PER_GENRE - int(cnt))):
            name = f"{_ADJ[rng.integers(len(_ADJ))]} {_NOUN[rng.integers(len(_NOUN))]}"
            days = int(rng.integers(120, 1500))
            rel = (pd.Timestamp("2026-11-01") - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
            extra.append({
                "AppID": next_id,
                "Name": name,
                "Primary_Genre": genre,
                "release_date": rel,
                "Price_USD": round(float(rng.choice(
                    [0, 4.99, 9.99, 14.99, 19.99, 24.99, 29.99, 39.99, 59.99])), 2),
                "Discount_Pct": int(rng.choice([0, 0, 0, 10, 20, 33, 50])),
                "Review_Score_Pct": float(np.clip(rng.normal(83, 9), 45, 99)),
                "Total_Reviews": int(np.clip(rng.lognormal(6.8, 1.1), 40, 80000)),
                "is_synthetic": 1,
            })
            next_id += 1
    if not extra:
        print("Top-up: every genre already has >= "
              f"{MIN_PER_GENRE} games; none added.")
        return games
    add = pd.DataFrame(extra)
    print(f"Top-up: added {len(add)} synthetic games so every genre has >= "
          f"{MIN_PER_GENRE} "
          f"({', '.join(sorted(add['Primary_Genre'].unique()))}).")
    return pd.concat([games, add], ignore_index=True)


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

    # 2. Monthly trajectory over the full history = a gentle per-game growth
    #    trend x a yearly seasonal cycle x small monthly noise. ~15% of games
    #    grow briskly, the rest drift. Rates are modest because the history is
    #    long (36 months) and compounds; seasonality + noise give the
    #    month-to-month pattern the Tab-3 charts exist to show.
    grow = rng.random(n) < 0.15
    monthly_factor = np.where(grow, 1.0 + rng.uniform(0.02, 0.06, n),
                              rng.uniform(0.985, 1.01, n))
    exp = np.arange(len(MONTHS))                        # 0..M-1
    trend = monthly_factor[:, None] ** exp[None, :]              # (n, M)
    amp = rng.uniform(0.05, 0.20, n)                            # seasonal strength
    phase = rng.uniform(0.0, 12.0, n)                          # seasonal offset
    seasonal = 1.0 + amp[:, None] * np.sin(
        2.0 * np.pi * (exp[None, :] + phase[:, None]) / 12.0)   # (n, M)
    mnoise = rng.lognormal(0.0, 0.05, (n, len(MONTHS)))        # small wobble
    monthly_total = p0[:, None] * trend * seasonal * mnoise     # (n, M)

    # 3. Hours per player: genre-based, drawn INDEPENDENTLY of players.
    hpp_game = hpp * rng.lognormal(0.0, 0.40, n)       # (n,)

    # 4. Purchase rate per game (2-8% of monthly players).
    purchase_rate = rng.uniform(0.02, 0.08, n)         # (n,)

    # 5. Wishlist multiplier: well-reviewed games with FEW players get more
    #    wishlists relative to purchases (real waiting demand to find).
    p_rank = pd.Series(p0).rank(pct=True).to_numpy()   # 0=fewest players
    score_norm = np.clip((score - 80.0) / 15.0, 0.0, 1.5)
    wl_mult = (0.8 + 1.6 * (1.0 - p_rank)) * (1.0 + score_norm) * rng.lognormal(0.0, 0.30, n)

    # 5b. Demand (wishlist) trajectory that DECOUPLES from the player trajectory.
    #     Without this, wishlists = purchases x constant, so wishlist growth and
    #     player growth move in lockstep and the per-game "demand vs players"
    #     chart shows one line. Here each game gets its OWN monthly demand drift
    #     (some games' interest builds faster than their player base, some slower),
    #     plus its own seasonal cycle and noise. Normalised to 1.0 at month 0, so
    #     starting levels (and the demand ratios) are preserved and only the PATH
    #     diverges — revealing the "demand high but players flat -> boost" story.
    wl_drift = np.exp(rng.normal(0.0, 0.013, n))               # per-game monthly drift
    wl_amp = rng.uniform(0.03, 0.14, n)                        # own seasonal strength
    wl_phase = rng.uniform(0.0, 12.0, n)                       # own seasonal offset
    wl_seasonal = 1.0 + wl_amp[:, None] * np.sin(
        2.0 * np.pi * (exp[None, :] + wl_phase[:, None]) / 12.0)
    wl_mnoise = rng.lognormal(0.0, 0.04, (n, len(MONTHS)))     # own monthly wobble
    demand_traj = (wl_drift[:, None] ** exp[None, :]) * wl_seasonal * wl_mnoise
    demand_traj = demand_traj / demand_traj[:, [0]]            # = 1.0 at month 0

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
    cg_rate = (pref - 1.0) * 0.03   # gentler: compounds over the longer history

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
        # Demand path (demand_traj) decouples wishlist growth from player growth.
        wishlists = np.rint(purchases * wl_mult[:, None] * country_wl[None, :]
                            * demand_traj[:, mi][:, None]).astype(int)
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
    games = topup_genres(games, rng)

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
        "is_synthetic": games["is_synthetic"].astype(int),
    })

    gcm = make_synthetic(games, rng)

    # Write the database. We rebuild IN PLACE (schema.sql drops & recreates every
    # table) rather than deleting the file, so a dev server that still holds it
    # open on Windows doesn't block the rebuild.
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
