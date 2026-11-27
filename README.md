# 🎮 Steam Genre Promotion Dashboard

An interactive web dashboard that helps a store/marketing manager decide **which game genres to promote more**. Built for the 2026 PDDS (Programming for Data-Driven Systems) final project.

The dashboard compares genres on review scores, popularity (owners, reviews, peak players), pricing, and discounts, so the manager can spot genres that perform well and are worth pushing in promotions.

## Tech Stack
- **Python** + **Pandas** for data processing
- **SQLite** for storing the Steam games dataset
- **Plotly** + **Dash** for the interactive dashboard

## Dataset
`steam_games_2026.csv`: Steam games with genre, tags, price, discount, review score, total reviews, estimated owners, and peak player counts.

## Run Locally
```bash
pip install -r requirements.txt
python app.py
```
Then open http://127.0.0.1:8050 in your browser.
