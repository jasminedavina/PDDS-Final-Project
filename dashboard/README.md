# Steam Home Page Dashboard (v4)

An answer-first dashboard for a **Steam Store Merchandising & Promotions Manager**:
it recommends which games to feature in next month's top banner to boost sales, how
many to feature, and in what order.

**Main question:** *Which games should we feature in next month's top banner?*

**Decision rule:** Feature well-reviewed games that keep players engaged but that
few people play yet, ranked by how fast they are growing and how many people are
waiting to buy them.

Three tabs, driven by shared sidebar controls (genre, country, and a
**"Games to feature" slider** that sets how many games, N, make the banner):

1. **The Pick** — the N featured games (ranked list), three funnel KPIs, and a
   "how the featured list is chosen" explainer.
2. **Evidence** — the four supporting charts (review quality, engagement scatter,
   growth, pent-up demand).
3. **Homepage order** — compare selected featured games' **players-per-month** and
   **revenue-per-month** trends, plus a **scorecard heatmap** that ranks them
   (top = first banner slot) across Rating, Players, Revenue, Growth and Demand.

---

## How to run

```bash
pip install -r requirements.txt
python make_db.py       # builds steam.db (real data + synthetic history)
python check_data.py    # sanity checks — should print ALL CHECKS PASSED
python app.py           # opens on http://localhost:8054
```

---

## Metrics (all computed in `metrics.py`, never stored in the DB)

| Metric | Definition |
|---|---|
| Review label | ≥95 Overwhelmingly Positive · 80–94 Very Positive · 70–79 Mostly Positive · 40–69 Mixed · <40 Negative |
| **Trusted** | review score ≥ 80% **and** total reviews ≥ 1,000 |
| Players | average monthly players over the 12 months |
| Hours per player | SUM(playtime) ÷ SUM(players) |
| **Candidate** | trusted **and** engagement in the top half **and** players in the bottom half (ranked among trusted games in the current filter) |
| Growth % | (players last 3 months − previous 3 months) ÷ previous 3 months × 100 |
| Wishlist ratio | SUM(wishlists added) ÷ SUM(purchases) |
| **Revenue** | SUM(purchases) × price × (1 − discount) — **derived**, not stored |
| Growth score / Demand score | rank (0–100) of growth % / wishlist ratio among candidates |
| **Final score** | (growth score + demand score) ÷ 2 |
| **Featured (top N)** | the N candidates with the highest final score (N set by the slider) |
| **Placement score** | mean of Rating, Revenue, Growth, Demand (0–100) among the featured games — orders the home-page scorecard |

If fewer than N candidates exist for a filter, all of them are shown and the
answer subtitle says so.

---

## Real vs synthetic data

**Real** (from `data/steam_games_2026.csv` — Kaggle "Top Steam Games", snapshot
~early 2026), stored in the `Game` / `Genre` tables:

- game name, genre, release date, price, discount, **review score %**, total reviews

**Synthetic** (generated in `make_db.py` with a fixed seed, `rng(42)`):

- **Topped-up games** — small genres (Massively Multiplayer, Sports, Early Access,
  "Unknown") are filled with synthetic games so **every genre has at least 15**.
  These rows carry `is_synthetic = 1` in `Game`, are labelled with a **"sample"**
  chip in the UI, and total 39 of the 1,039 games.
- **`Country` and `Game_Country_Month` tables** — 10 countries; **12 monthly
  observations (2025-12 → 2026-11)**; **players, playtime hours, wishlists added,
  purchases** per game × country × month. Revenue is derived from purchases
  (above), not stored.

Steam publishes no player history, playtime, wishlist or country-level data, so
those are modelled. Players are **not** a fixed multiple of reviews (the review-to-
player factor varies by genre, plus strong random noise — verified correlation
< 0.9), hours-per-player is drawn independently of players, ~15% of games are put
on a growth trend, and each game's monthly totals are split across countries by
market size × a per-country genre preference, so **the featured set changes when you
pick a different country**. Price-sensitive markets wishlist and wait for sales more,
so demand varies by country.

The dropped CSV columns (`Estimated_Owners` = reviews × 30, `24h_Peak_Players`
mostly 0, `Steam_Deck_Status` always "Unknown", `All_Tags` unused) are not stored.

---

## Database (normalized, raw values only)

```
Genre 1─* Game 1─* Game_Country_Month *─1 Country
```

`Game` holds raw store values; `Game_Country_Month` holds the raw monthly country
numbers. No averages, percentages, ranks, flags or scores are stored — every
metric above is recomputed in `metrics.py` for the current filters.

---

## Files

| File | Purpose |
|---|---|
| `schema.sql` | CREATE TABLE statements |
| `make_db.py` | builds `steam.db`: loads real data + generates synthetic history |
| `metrics.py` | SQL queries (JOINs) + all calculations, one helper per chart |
| `figures.py` | one function per chart, returns a Plotly figure |
| `app.py` | Dash layout + callbacks (one main callback keeps charts in sync) |
| `check_data.py` | sanity checks (prints PASS/FAIL) |
