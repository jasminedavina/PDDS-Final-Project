"""
figures.py — one chart per dashboard question, each returning a Plotly figure.

Six charts (to mirror the reference dashboard) + the top-10 table:
  1. fig_q1_genres   — Which genres are loved but wishlisted less?  (bubble)
  2. fig_gem_share   — What share of each genre is a hidden gem?    (stacked bar)
  3. fig_q2_games    — Which games are hidden gems?                 (scatter)
  4. fig_q3_promotion— Which genres are already on sale?            (bar)
  5. fig_gem_price   — At what price are hidden gems?               (histogram)
  6. fig_q4_countries— Where do people want games most?             (choropleth)
  + top10_table      — the campaign pick list.

Each function takes already-prepared DataFrames (filtered by the app's period
range) plus the current genre / country selection. `genre == GENRE_ALL` means
"don't restrict to one genre" (the dashboard's All-genres mode).

Palette (one consistent system):
  HIGHLIGHT  = hidden gem / worth-promoting / selected (burnt orange)
  ACCENT     = well reviewed but already popular / reference lines (blue)
  MUTED      = everything else (grey-blue)
"""

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

HIGHLIGHT = "#E8792E"   # hidden gem / worth promoting / selected (reads on both themes)
MUTED = "#9AA7B2"       # other genres / non-gems / lower rated
ACCENT = "#4E90C0"      # well-reviewed-popular, reference lines, secondary series
GRID = "#E6E9ED"

GENRE_ALL = "All genres"   # sentinel for "no genre restriction"

FONT = "Space Mono, ui-monospace, monospace"            # arcade skin
FONT_PLAIN = "League Spartan, Inter, 'Segoe UI', system-ui, sans-serif"  # plain skin


def apply_skin(fig, skin="arcade"):
    """Switch a built figure's font to match the active UI skin.

    The colour system is shared across skins (the orange/blue/grey palette reads
    well in both the arcade and the plain UI), so only the font family changes:
    the retro monospace for "arcade", a clean sans for "plain". Plotly merges the
    font dict, so the per-element sizes/colours set in `_style` are preserved,
    and the title inherits this family too.
    """
    fig.update_layout(font=dict(family=FONT_PLAIN if skin == "plain" else FONT))
    return fig


def _theme(dark):
    """Chrome colours for the current theme (data colours stay constant)."""
    if dark:
        return dict(font="#e8e9f5", grid="rgba(255,255,255,0.09)",
                    axis="#9aa0c8", land="#2a2d4a", template="plotly_dark")
    return dict(font="#2B2B2B", grid=GRID, axis="#5b6166",
                land="#ECECEC", template="plotly_white")


def _in_genre(df, genre):
    """Rows for `genre`, or all rows when genre is the All-genres sentinel."""
    if genre == GENRE_ALL:
        return df
    return df[df["genre"] == genre]


def _genre_noun(genre):
    """'Action' -> 'Action', All-sentinel -> 'all genres' (for titles)."""
    return "all genres" if genre == GENRE_ALL else genre


# A clean, shared layout applied to every figure (theme-aware).
def _style(fig, title, dark=False):
    t = _theme(dark)
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=t["font"])),
        template=t["template"],
        font=dict(family=FONT, size=13, color=t["font"]),
        margin=dict(l=60, r=30, t=54, b=50),
        height=400,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(font=dict(color=t["font"])),
    )
    fig.update_xaxes(gridcolor=t["grid"], zeroline=False,
                     linecolor=t["grid"], tickfont=dict(color=t["axis"]),
                     title_font=dict(color=t["axis"]))
    fig.update_yaxes(gridcolor=t["grid"], zeroline=False,
                     linecolor=t["grid"], tickfont=dict(color=t["axis"]),
                     title_font=dict(color=t["axis"]))
    return fig


def _empty(title, message="No matching games for this selection", dark=False):
    """A friendly placeholder when a filter leaves nothing to plot."""
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False,
                       font=dict(size=14, color=MUTED), x=0.5, y=0.5,
                       xref="paper", yref="paper")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _style(fig, title, dark)


