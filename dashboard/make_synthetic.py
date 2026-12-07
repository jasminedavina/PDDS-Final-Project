"""
make_synthetic.py — build the SYNTHETIC data the dashboard needs:

  1. make_synthetic_games()      extra fabricated games (raw CSV layout) so the
                                 dataset is bigger than the ~811 real games.
  2. make_countries()            the 10-country dimension.
  3. make_game_country_stats()   per game x country wishlists / players / playtime.

NONE of this is real data. Steam publishes no country demand and no wishlist
counts, so we invent plausible numbers with a fixed random seed. This is stated
in the README and in the footer of the dashboard.

Run:  python make_synthetic.py   (writes CSVs to dashboard/data/ for inspection)
"""

import os
import numpy as np
import pandas as pd

from data import load_data

SEED = 42

# How many extra synthetic games to fabricate on top of the real ~811.
N_SYNTHETIC_GAMES = 1200
SYNTHETIC_ID_START = 9_000_001   # keep well clear of real Steam AppIDs


# --- Synthetic GAMES (raw CSV layout) ---------------------------------------
# Genres and name fragments used to fabricate plausible-looking games.
SYN_GENRES = ["Action", "Adventure", "RPG", "Strategy", "Simulation",
              "Casual", "Indie", "Racing", "Sports", "Puzzle"]
NAME_ADJ = ["Lost", "Eternal", "Neon", "Shadow", "Crystal", "Iron", "Hidden",
            "Ancient", "Broken", "Silent", "Crimson", "Frozen", "Golden",
            "Savage", "Astral", "Rogue", "Velvet", "Hollow", "Pixel", "Quantum"]
NAME_NOUN = ["Kingdom", "Odyssey", "Protocol", "Legacy", "Horizon", "Chronicles",
             "Frontier", "Empire", "Requiem", "Realm", "Tactics", "Valley",
             "Circuit", "Saga", "Depths", "Ascent", "Drift", "Garden", "Nexus",
             "Dominion"]
NAME_SUFFIX = ["", "", "", " II", " III", ": Reborn", ": Remastered",
               ": Director's Cut", " Online", " Tactics"]


def make_synthetic_games(n=N_SYNTHETIC_GAMES, rng=None):
    """Fabricate `n` extra games in the raw CSV column layout.

    Release dates are spread across many months and years (2014-01..2026-02) so
    the month+year filter has plenty to work with. Prices, discounts, review
    scores and review counts are drawn from plausible distributions. Every row
    is tagged is_synthetic=1 so it can be disclosed and counted separately.
    """
    if rng is None:
        rng = np.random.default_rng(SEED)

    # Spread releases uniformly across a day range, then keep the real date.
    start = pd.Timestamp("2014-01-01")
    end = pd.Timestamp("2026-02-28")
    span_days = (end - start).days
    offsets = rng.integers(0, span_days, n)
    dates = [start + pd.Timedelta(days=int(d)) for d in offsets]

    genres = rng.choice(SYN_GENRES, n)
    adj = rng.choice(NAME_ADJ, n)
    noun = rng.choice(NAME_NOUN, n)
    suffix = rng.choice(NAME_SUFFIX, n)
    names = [f"{a} {b}{s}" for a, b, s in zip(adj, noun, suffix)]

    # Review scores skew high (Steam is positive overall); reviews are heavy-tailed.
    scores = np.clip(np.round(rng.normal(80, 12, n)), 20, 99).astype(int)
    reviews = np.clip(
        np.round(rng.lognormal(mean=7.0, sigma=1.4, size=n)), 1, None
    ).astype(int)

    prices = np.round(rng.choice(
        [0, 4.99, 9.99, 14.99, 19.99, 24.99, 29.99, 39.99, 49.99, 59.99],
        n, p=[0.06, 0.12, 0.2, 0.16, 0.16, 0.1, 0.08, 0.06, 0.04, 0.02]
    ), 2)
    # ~35% of games carry a discount.
    has_disc = rng.random(n) < 0.35
    discounts = np.where(
        has_disc, rng.choice([10, 15, 20, 25, 33, 40, 50, 60, 75], n), 0
    ).astype(int)

    return pd.DataFrame({
        "AppID": np.arange(SYNTHETIC_ID_START, SYNTHETIC_ID_START + n),
        "Name": names,
        "Release_Date": [d.strftime("%Y-%m-%d") for d in dates],
        "Primary_Genre": genres,
        "All_Tags": "",
        "Price_USD": prices,
        "Discount_Pct": discounts,
        "Review_Score_Pct": scores,
        "Total_Reviews": reviews,
        "Steam_Deck_Status": "Unknown",
        "Estimated_Owners": reviews * 30,
        "24h_Peak_Players": 0,
        "is_synthetic": 1,
    })


