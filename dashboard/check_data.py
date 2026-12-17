"""
check_data.py — sanity checks for the Home Page Dashboard DB (v4).

Prints PASS/FAIL for each check in plan section 11. Run after make_db.py.
"""

import sqlite3

import numpy as np

import metrics

DB = "steam.db"


def main():
    conn = sqlite3.connect(DB)
    ok = True

    def check(name, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(f"[{'PASS' if passed else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))

    # 1. Foreign keys all resolve.
    bad = conn.execute("PRAGMA foreign_key_check").fetchall()
    check("1. All foreign keys resolve", len(bad) == 0, f"{len(bad)} broken")

    # 2. No negative numeric values.
    neg = conn.execute(
        "SELECT COUNT(*) FROM Game_Country_Month WHERE players<0 OR playtime_hours<0 "
        "OR wishlists_added<0 OR purchases<0").fetchone()[0]
    check("2. No negative players/playtime/wishlists/purchases", neg == 0, f"{neg} bad rows")

    # 3. Every game has 10 countries x 12 months = 120 rows.
    rows = conn.execute(
        "SELECT game_id, COUNT(*) c FROM Game_Country_Month GROUP BY game_id").fetchall()
    bad3 = [g for g, c in rows if c != 120]
    n_games = conn.execute("SELECT COUNT(*) FROM Game").fetchone()[0]
    check("3. Every game has exactly 120 (10x12) rows",
          len(bad3) == 0 and len(rows) == n_games, f"{len(bad3)} games off")

    # 4. reviews and players are not a copy (corr < 0.9).
    f = metrics.compute(conn, "All", "All")
    corr = float(np.corrcoef(f["total_reviews"], f["avg_players"])[0, 1])
    check("4. corr(total_reviews, players) < 0.9", corr < 0.9, f"corr={corr:.3f}")

    # 5. All four Chart-2 boxes have >= 5 trusted games (All/All).
    t = f[f["trusted"]]
    tl = int(((t["players_pct"] < 50) & (t["hours_pct"] >= 50)).sum())
    tr = int(((t["players_pct"] >= 50) & (t["hours_pct"] >= 50)).sum())
    bl = int(((t["players_pct"] < 50) & (t["hours_pct"] < 50)).sum())
    br = int(((t["players_pct"] >= 50) & (t["hours_pct"] < 50)).sum())
    check("5. All four Chart-2 boxes have >=5 trusted games",
          min(tl, tr, bl, br) >= 5, f"TL={tl} TR={tr} BL={bl} BR={br}")

    # 6. Featured (All/All, N=10) has exactly 10, all trusted and candidate.
    top = metrics.featured_table(f)
    top_rows = f[f["featured"]]
    check("6. Featured (N=10) has exactly 10, all trusted & candidate",
          len(top) == 10 and bool(top_rows["trusted"].all()) and bool(top_rows["candidate"].all()),
          f"{len(top)} featured")

    # 7. Featured set differs for at least two countries.
    t1 = set(metrics.featured_table(metrics.compute(conn, "All", 1))["game_id"])
    t7 = set(metrics.featured_table(metrics.compute(conn, "All", 7))["game_id"])
    check("7. Featured set differs between two countries", t1 != t7,
          f"USA vs JPN share {len(t1 & t7)}/10")

    conn.close()
    print("\n" + ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