# --- 1: Which genres are loved but wishlisted less? -------------------------
def fig_q1_genres(summary, selected_genre, dark=False):
    """Bubble scatter: one bubble per genre.

    x = median wishlist players (demand, log scale), y = well-reviewed share
    (quality), size = number of games. Genres in the low-demand + high-quality
    corner ("worth promoting") are orange; the rest grey. The selected genre is
    outlined.
    """
    if summary.empty:
        return _empty("1 · Which genres are loved but wishlisted less?", dark=dark)

    s = summary.copy()
    s["well_reviewed_pct"] = s["well_reviewed_share"] * 100

    # Quadrant thresholds = the medians of the genre-level values themselves.
    x_thresh = s["median_wishlist"].median()
    y_thresh = s["well_reviewed_pct"].median()
    x_min = max(1, s["median_wishlist"].min() * 0.8)

    # "Worth promoting" = low demand (left of x_thresh) AND high quality (above).
    worth = (s["median_wishlist"] < x_thresh) & (s["well_reviewed_pct"] >= y_thresh)
    colors = np.where(worth, HIGHLIGHT, MUTED)
    sel_outline = "#FFD24A" if dark else "#2B2B2B"
    base_outline = "#1c1f3d" if dark else "white"
    line_w = np.where(s["genre"] == selected_genre, 3, 1)
    line_c = np.where(s["genre"] == selected_genre, sel_outline, base_outline)

    fig = go.Figure()

    # Shade the "worth promoting" quadrant. x0 > 0 because the axis is log.
    fig.add_shape(
        type="rect", x0=x_min, x1=x_thresh, y0=y_thresh, y1=100,
        fillcolor=HIGHLIGHT, opacity=0.07, line_width=0, layer="below",
    )
    fig.add_vline(x=x_thresh, line_dash="dot", line_color=MUTED)
    fig.add_hline(y=y_thresh, line_dash="dot", line_color=MUTED)

    fig.add_trace(go.Scatter(
        x=s["median_wishlist"], y=s["well_reviewed_pct"],
        mode="markers+text",
        text=s["genre"], textposition="top center",
        marker=dict(
            size=s["n_games"], sizemode="area",
            sizeref=2.0 * s["n_games"].max() / (60.0 ** 2), sizemin=6,
            color=colors, line=dict(width=line_w, color=line_c),
        ),
        customdata=np.stack([s["genre"], s["n_games"], s["n_hidden_gems"]], axis=-1),
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Median wishlist players: %{x:,.0f}<br>"
            "Well-reviewed: %{y:.0f}%<br>"
            "Games: %{customdata[1]} · Hidden gems: %{customdata[2]}"
            "<extra></extra>"
        ),
        showlegend=False,
    ))

    # Legend proxies: "Worth promoting" (orange) / "Other genres" (grey).
    for name, col in [("Worth promoting", HIGHLIGHT), ("Other genres", MUTED)]:
        fig.add_trace(go.Scatter(
            x=[None], y=[None], mode="markers", name=name,
            marker=dict(size=11, color=col), showlegend=True,
        ))

    fig.add_annotation(x=x_min, y=99, text="worth-promoting zone", xanchor="left",
                       showarrow=False, font=dict(color=HIGHLIGHT, size=11))
    fig = _style(fig, "1 · Which genres are loved but wishlisted less?", dark)
    fig.update_xaxes(title="Median wishlist players (further left = fewer) · log",
                     type="log")
    fig.update_yaxes(title="Well-reviewed share (%)", range=[0, 108])
    fig.update_layout(legend=dict(orientation="h", y=-0.22, x=0))
    return fig


