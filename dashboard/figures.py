"""
figures.py — one chart per question, each returning a Plotly figure.

Each function takes already-prepared DataFrames (filtered by the app's
year slider) plus the current genre / country selection, and returns a figure.
Keeping one function per chart means a team member can own and explain one
question without touching the others.

Palette (one consistent system):
  HIGHLIGHT  = the selected / hidden-gem colour (burnt orange)
  MUTED      = everything else (grey-blue)
  ACCENT     = secondary reference (blue)
"""

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

HIGHLIGHT = "#C9561E"   # selected genre / hidden gems
MUTED = "#9AA7B2"       # other genres / non-gems
ACCENT = "#3E6D8E"      # reference lines, secondary series
GRID = "#E6E9ED"

# A clean, shared layout applied to every figure.
def _style(fig, title):
    fig.update_layout(
        title=title,
        template="plotly_white",
        font=dict(family="Arial, sans-serif", size=13, color="#2B2B2B"),
        margin=dict(l=60, r=30, t=60, b=50),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def _empty(title, message="No matching games for this selection"):
    """A friendly placeholder when a filter leaves nothing to plot."""
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False,
                       font=dict(size=14, color=MUTED), x=0.5, y=0.5,
                       xref="paper", yref="paper")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, title)


# --- Q1: which genres are high-quality but under-engaged? -------------------
def fig_q1_genres(summary, selected_genre):
    """Bubble scatter: one bubble per genre.

    x = median reviews/month (engagement), y = well-reviewed share (quality),
    size = number of games. The shaded quadrant (low engagement + high quality)
    is where hidden-gem genres live. The selected genre is highlighted.
    """
    if summary.empty:
        return _empty("Q1 · Genre quality vs. engagement")

    s = summary.copy()
    s["well_reviewed_pct"] = s["well_reviewed_share"] * 100

    # Quadrant thresholds = the medians of the genre-level values themselves.
    x_thresh = s["median_rpm"].median()
    y_thresh = s["well_reviewed_pct"].median()

    colors = np.where(s["genre"] == selected_genre, HIGHLIGHT, MUTED)

    fig = go.Figure()

    # Shade the hidden-gem quadrant: low rpm (left of x_thresh) and high
    # quality (above y_thresh).
    fig.add_shape(
        type="rect", x0=0, x1=x_thresh, y0=y_thresh, y1=100,
        fillcolor=HIGHLIGHT, opacity=0.07, line_width=0, layer="below",
    )
    fig.add_vline(x=x_thresh, line_dash="dot", line_color=MUTED)
    fig.add_hline(y=y_thresh, line_dash="dot", line_color=MUTED)

    fig.add_trace(go.Scatter(
        x=s["median_rpm"], y=s["well_reviewed_pct"],
        mode="markers+text",
        text=s["genre"], textposition="top center",
        marker=dict(
            size=s["n_games"], sizemode="area",
            sizeref=2.0 * s["n_games"].max() / (60.0 ** 2), sizemin=6,
            color=colors, line=dict(width=1, color="white"),
        ),
        customdata=np.stack([s["genre"], s["n_games"], s["n_hidden_gems"]], axis=-1),
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Median reviews/month: %{x:.0f}<br>"
            "Well-reviewed: %{y:.0f}%<br>"
            "Games: %{customdata[1]} · Hidden gems: %{customdata[2]}"
            "<extra></extra>"
        ),
    ))

    fig.add_annotation(x=x_thresh * 0.5, y=98, text="hidden-gem quadrant",
                       showarrow=False, font=dict(color=HIGHLIGHT, size=11))
    fig = _style(fig, "Q1 · Genre quality vs. engagement")
    fig.update_xaxes(title="Median reviews / month (engagement)")
    fig.update_yaxes(title="Well-reviewed share (%)", range=[0, 105])
    return fig


# --- Q2: within a genre, which games are the hidden gems? -------------------
def fig_q2_games(df, genre):
    """Scatter of every game in `genre`: engagement (log x) vs. score (y).

    Hidden gems (good score, below-median engagement) are highlighted. Dashed
    lines mark the 85% quality bar and the genre's median reviews/month.
    """
    title = f"Q2 · Games in {genre}"
    g = df[df["genre"] == genre].copy()
    if g.empty:
        return _empty(title)

    median_rpm = g["reviews_per_month"].median()

    fig = go.Figure()
    for is_gem, color, name in [
        (False, MUTED, "Other games"),
        (True, HIGHLIGHT, "Hidden gem"),
    ]:
        part = g[g["hidden_gem"] == is_gem]
        if part.empty:
            continue
        fig.add_trace(go.Scatter(
            x=part["reviews_per_month"], y=part["Review_Score_Pct"],
            mode="markers", name=name,
            marker=dict(size=9, color=color, opacity=0.8,
                        line=dict(width=0.5, color="white")),
            customdata=np.stack(
                [part["Name"], part["Price_USD"], part["Total_Reviews"]], axis=-1
            ),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Reviews/month: %{x:.0f}<br>"
                "Score: %{y}%<br>"
                "Price: $%{customdata[1]:.2f} · Reviews: %{customdata[2]:,}"
                "<extra></extra>"
            ),
        ))

    fig.add_hline(y=85, line_dash="dash", line_color=ACCENT,
                  annotation_text="85% quality bar", annotation_position="top left")
    fig.add_vline(x=median_rpm, line_dash="dash", line_color=ACCENT,
                  annotation_text="genre median", annotation_position="top right")

    fig = _style(fig, title)
    fig.update_xaxes(title="Reviews / month (log scale)", type="log")
    fig.update_yaxes(title="Review score (%)")
    fig.update_layout(legend=dict(orientation="h", y=-0.2))
    return fig


