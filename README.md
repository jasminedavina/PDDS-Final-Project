# 🎮 Hidden Gems Dashboard

> **Four versions, kept side by side for comparison:**
> - **[`dashboard_old/`](dashboard_old/)** — *v1*, the original retro-arcade build (6 charts,
>   synthetic `wishlist_players` demand metric). Described below.
> - **[`dashboard_v2/`](dashboard_v2/)** — *v2*, the answer-first **genre-week
>   campaign planner** built to `campaign_dashboard_brief.md`: 4 charts, players =
>   number of reviews, raw-values-only **snapshot** database. See
>   **[`dashboard_v2/README.md`](dashboard_v2/README.md)**.
> - **[`dashboard_v3/`](dashboard_v3/)** — *v3*, v2 evolved from a snapshot into a
>   **time-series** database (dated star schema: `games`/`snapshots`/`game_snapshots`
>   fact), with an "as of" date slider and a hidden-gems-over-time trend chart. The
>   newest date equals the real data, so it matches v2; earlier history is synthetic.
>   See **[`dashboard_v3/README.md`](dashboard_v3/README.md)**.
> - **[`dashboard/`](dashboard/)** — the **home-page banner planner** (current main)
>   built to `home_page_dashboard_plan.md`. New question — *which 10 games to feature
>   to boost sales?* — with **genre as a filter** and a clickable country map. Adds a
>   synthetic monthly **country history** (players, playtime, wishlists, purchases)
>   normalized as `Genre`/`Game`/`Country`/`Game_Country_Month`. Run with
>   `python make_db.py` then `python app.py`. See
>   **[`dashboard/README.md`](dashboard/README.md)**.
>
> v1–v3 run with `python build_db.py` then `python app.py`; v4 uses `python make_db.py`
> then `python app.py` — all from inside their own folder.

An interactive web dashboard that helps a gaming-platform manager choose which
**hidden gems** — well-reviewed games that few people wishlist — to feature in a
December promotion, and in which countries. Built for the 2026 PDDS (Programming
for Data-Driven Systems) final project.

Instead of ranking genres by raw popularity, it surfaces games that are genuinely
liked but still under the radar (fewer wishlist players than the median game of
their genre), then produces a **Top-10 campaign pick list**. It has a retro
**arcade theme** with a **day / night (light / dark) toggle** and two tabs:
*"How to use"* (an in-app guide) and *"Dashboard"* (six charts + the table).

## Tech Stack
- **Python** + **Pandas** / **NumPy** for data processing
- **SQLite** for storing the cleaned games dataset (`dashboard_old/data/steam.db`)
- **Plotly** + **Dash** for the interactive dashboard

## Dataset
Based on the Kaggle *"Top 1000 Steam Games 2024–2026"* CSV (genre, price,
discount, review score, total reviews, release date), cleaned and extended with
synthetic games and country-level demand.

- **1,994 games** total — 811 real + 1,183 synthetic (flagged `is_synthetic`).
- Headline metric is **`wishlist_players`**, a synthetic demand estimate: Steam
  does not publish wishlist counts, so per-game and per-country demand figures are
  generated with fixed seeds. The pipeline (`build_db.py`) rebuilds the whole
  database from the CSV + generators, so the data and schema are easy to change
  later.

## Run Locally
```bash
cd dashboard_old
pip install -r requirements.txt

python build_db.py     # builds data/steam.db from the CSV + synthetic data
python app.py          # serves the dashboard
```
Then open <http://127.0.0.1:8050> in your browser.

> The chart 6 world map loads its base geometry from Plotly's CDN, so it needs an
> internet connection the first time the page renders.

## More detail
See **[`dashboard_old/README.md`](dashboard_old/README.md)** for the full chart guide,
the database schema / ERD, filters, and how each metric is calculated.
