# 🎮 Hidden Gems Dashboard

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
- **SQLite** for storing the cleaned games dataset (`dashboard/data/steam.db`)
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
cd dashboard
pip install -r requirements.txt

python build_db.py     # builds data/steam.db from the CSV + synthetic data
python app.py          # serves the dashboard
```
Then open <http://127.0.0.1:8050> in your browser.

> The chart 6 world map loads its base geometry from Plotly's CDN, so it needs an
> internet connection the first time the page renders.

## More detail
See **[`dashboard/README.md`](dashboard/README.md)** for the full chart guide,
the database schema / ERD, filters, and how each metric is calculated.