# --- Q3: which genres are already being promoted (discounted)? --------------
def fig_q3_promotion(summary, genre):
    """Horizontal bar: share of each genre currently on sale, selected genre
    highlighted. A low bar for a hidden-gem genre = promotion headroom."""
    title = "Q3 · Discount coverage by genre"
    if summary.empty:
        return _empty(title)

    s = summary.sort_values("discount_coverage").copy()
    s["pct"] = s["discount_coverage"] * 100
    colors = np.where(s["genre"] == genre, HIGHLIGHT, MUTED)

    fig = go.Figure(go.Bar(
        x=s["pct"], y=s["genre"], orientation="h",
        marker_color=colors,
        text=s["pct"].round(0).astype(int).astype(str) + "%",
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>%{x:.0f}% of games on sale<extra></extra>",
    ))
    fig = _style(fig, title)
    fig.update_xaxes(title="Games on sale (%)", range=[0, s["pct"].max() * 1.2])
    fig.update_yaxes(title="")
    return fig


# --- Q4: in which countries is interest most untapped? ----------------------
def fig_q4_countries(stats, genre):
    """Choropleth of wishlists-per-player for hidden gems in `genre`.

    High wishlists relative to current players = lots of interest that has not
    yet converted to playing -> the most untapped markets.
    """
    title = f"Q4 · Untapped interest for {genre} hidden gems"
    sel = stats[(stats["genre"] == genre) & (stats["hidden_gem"])]
    if sel.empty:
        return _empty(title, "No hidden gems in this genre for the selected years")

    by_country = sel.groupby(["iso3", "country_name"], as_index=False).agg(
        players=("players", "sum"), wishlists=("wishlists", "sum")
    )
    # Wishlists per player: the untapped-interest ratio.
    by_country["wpp"] = by_country["wishlists"] / by_country["players"].replace(0, np.nan)

    fig = px.choropleth(
        by_country, locations="iso3", locationmode="ISO-3", color="wpp",
        hover_name="country_name",
        color_continuous_scale=["#F0E4DA", HIGHLIGHT],
        labels={"wpp": "Wishlists / player"},
    )
    fig.update_traces(
        customdata=np.stack([by_country["players"], by_country["wishlists"]], axis=-1),
        hovertemplate=(
            "<b>%{hovertext}</b><br>Wishlists/player: %{z:.2f}<br>"
            "Players: %{customdata[0]:,} · Wishlists: %{customdata[1]:,}<extra></extra>"
        ),
    )
    fig = _style(fig, title)
    fig.update_geos(showframe=False, showcoastlines=False, projection_type="natural earth")
    fig.update_layout(coloraxis_colorbar=dict(title="Wishlists/<br>player"))
    return fig


# --- Output: the top-10 campaign table --------------------------------------
def top10_table(df, stats, genre, country):
    """Return the columns + rows for the top-10 campaign DataTable.

    Candidates: hidden gems in `genre` that are NOT already on sale (no point
    featuring what's already promoted). Ranked by average playtime — in the
    selected country if one is chosen, otherwise the player-weighted average
    across all countries (how sticky the game is where people actually play).

    Returns (columns, data) ready for dash_table.DataTable.
    """
    cand = df[(df["genre"] == genre) & (df["hidden_gem"]) & (~df["on_sale"])].copy()

    s = stats[stats["genre"] == genre]
    if country:
        # Playtime in the chosen country only.
        pt = (s[s["country_name"] == country]
              .groupby("game_id")["avg_playtime_hours"].mean())
    else:
        # Player-weighted average playtime across countries.
        grp = s.groupby("game_id")
        weighted = grp.apply(
            lambda d: np.average(d["avg_playtime_hours"], weights=d["players"])
            if d["players"].sum() > 0 else d["avg_playtime_hours"].mean(),
            include_groups=False,
        )
        pt = weighted

    cand["avg_playtime"] = cand["AppID"].map(pt)
    cand = cand.sort_values("avg_playtime", ascending=False).head(10).reset_index(drop=True)

    rows = []
    for i, r in cand.iterrows():
        rows.append({
            "rank": i + 1,
            "name": r["Name"],
            "score": f"{int(r['Review_Score_Pct'])}%",
            "rpm": round(r["reviews_per_month"]),
            "price": f"${r['Price_USD']:.2f}",
            "playtime": f"{r['avg_playtime']:.1f} h" if pd.notna(r["avg_playtime"]) else "—",
        })

    columns = [
        {"name": "#", "id": "rank"},
        {"name": "Game", "id": "name"},
        {"name": "Score", "id": "score"},
        {"name": "Reviews/mo", "id": "rpm"},
        {"name": "Price", "id": "price"},
        {"name": "Avg playtime", "id": "playtime"},
    ]
    return columns, rows
