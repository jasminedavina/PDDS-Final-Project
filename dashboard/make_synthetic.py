"""
make_synthetic.py — build the two SYNTHETIC country tables.

The Steam dataset has NO country information. To answer Q4 ("where is the most
untapped interest?") we invent plausible per-country demand with a fixed random
seed so the numbers are reproducible. These tables are NOT real data — this is
stated in the README and here in the code.

Outputs (written to dashboard/data/):
  countries.csv           : one row per country (10 countries).
  game_country_stats.csv  : one row per cleaned game x country (~8,000 rows).

Run:  python make_synthetic.py
"""

import os
import numpy as np
import pandas as pd

from data import load_data

SEED = 42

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
# Default is 1.0 (no preference); only the deliberate patterns below differ.
# These are the patterns we expect to SEE reappear in the Q4 map.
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

    players   : scales with review velocity, market size and genre affinity.
    wishlists : interest that has not converted to playing yet. Good but
                under-exposed games (well reviewed / hidden gems) carry MORE
                wishlists per player -> that is the "untapped interest" signal.
    avg_playtime_hours : better-reviewed games keep players longer.
    """
    rows = []

    # Pull the game columns we need into plain numpy arrays once.
    game_id = games["AppID"].to_numpy()
    rpm = games["reviews_per_month"].to_numpy()
    score = games["Review_Score_Pct"].to_numpy()
    genre = games["genre"].to_numpy()
    well = games["well_reviewed"].to_numpy()
    gem = games["hidden_gem"].to_numpy()
    n = len(games)

    for _, c in countries.iterrows():
        cid = c["country_id"]
        weight = c["market_weight"]
        # Affinity multiplier per game for this country.
        aff = np.array([affinity(c["country_name"], g) for g in genre])

        # Players: review velocity x market size x affinity x noise.
        players = np.round(
            rpm * 30 * weight * aff * rng.lognormal(0.0, 0.3, n)
        )

        # Wishlist-to-player ratio: higher for well-reviewed and hidden-gem
        # games, so under-exposed good games look the most "untapped".
        ratio = (
            0.8
            * np.where(well, 1.6, 1.0)
            * np.where(gem, 1.4, 1.0)
            * np.sqrt(aff)
            * rng.lognormal(0.0, 0.25, n)
        )
        wishlists = np.round(players * ratio)

        # Average playtime: centred on log(5 + score/10), so a 90% game sits
        # around 14h and a 50% game around 10h, with lognormal spread.
        playtime = np.round(
            rng.lognormal(np.log(5 + score / 10), 0.4, n), 1
        )

        # Clip everything to be non-negative.
        players = np.clip(players, 0, None).astype(int)
        wishlists = np.clip(wishlists, 0, None).astype(int)
        playtime = np.clip(playtime, 0, None)

        block = pd.DataFrame(
            {
                "game_id": game_id,
                "country_id": cid,
                "players": players,
                "wishlists": wishlists,
                "avg_playtime_hours": playtime,
            }
        )
        rows.append(block)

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
