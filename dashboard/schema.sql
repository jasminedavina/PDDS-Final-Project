-- schema.sql — relational schema for the Hidden Gems dashboard (SQLite).
--
-- This is the single source of the ERD. Four data tables + a small meta table:
--
--   genres  1---*  games  1---*  game_country_stats  *---1  countries
--
--   genres              : one row per genre (a dimension). Holds the per-genre
--                         summary metrics used by the Q1/Q3 charts.
--   games               : one row per cleaned game (real Steam data + synthetic).
--   countries           : one row per country (a dimension). SYNTHETIC.
--   game_country_stats  : demand per game x country (the bridge/fact). SYNTHETIC.
--   meta                : key/value build info (built_at, counts) for "last updated".
--
-- Run order: tables are created parents-first so the foreign keys resolve.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS game_country_stats;
DROP TABLE IF EXISTS games;
DROP TABLE IF EXISTS countries;
DROP TABLE IF EXISTS genres;
DROP TABLE IF EXISTS meta;

-- Genre dimension -----------------------------------------------------------
CREATE TABLE genres (
    genre_id            INTEGER PRIMARY KEY,
    genre_name          TEXT    NOT NULL UNIQUE,
    n_games             INTEGER NOT NULL,
    well_reviewed_share REAL    NOT NULL,   -- share of genre that is well reviewed
    median_wishlist     REAL    NOT NULL,   -- median wishlist_players in genre
    discount_coverage   REAL    NOT NULL,   -- share of genre currently on sale
    n_hidden_gems       INTEGER NOT NULL
);

-- Games (real Steam data, cleaned, + synthetic extras) -----------------------
CREATE TABLE games (
    game_id              INTEGER PRIMARY KEY,          -- Steam AppID (synthetic >= 9000001)
    name                 TEXT    NOT NULL,
    genre_id             INTEGER NOT NULL,
    primary_genre        TEXT    NOT NULL,             -- original genre (pre-merge)
    release_date         TEXT    NOT NULL,             -- ISO 'YYYY-MM-DD'
    release_year         INTEGER NOT NULL,
    release_month        INTEGER NOT NULL,             -- 1-12, for the month+year filter
    price_usd            REAL    NOT NULL,
    discount_pct         INTEGER NOT NULL,
    review_score_pct     INTEGER NOT NULL,
    total_reviews        INTEGER NOT NULL,
    months_since_release REAL    NOT NULL,
    reviews_per_month    REAL    NOT NULL,             -- secondary signal
    wishlist_players     INTEGER NOT NULL,             -- headline demand metric (synthetic)
    is_synthetic         INTEGER NOT NULL,             -- 0 = real Steam game, 1 = fabricated
    well_reviewed        INTEGER NOT NULL,             -- 0/1 boolean
    hidden_gem           INTEGER NOT NULL,             -- 0/1 boolean
    on_sale              INTEGER NOT NULL,             -- 0/1 boolean (snapshot)
    sale_price           REAL    NOT NULL,
    ever_discounted      INTEGER NOT NULL,             -- 0/1: ever been on sale (synthetic)
    last_discount_end    TEXT,                         -- ISO date of last discount end, '' if never/ongoing
    FOREIGN KEY (genre_id) REFERENCES genres (genre_id)
);

-- Country dimension (SYNTHETIC) ----------------------------------------------
CREATE TABLE countries (
    country_id    INTEGER PRIMARY KEY,
    country_name  TEXT NOT NULL,
    iso3          TEXT NOT NULL,          -- ISO-3166 alpha-3, for the choropleth
    region        TEXT NOT NULL,
    market_weight REAL NOT NULL           -- relative market size (US = 1.00)
);

-- Demand per game x country (SYNTHETIC) --------------------------------------
CREATE TABLE game_country_stats (
    game_id            INTEGER NOT NULL,
    country_id         INTEGER NOT NULL,
    players            INTEGER NOT NULL,
    wishlists          INTEGER NOT NULL,
    avg_playtime_hours REAL    NOT NULL,
    PRIMARY KEY (game_id, country_id),
    FOREIGN KEY (game_id)    REFERENCES games (game_id),
    FOREIGN KEY (country_id) REFERENCES countries (country_id)
);

-- Build metadata (for the "data last updated" line) --------------------------
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