# --- Countries ---------------------------------------------------------------
# market_weight scales overall demand: the US is the biggest market (1.00),
# smaller markets get a smaller share. These weights are made up.
COUNTRIES = [
    # country_id, country_name,      iso3,  region,            market_weight
    (1,  "United States",  "USA", "North America", 1.00),
    (2,  "China",          "CHN", "East Asia",     0.95),
    (3,  "Russia",         "RUS", "Europe",        0.45),
    (4,  "Germany",        "DEU", "Europe",        0.40),
    (5,  "Brazil",         "BRA", "South America", 0.35),
    (6,  "United Kingdom", "GBR", "Europe",        0.30),
    (7,  "Japan",          "JPN", "East Asia",     0.25),
    (8,  "South Korea",    "KOR", "East Asia",     0.20),
    (9,  "Indonesia",      "IDN", "Southeast Asia",0.15),
    (10, "Taiwan",         "TWN", "East Asia",     0.10),
]

# --- Genre affinity ----------------------------------------------------------
# genre_affinity[country][genre] multiplies that country's demand for a genre.
GENRE_AFFINITY = {
    "Japan":         {"Casual": 1.8, "RPG": 1.5},
    "Indonesia":     {"Casual": 1.8},
    "Germany":       {"Strategy": 1.5},
    "Russia":        {"Strategy": 1.5},
    "United States": {"Action": 1.3},
    "Brazil":        {"Action": 1.3},
}


def affinity(country_name, genre):
    """Return the affinity multiplier for a country/genre pair (default 1.0)."""
    return GENRE_AFFINITY.get(country_name, {}).get(genre, 1.0)


def make_countries():
    """Return the countries table as a DataFrame."""
    return pd.DataFrame(
        COUNTRIES,
        columns=["country_id", "country_name", "iso3", "region", "market_weight"],
    )


def make_game_country_stats(games, countries, rng):
    """Build one row of synthetic demand per game x country.

    The headline per-game number is `wishlist_players` (set in data.py). Here we
    SPLIT that demand across countries, then derive how much of it has converted
    to actual players:

    wishlists : the game's wishlist_players shared out by market size x genre
                affinity x noise (so bigger markets want more).
    players   : the portion of wishlisters who already play. Conversion is LOWER
                for well-reviewed / hidden-gem games (great games still under the
                radar) -> their wishlists-per-player runs high = "untapped".
    avg_playtime_hours : better-reviewed games keep players longer.
    """
    rows = []

    game_id = games["AppID"].to_numpy()
    wlp = games["wishlist_players"].to_numpy()
    score = games["Review_Score_Pct"].to_numpy()
    genre = games["genre"].to_numpy()
    well = games["well_reviewed"].to_numpy()
    gem = games["hidden_gem"].to_numpy()
    n = len(games)

    # Normalise market weights so a game's country wishlists roughly sum to its
    # own wishlist_players (before affinity / noise tilt them).
    total_weight = sum(c[4] for c in COUNTRIES)

    for _, c in countries.iterrows():
        weight = c["market_weight"]
        aff = np.array([affinity(c["country_name"], g) for g in genre])

        # Wishlists in this country: share of the game's wishlist players.
        wishlists = np.round(
            wlp * (weight / total_weight) * aff * rng.lognormal(0.0, 0.25, n)
        )

        # Conversion wishlist -> player. Lower for well-reviewed / gems AND for
        # high-affinity markets, so their wishlists-per-player (the Q4 "untapped"
        # signal) runs higher -> the genre-affinity patterns reappear on the map.
        conversion = (
            0.55
            * np.where(well, 0.65, 1.0)
            * np.where(gem, 0.80, 1.0)
            / np.sqrt(aff)
            * rng.lognormal(0.0, 0.20, n)
        )
        players = np.round(wishlists * conversion)

        # Average playtime: centred on log(5 + score/10), lognormal spread.
        playtime = np.round(rng.lognormal(np.log(5 + score / 10), 0.4, n), 1)

        wishlists = np.clip(wishlists, 0, None).astype(int)
        players = np.clip(players, 0, None).astype(int)
        playtime = np.clip(playtime, 0, None)

        rows.append(pd.DataFrame({
            "game_id": game_id,
            "country_id": c["country_id"],
            "players": players,
            "wishlists": wishlists,
            "avg_playtime_hours": playtime,
        }))

    return pd.concat(rows, ignore_index=True)


def main():
    here = os.path.dirname(__file__)
    data_dir = os.path.join(here, "data")

    games = load_data(os.path.join(data_dir, "steam_games_2026.csv"))
    countries = make_countries()

    rng = np.random.default_rng(SEED)
    stats = make_game_country_stats(games, countries, rng)

    countries.to_csv(os.path.join(data_dir, "countries.csv"), index=False)
    stats.to_csv(os.path.join(data_dir, "game_country_stats.csv"), index=False)

    print(f"Wrote countries.csv          ({len(countries)} rows)")
    print(f"Wrote game_country_stats.csv ({len(stats)} rows)")


if __name__ == "__main__":
    main()
