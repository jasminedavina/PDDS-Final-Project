# 🎮 Steam Home-Page Planner

An interactive dashboard that answers one question for a Steam promotions
manager: **which games should we feature on the home-page banner next month?**

It surfaces games that are well-reviewed and genuinely engaging but that few
people have discovered yet, then ranks them by recent **player growth** and
**pent-up demand** (how many people are waiting to buy vs. have bought) to
produce a Top-N pick list. You choose the genre, country and how many banner
slots to fill. Built for the 2026 PDDS (Programming for Data-Driven Systems)
final project.

Built with **Python**, **Pandas / NumPy**, **SQLite** and **Plotly Dash**.
Review scores and game details are real (Kaggle *Top Steam Games*); the
engagement figures (players, playtime, wishlists, purchases) are synthetic.

## Run it

```bash
cd dashboard
pip install -r requirements.txt

python make_db.py      # builds steam.db from the CSV + synthetic data
python app.py          # serves the dashboard
```

Then open <http://127.0.0.1:8054> in your browser.

See **[`dashboard/README.md`](dashboard/README.md)** for the full chart guide,
the database schema and how each metric is calculated.

---

The earlier retro-arcade version is kept for reference in
**[`dashboard_old/`](dashboard_old/)**.