# --- 2: What share of each genre is a hidden gem? ---------------------------
def fig_gem_share(summary, selected_genre, dark=False):
    """Stacked horizontal bar per genre: hidden gem / well-reviewed-popular /
    lower rated, as a share of the genre's games. Sorted by gem share."""
    title = "2 · What share of each genre is a hidden gem?"
    if summary.empty:
        return _empty(title, dark=dark)

    s = summary.copy()
    s["n_well"] = (s["well_reviewed_share"] * s["n_games"]).round().astype(int)
    s["gem"] = s["n_hidden_gems"].astype(int)
    s["well_popular"] = (s["n_well"] - s["gem"]).clip(lower=0)
    s["lower"] = (s["n_games"] - s["n_well"]).clip(lower=0)
    s["gem_share"] = s["gem"] / s["n_games"] * 100
    s["pop_share"] = s["well_popular"] / s["n_games"] * 100
    s["low_share"] = s["lower"] / s["n_games"] * 100
    s = s.sort_values("gem_share").reset_index(drop=True)

    fig = go.Figure()
    for col_share, col_n, color, name in [
        ("gem_share", "gem", HIGHLIGHT, "Hidden gem"),
        ("pop_share", "well_popular", ACCENT, "Well reviewed, already popular"),
        ("low_share", "lower", MUTED, "Lower rated"),
    ]:
        fig.add_trace(go.Bar(
            y=s["genre"], x=s[col_share], orientation="h", name=name,
            marker_color=color,
            customdata=np.stack([s["genre"], s[col_n], s["n_games"]], axis=-1),
            hovertemplate=("<b>%{customdata[0]}</b> · " + name +
                           "<br>%{customdata[1]} of %{customdata[2]} games "
                           "(%{x:.0f}%)<extra></extra>"),
        ))

    fig = _style(fig, title, dark)
    fig.update_layout(barmode="stack",
                      legend=dict(orientation="h", y=-0.18, x=0))
    fig.update_xaxes(title="Share of genre's games (%)", range=[0, 100])
    fig.update_yaxes(title="")
    # Mark the selected genre (Plotly can't colour individual ticks easily).
    if selected_genre != GENRE_ALL and selected_genre in set(s["genre"]):
        fig.add_annotation(
            x=0, y=selected_genre, text="◀ selected", xanchor="right",
            xshift=-6, showarrow=False, font=dict(color=HIGHLIGHT, size=10),
        )
    return fig


# --- 3: Which games are hidden gems? ----------------------------------------
def fig_q2_games(df, genre, dark=False):
    """Scatter of games: wishlist players (log x) vs. score (y). Hidden gems
    (good score, below-median wishlist demand) are orange. Dashed lines mark the
    85% quality bar and the genre's median wishlist players."""
    noun = _genre_noun(genre)
    title = f"3 · Which games are hidden gems? — {noun}"
    g = _in_genre(df, genre).copy()
    if g.empty:
        return _empty(title, dark=dark)

    median_wishlist = g["wishlist_players"].median()

    fig = go.Figure()
    # De-emphasise the "other games" (small + faint) so the orange hidden gems
    # read clearly even with ~2,000 points. Scattergl (WebGL) keeps that many
    # markers crisp and fast.
    for is_gem, color, name, size, op, lw in [
        (False, MUTED, "Other games", 4.5, 0.22, 0),
        (True, HIGHLIGHT, "Hidden gem", 8, 0.92, 0.6),
    ]:
        part = g[g["hidden_gem"] == is_gem]
        if part.empty:
            continue
        fig.add_trace(go.Scattergl(
            x=part["wishlist_players"], y=part["Review_Score_Pct"],
            mode="markers", name=name,
            marker=dict(size=size, color=color, opacity=op,
                        line=dict(width=lw, color="white")),
            customdata=np.stack(
                [part["Name"], part["Price_USD"], part["Total_Reviews"]], axis=-1
            ),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Wishlist players: %{x:,.0f}<br>"
                "Score: %{y}%<br>"
                "Price: $%{customdata[1]:.2f} · Reviews: %{customdata[2]:,}"
                "<extra></extra>"
            ),
        ))

    fig.add_hline(y=85, line_dash="dash", line_color=ACCENT,
                  annotation_text="85% quality bar", annotation_position="top left")
    fig.add_vline(x=median_wishlist, line_dash="dash", line_color=ACCENT,
                  annotation_text="median", annotation_position="top right")

    fig = _style(fig, title, dark)
    fig.update_xaxes(title="Wishlist players (log scale) — hover a dot for the name",
                     type="log")
    fig.update_yaxes(title="Review score (%)")
    fig.update_layout(legend=dict(orientation="h", y=-0.2))
    return fig


