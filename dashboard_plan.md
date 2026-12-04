# Hidden Gems Dashboard — Build Plan

Build an interactive Plotly Dash dashboard from the Steam CSV (`steam_games_2026.csv`, 1,000 games), plus synthetic country data. Build **all four question charts and the output table** now. The team will later decide which member owns which chart, so keep each chart in its own function.

## Context

- **User:** a gaming platform manager.
- **Goal:** more players and profit for *hidden gems*, meaning well-reviewed games that few people play.
- **Decision:** which top 10 hidden gems to feature in the December campaign (10 featured slots), and in which countries.
- **Question order, wide to narrow:**
  1. **Q1:** Which **genres** are high-quality but under-engaged?
  2. **Q2:** Within those genres, which **games** are hidden gems?
  3. **Q3:** Which of these are already being promoted (discounted)?
  4. **Q4:** In which **countries** is there the most untapped interest?
  5. **Output:** a top 10 campaign table. This is the result of Q1–Q4, not a question of its own.

## Input data

`steam_games_2026.csv` columns: `AppID, Name, Release_Date, Primary_Genre, All_Tags, Price_USD, Discount_Pct, Review_Score_Pct, Total_Reviews, Steam_Deck_Status, Estimated_Owners, 24h_Peak_Players`

Known issues:
- `Release_Date` is `YYYY-MM-DD`, but 2 rows are unparseable (`NaN`, `"April 2026"`). Drop them.
- About 10% of rows have `Total_Reviews = 0` (unreleased or unreviewed). Drop them.
- `Estimated_Owners` is just `Total_Reviews × 30`. Don't use it.
- `24h_Peak_Players` is mostly 0. Don't use it.
- `Steam_Deck_Status` is always "Unknown". Don't use it.
- Action makes up about 58% of games, so always compare genres with medians or shares, never totals.
- **Snapshot date:** the newest reviewed release is 2026-03-13, so use **`SNAPSHOT = 2026-03-20`**.

## Files to create

```
dashboard/
├── data.py            # load_data(): cleaning + derived columns (real data only)
├── make_synthetic.py  # writes countries.csv + game_country_stats.csv (seeded)
├── figures.py         # one function per question, each returns a Plotly figure
├── app.py             # Dash layout + callbacks
├── data/              # steam_games_2026.csv, countries.csv, game_country_stats.csv
├── screenshots/       # one PNG per chart
└── README.md          # how to run, data notes, AI acknowledgement
```

## Step 1: `data.py`

`load_data(path) -> pd.DataFrame`:
1. Parse `Release_Date` with `format="%Y-%m-%d", errors="coerce"`, then drop rows with no date.
2. Drop rows where `Total_Reviews == 0`.
3. Add `months_since_release = (SNAPSHOT - release_date).days / 30.44`, then drop rows under 3 months (released after about 2025-12-20).
4. Add `reviews_per_month = Total_Reviews / months_since_release`.
5. Add `well_reviewed = (Review_Score_Pct >= 85) & (Total_Reviews >= 1000)`.
6. Add `genre`: `Primary_Genre`, with genres of fewer than 20 games (after filtering) merged into `"Other"`.
7. Add `genre_median_rpm` (median `reviews_per_month` within the genre).
8. Add `hidden_gem = well_reviewed & (reviews_per_month < genre_median_rpm)`.
9. Add `on_sale = Discount_Pct > 0` and `sale_price = Price_USD * (1 - Discount_Pct / 100)`.
10. Add `release_year`.

Also add `genre_summary(df)`: per genre, the number of games, `well_reviewed_share`, `median_rpm`, `discount_coverage` (share of games on sale) and `n_hidden_gems`.

Constants go at the top of the file: `SNAPSHOT`, `MIN_MONTHS = 3`, `WELL_REVIEWED_SCORE = 85`, `WELL_REVIEWED_MIN_REVIEWS = 1000`, `MIN_GENRE_SIZE = 20`.

## Step 2: `make_synthetic.py` (seed = 42)

The Steam data has no country information, so these two tables are **synthetic**. Say this in the README and in code comments.

**`countries.csv`:** `country_id, country_name, iso3, region, market_weight`

| country | iso3 | region | market_weight |
|---|---|---|---|
| United States | USA | North America | 1.00 |
| China | CHN | East Asia | 0.95 |
| Russia | RUS | Europe | 0.45 |
| Germany | DEU | Europe | 0.40 |
| Brazil | BRA | South America | 0.35 |
| United Kingdom | GBR | Europe | 0.30 |
| Japan | JPN | East Asia | 0.25 |
| South Korea | KOR | East Asia | 0.20 |
| Indonesia | IDN | Southeast Asia | 0.15 |
| Taiwan | TWN | East Asia | 0.10 |

