-- schema.sql — Steam Home Page Dashboard v4 (SQLite)
--
-- Normalized, RAW VALUES ONLY. No averages, percentages, ranks, flags or scores
-- are stored here; every metric is computed in metrics.py.
--
--   Genre 1─* Game 1─* Game_Country_Month *─1 Country
--
--   Game               : one row per REAL game (stable + raw store values).
--   Genre              : genre dimension.
--   Country            : country dimension (SYNTHETIC).
--   Game_Country_Month : players / playtime / wishlists / purchases per
--                        game x country x month (SYNTHETIC monthly history).

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS Game_Country_Month;
DROP TABLE IF EXISTS Game;
DROP TABLE IF EXISTS Country;
DROP TABLE IF EXISTS Genre;

CREATE TABLE Genre (
  genre_id    INTEGER PRIMARY KEY,
  genre_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE Game (
  game_id          INTEGER PRIMARY KEY,          -- = AppID (real) or a high id (synthetic)
  game_name        TEXT NOT NULL,
  genre_id         INTEGER NOT NULL REFERENCES Genre(genre_id),
  release_date     DATE,
  price_usd        REAL NOT NULL CHECK (price_usd >= 0),
  discount_pct     INTEGER NOT NULL CHECK (discount_pct BETWEEN 0 AND 100),
  review_score_pct REAL NOT NULL CHECK (review_score_pct BETWEEN 0 AND 100),
  total_reviews    INTEGER NOT NULL CHECK (total_reviews >= 0),
  -- 1 = synthetic filler added so every genre has >= 15 games; 0 = real Kaggle row.
  is_synthetic     INTEGER NOT NULL DEFAULT 0 CHECK (is_synthetic IN (0, 1))
);

CREATE TABLE Country (                          -- synthetic
  country_id   INTEGER PRIMARY KEY,
  country_name TEXT NOT NULL,
  iso3         TEXT NOT NULL UNIQUE             -- needed for the map
);

CREATE TABLE Game_Country_Month (               -- synthetic
  game_id         INTEGER NOT NULL REFERENCES Game(game_id),
  country_id      INTEGER NOT NULL REFERENCES Country(country_id),
  month           TEXT NOT NULL,                 -- 'YYYY-MM'
  players         INTEGER NOT NULL CHECK (players >= 0),         -- active players that month
  playtime_hours  REAL    NOT NULL CHECK (playtime_hours >= 0),  -- total hours played that month
  wishlists_added INTEGER NOT NULL CHECK (wishlists_added >= 0),
  purchases       INTEGER NOT NULL CHECK (purchases >= 0),
  PRIMARY KEY (game_id, country_id, month)
);