# --- 4: Which genres are already on sale? -----------------------------------
def fig_q3_promotion(summary, genre, dark=False):
    """Horizontal bar: share of each genre currently on sale, selected genre
    highlighted. A low bar for a hidden-gem genre = promotion headroom."""
    title = "4 · Which genres are already on sale?"
    if summary.empty:
        return _empty(title, dark=dark)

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
    fig = _style(fig, title, dark)
    fig.update_xaxes(title="Games on sale (%)", range=[0, s["pct"].max() * 1.2])
    fig.update_yaxes(title="")
    return fig


# --- 5: At what price are hidden gems? --------------------------------------
# Free, then the retail price bands shown in the reference mock-up.
PRICE_BANDS = [(-1.0, 0.01), (0.01, 10), (10, 20), (20, 30), (30, 1e9)]
PRICE_LABELS = ["Free", "Under $10", "$10–19.99", "$20–29.99", "$30+"]


def _band_counts(sub):
    return [int(((sub["Price_USD"] >= lo) & (sub["Price_USD"] < hi)).sum())
            for lo, hi in PRICE_BANDS]


def fig_gem_price(df, genre, dark=False):
    """Horizontal stacked bars of hidden-gem counts per price band, split into
    not-on-sale vs already-on-sale, with the band total at each bar end. Shows
    where the promotable (not-yet-discounted) gems sit."""
    noun = _genre_noun(genre)
    title = f"5 · At what price are {noun} hidden gems?"
    gems = _in_genre(df, genre)
    gems = gems[gems["hidden_gem"]]
    if gems.empty:
        return _empty(title, "No hidden gems in this selection", dark=dark)

    not_sale = _band_counts(gems[~gems["on_sale"]])
    on_sale = _band_counts(gems[gems["on_sale"]])
    totals = [a + b for a, b in zip(not_sale, on_sale)]
    t = _theme(dark)

    fig = go.Figure()
    fig.add_trace(go.Bar(y=PRICE_LABELS, x=not_sale, orientation="h",
                         name="Not on sale now", marker_color=HIGHLIGHT,
                         hovertemplate="<b>%{y}</b> · not on sale<br>%{x} gems<extra></extra>"))
    fig.add_trace(go.Bar(y=PRICE_LABELS, x=on_sale, orientation="h",
                         name="Already on sale", marker_color=ACCENT,
                         hovertemplate="<b>%{y}</b> · already on sale<br>%{x} gems<extra></extra>"))
    fig = _style(fig, title, dark)
    fig.update_layout(barmode="stack", legend=dict(orientation="h", y=-0.22),
                      bargap=0.35)
    fig.update_yaxes(autorange="reversed")          # Free at the top
    fig.update_xaxes(title="Number of hidden gems", rangemode="tozero")
    for lbl, tot in zip(PRICE_LABELS, totals):
        fig.add_annotation(y=lbl, x=tot, text=str(tot), showarrow=False,
                           xanchor="left", xshift=8,
                           font=dict(color=t["font"], size=13))
    return fig


def price_callout(df, genre):
    """Plain-language summary beside chart 5: busiest price band + the typical
    hidden-gem price vs. the typical price across all games in the selection."""
    gems = _in_genre(df, genre)
    gems = gems[gems["hidden_gem"]]
    allg = _in_genre(df, genre)
    if gems.empty:
        return None
    counts = dict(zip(PRICE_LABELS, _band_counts(gems)))
    return {
        "band": max(counts, key=counts.get),
        "gem_median": float(gems["Price_USD"].median()),
        "all_median": float(allg["Price_USD"].median()),
        "noun": _genre_noun(genre),
    }


# --- 6: Where do people want games most? ------------------------------------
def fig_q4_countries(stats, genre, dark=False):
    """Choropleth of wishlists-per-player for hidden gems (in `genre`, or all).

    High wishlists relative to current players = lots of interest that has not
    yet converted to playing -> the most untapped markets.
    """
    noun = _genre_noun(genre)
    title = f"6 · Where do people want games most? — {noun} hidden gems"
    sel = stats[stats["hidden_gem"]]
    if genre != GENRE_ALL:
        sel = sel[sel["genre"] == genre]
    if sel.empty:
        return _empty(title, "No hidden gems in this selection", dark=dark)

    by_country = sel.groupby(["iso3", "country_name"], as_index=False).agg(
        players=("players", "sum"), wishlists=("wishlists", "sum")
    )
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
    fig = _style(fig, title, dark)
    t = _theme(dark)
    fig.update_geos(showframe=False, showcoastlines=False,
                    projection_type="natural earth",
                    bgcolor="rgba(0,0,0,0)", showland=True, landcolor=t["land"],
                    showocean=False, lakecolor="rgba(0,0,0,0)")
    fig.update_layout(coloraxis_colorbar=dict(title="Wishlists/<br>player",
                                              tickfont=dict(color=t["axis"]),
                                              title_font=dict(color=t["axis"])),
                      height=460, margin=dict(l=10, r=10, t=54, b=10))
    return fig


