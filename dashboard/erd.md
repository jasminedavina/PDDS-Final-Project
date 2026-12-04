# Database — ERD & Schema

The dashboard reads from a single SQLite database, `data/steam.db`, built by
`build_db.py` from the schema in `schema.sql`.

- `games` holds the **real**, cleaned Steam data (811 games).
- `countries` and `game_country_stats` are **synthetic** (Steam has no country
  data — see `make_synthetic.py` and the README).
- `genres` is a dimension extracted from the games (one row per genre), holding
  the per-genre summary metrics the Q1/Q3 charts use.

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
        REAL    median_rpm
        REAL    discount_coverage
        INTEGER n_hidden_gems
    }

    games {
        INTEGER game_id PK "Steam AppID"
        TEXT    name
        INTEGER genre_id FK
        TEXT    primary_genre
        TEXT    release_date
        INTEGER release_year
        REAL    price_usd
        INTEGER discount_pct
        INTEGER review_score_pct
        INTEGER total_reviews
        REAL    months_since_release
        REAL    reviews_per_month
        INTEGER well_reviewed "0/1"
        INTEGER hidden_gem "0/1"
        INTEGER on_sale "0/1"
        REAL    sale_price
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
```

The full DDL (column types, constraints) is in `schema.sql`.
