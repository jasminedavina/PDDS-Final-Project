# Database — ERD & Schema

The dashboard reads from a single SQLite database, `data/steam.db`, built by
`build_db.py` from the schema in `schema.sql`.

- `games` holds the cleaned Steam data (811 **real** games) plus ~1,200
  **synthetic** games (`is_synthetic = 1`), each with a synthetic
  `wishlist_players` demand metric.
- `countries` and `game_country_stats` are **synthetic** (Steam has no country
  data — see `make_synthetic.py` and the README).
- `genres` is a dimension extracted from the games (one row per genre), holding
  the per-genre summary metrics the Q1/Q3 charts use.
- `meta` is a small key/value table with build info (built_at, snapshot_date,
  counts) powering the dashboard's "data last updated" line.

## Relationships

- One **genre** has many **games** (`games.genre_id → genres.genre_id`).
- One **game** has many **game_country_stats** rows (`game_country_stats.game_id → games.game_id`).
- One **country** has many **game_country_stats** rows (`game_country_stats.country_id → countries.country_id`).
- `game_country_stats` is the bridge between games and countries; its primary
  key is the pair `(game_id, country_id)`.

## ERD (Mermaid — renders on GitHub)

```mermaid
erDiagram
    genres ||--o{ games : "classifies"
    games  ||--o{ game_country_stats : "has demand in"
    countries ||--o{ game_country_stats : "receives demand from"

    genres {
        INTEGER genre_id PK
        TEXT    genre_name "UNIQUE"
        INTEGER n_games
        REAL    well_reviewed_share
        REAL    median_wishlist
        REAL    discount_coverage
        INTEGER n_hidden_gems
    }

    games {
        INTEGER game_id PK "Steam AppID (synthetic >= 9000001)"
        TEXT    name
        INTEGER genre_id FK
        TEXT    primary_genre
        TEXT    release_date
        INTEGER release_year
        INTEGER release_month
        REAL    price_usd
        INTEGER discount_pct
        INTEGER review_score_pct
        INTEGER total_reviews
        REAL    months_since_release
        REAL    reviews_per_month
        INTEGER wishlist_players "headline demand (synthetic)"
        INTEGER is_synthetic "0/1"
        INTEGER well_reviewed "0/1"
        INTEGER hidden_gem "0/1"
        INTEGER on_sale "0/1 snapshot"
        REAL    sale_price
        INTEGER ever_discounted "0/1 (synthetic)"
        TEXT    last_discount_end "ISO date, '' if never/ongoing"
    }

    countries {
        INTEGER country_id PK
        TEXT    country_name
        TEXT    iso3
        TEXT    region
        REAL    market_weight
    }

    game_country_stats {
        INTEGER game_id PK, FK
        INTEGER country_id PK, FK
        INTEGER players
        INTEGER wishlists
        REAL    avg_playtime_hours
    }

    meta {
        TEXT key PK
        TEXT value
    }
```

(`meta` is a standalone key/value table — no foreign keys.)

The full DDL (column types, constraints) is in `schema.sql`.