def top_countries(stats, genre, n=10):
    """Ranked list (shown beside the map): countries by wishlists-per-player
    for the hidden gems in `genre` (or all). Returns a list of dicts."""
    sel = stats[stats["hidden_gem"]]
    if genre != GENRE_ALL:
        sel = sel[sel["genre"] == genre]
    if sel.empty:
        return []
    by_country = sel.groupby("country_name", as_index=False).agg(
        players=("players", "sum"), wishlists=("wishlists", "sum"))
    by_country["wpp"] = by_country["wishlists"] / by_country["players"].replace(0, 1)
    by_country = by_country.sort_values("wpp", ascending=False).head(n)
    return [
        {"country": r["country_name"], "wpp": round(float(r["wpp"]), 2),
         "players": int(r["players"]), "wishlists": int(r["wishlists"])}
        for _, r in by_country.iterrows()
    ]


# --- Output: the top-10 campaign table --------------------------------------
def top10_table(df, stats, genre, country, hide_on_sale=True):
    """Return the columns + rows for the top-10 campaign DataTable.

    Candidates: hidden gems (in `genre`, or across all genres); by default only
    those NOT already on sale (toggle off to include them). Ranked by average
    playtime — in the selected country if one is chosen, otherwise the
    player-weighted average across all countries.
    """
    cand = _in_genre(df, genre)
    cand = cand[cand["hidden_gem"]].copy()
    if hide_on_sale:
        cand = cand[~cand["on_sale"]]

    s = stats if genre == GENRE_ALL else stats[stats["genre"] == genre]
    if country and country != "All":
        pt = (s[s["country_name"] == country]
              .groupby("game_id")["avg_playtime_hours"].mean())
    else:
        grp = s.groupby("game_id")
        pt = grp.apply(
            lambda d: np.average(d["avg_playtime_hours"], weights=d["players"])
            if d["players"].sum() > 0 else d["avg_playtime_hours"].mean(),
            include_groups=False,
        )

    cand["avg_playtime"] = cand["AppID"].map(pt)
    cand = cand.sort_values("avg_playtime", ascending=False).head(10).reset_index(drop=True)

    rows = []
    for i, r in cand.iterrows():
        rows.append({
            "rank": i + 1,
            "name": r["Name"],
            "genre": r["genre"],
            "score": f"{int(r['Review_Score_Pct'])}%",
            "wishlist_players": f"{int(r['wishlist_players']):,}",
            "price": f"${r['Price_USD']:.2f}",
            "playtime": f"{r['avg_playtime']:.1f} h" if pd.notna(r["avg_playtime"]) else "—",
            "last_discount": _discount_label(r),
        })

    columns = [
        {"name": "#", "id": "rank"},
        {"name": "Game", "id": "name"},
        {"name": "Genre", "id": "genre"},
        {"name": "Score", "id": "score"},
        {"name": "Wishlist players", "id": "wishlist_players"},
        {"name": "Price", "id": "price"},
        {"name": "Avg playtime", "id": "playtime"},
        {"name": "Last discount", "id": "last_discount"},
    ]
    return columns, rows


def _discount_label(r):
    """Human label for a game's discount history + a ✓ when it's 'promo-ready'
    (never discounted, or last discount ended >= 60 days ago)."""
    if not bool(r["ever_discounted"]):
        return "Never ✓"
    if bool(r["on_sale"]):
        return "On sale now"
    d = r.get("days_since_discount")
    if pd.isna(d):
        return "Never ✓"
    d = int(d)
    return f"{d}d ago" + (" ✓" if d >= 60 else "")