**`game_country_stats.csv`:** `game_id, country_id, players, wishlists, avg_playtime_hours`, one row per cleaned game × country (about 8,000 rows).

How the values are generated (keep it simple and documented):
- `genre_affinity[country][genre]`: default 1.0, with a few deliberate patterns, for example Casual ×1.8 in Japan and Indonesia, RPG ×1.5 in Japan, Strategy ×1.5 in Germany and Russia, Action ×1.3 in the USA and Brazil. List them all in one dictionary at the top of the file.
- `players = round(reviews_per_month × 30 × market_weight × genre_affinity × lognormal(0, 0.3))`
- `wishlists = round(players × ratio)`, where `ratio = 0.8 × (1.6 if well_reviewed else 1.0) × (1.4 if hidden_gem else 1.0) × genre_affinity^0.5 × lognormal(0, 0.25)`. This builds in more untapped interest for under-exposed good games.
- `avg_playtime_hours = lognormal(mean = log(5 + Review_Score_Pct / 10), sigma = 0.4)`, rounded to 1 decimal place. Better-reviewed games keep players longer.
- Clip all values to at least 0.

## Step 3: `figures.py`

Each function takes already-filtered DataFrames and returns a `plotly.graph_objects.Figure`.

| Function | Question | Chart | Encoding |
|---|---|---|---|
| `fig_q1_genres(summary, selected_genre)` | Q1 | Bubble scatter | x = `median_rpm`, y = `well_reviewed_share` (%), size = games, one bubble per genre. Shade the hidden-gem quadrant (x below the median of the genre medians, y above it) and highlight `selected_genre` |
| `fig_q2_games(df, genre)` | Q2 | Scatter | One dot per game in `genre`. x = `reviews_per_month` (log scale), y = `Review_Score_Pct`. Colour = hidden gem vs. not, dashed lines at 85% and at the genre median rpm. Hover: name, price, reviews |
| `fig_q3_promotion(summary, genre)` | Q3 | Horizontal bar | `discount_coverage` by genre, sorted, with `genre` highlighted. Optionally a second bar: share of that genre's hidden gems on sale |
| `fig_q4_countries(stats, genre)` | Q4 | Choropleth (`px.choropleth`, `locations = iso3`) | Wishlists per player (`sum(wishlists) / sum(players)`) for hidden gems in `genre`, by country |
| `top10_table(df, stats, genre, country)` | Output | `dash_table.DataTable` | Hidden gems in `genre`, not on sale, ranked by `avg_playtime_hours` (in `country` if one is selected, else the player-weighted average). Columns: rank, name, review score, reviews/month, price, avg playtime |

Use one consistent palette: highlight `#C9561E`, other items grey/blue.

## Step 4: `app.py` (Dash)

Layout: one page.
1. Header: "Hidden Gems Dashboard", plus a **release-year RangeSlider** and a **genre dropdown**, defaulting to the top hidden-gem genre by `well_reviewed_share` among the low-rpm genres.
2. A KPI row: number of hidden-gem genres, % of the selected genre's hidden gems on sale, and the top country by wishlists per player.
3. Grid: Q1 | Q2 on the first row, Q3 | Q4 on the second, then the top 10 table full width.

Interactions (callbacks):
- **Release-year slider** filters the data, so all charts and the table update.
- **Clicking a bubble in Q1** sets the genre dropdown, which updates Q2, Q3, Q4, the table and the KPIs.
- **Clicking a country on the Q4 map** sets the selected country, which re-ranks the table for that country. A "clear country" button resets it.

Run with `python app.py`, then open `http://127.0.0.1:8050`.

## Step 5: Verify

- **Sanity checks on the real data:** print `genre_summary`. Casual should be about 75% well-reviewed with a low median rpm (about 400). Action should be about 50% with a high rpm. If a different genre comes out as the main hidden-gem genre, report it; don't force Casual.
- **Synthetic data:** check that totals by country follow `market_weight`, that the patterns in the `genre_affinity` dictionary appear in the Q4 map, and that there are no negative values or NaNs.
- **The app:** run it, click through every interaction, and check that each chart updates.
- **Screenshots:** save one PNG per chart to `screenshots/`, using `fig.write_image` (kaleido) or Playwright.

## Step 6: README.md

Include:
- How to install and run.
- The data rules: the filters, the snapshot date, and the definitions of reviews per month, well-reviewed and hidden gem.
- A clear statement that **`countries.csv` and `game_country_stats.csv` are synthetic**, plus the affinity patterns that were built in.
- Which chart answers which question.
- An AI acknowledgement: "Code drafted with AI assistance (Claude); reviewed, run and verified by [name]."

## Constraints

- Python 3, using `pandas`, `plotly` and `dash` only (plus `kaleido` for screenshots).
- No hard-coded numbers in the charts. Everything is computed from data.
- Keep code readable for a student who must explain and modify it: short functions and brief comments.
