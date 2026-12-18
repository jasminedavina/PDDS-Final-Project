"""
figures.py — one function per chart for the Home Page Dashboard (v4).

Style rules (plan section 10): plotly_white, font >= 13, only orange / light
orange / grey, no legends except the Answer chart, plain words only (no
"percentile", "median", "proxy", "log", "quadrant" on screen).
"""

import numpy as np
import plotly.graph_objects as go

# Palette — blue / pink on a white canvas.  The BLUE*/ORANGE* names are kept
# (they're referenced throughout) but now hold blues and pinks, so the whole
# dashboard recolours from this one place.
BLUE = "#425B9A"         # featured / important  (blue primary)
BLUE_LT = "#76C0EC"      # second part of the Answer bars / candidates (light blue)
BLUE_DK = "#2F4578"      # the final 10 picks, so they stand out from candidates
GREY = "#A8AAB6"         # everything else (cool grey)
AMBER = "#425B9A"        # accent (kept name): the "feature" corner highlight
# Contrasting accent used ONLY in the scatter (chart 2), so the final 10 read
# clearly against the blue candidates and the grey field.
ORANGE = "#FF95A5"       # the 10 picks (pink — high contrast vs blue)
ORANGE_DK = "#EC6A82"    # deeper pink for the "feature" corner label
# Qualitative palette for the Tab-3 compare lines (one colour per game).
# Balanced muted tones at similar saturation and lightness, so the lines stay
# distinct from each other but none jumps out (no neon pink dominating).
LINE_COLORS = ["#4C78B5", "#4FA6A0", "#8A79C0", "#C9798F", "#6FA96B",
               "#C6A15B", "#7E8BA6", "#A6739E"]
INK = "#1D1E2C"
SUB = "#585A6E"
GRID = "#EDEEF4"         # faint cool grid on the white canvas
AXIS = "#D6D7E2"         # soft cool axis lines
CARD_BG = "#FFFFFF"      # match the white card background behind figures

# One size for every axis across all charts, so the whole dashboard reads as one
# system: TICK for tick labels, AXT for axis titles.
TICK_SIZE = 11
AXIS_TITLE_SIZE = 12

FONT = dict(family="Manrope, system-ui, sans-serif", size=14, color=SUB)
TITLE_FONT = "Poppins, Manrope, sans-serif"


def _short(name, n=28):
    return name if len(name) <= n else name[: n - 1] + "…"


def _uniq(names):
    """Make a list of display names unique (trailing non-breaking spaces) so
    two games that shorten to the same text do not collapse onto one bar."""
    seen, out = {}, []
    for nm in names:
        if nm in seen:
            seen[nm] += 1
            out.append(nm + " " * seen[nm])
        else:
            seen[nm] = 0
            out.append(nm)
    return out


def _featured_legend(fig, dark="Featured game",
                     light="Strong candidate, not picked"):
    """Add two legend-only swatches so the dark/light bars are explained.

    The bars are one trace coloured per-row, which gives no legend; these
    invisible marker traces (no plotted point) supply the colour key."""
    fig.add_scatter(x=[None], y=[None], mode="markers",
                    marker=dict(size=11, symbol="square", color=BLUE_DK), name=dark)
    fig.add_scatter(x=[None], y=[None], mode="markers",
                    marker=dict(size=11, symbol="square", color=BLUE_LT), name=light)


def _k(v):
    """Whole numbers, thousands as 12.3K."""
    v = float(v)
    if abs(v) >= 1000:
        return f"{v/1000:.1f}K"
    return f"{v:.0f}"


def _layout(fig, metric, question, height=340, legend=False):
    """Chart header: the bold line names the METRIC (what is measured); the
    smaller line below is the plain-language QUESTION the chart answers, with
    its data takeaway folded in by the caller."""
    fig.update_layout(
        template="plotly_white",
        title=dict(
            text=f"<b>{metric}</b><br><span style='font-size:13px;color:{SUB}'>{question}</span>",
            x=0, xanchor="left",
            font=dict(size=16, color=INK, family=TITLE_FONT)),
        font=FONT,
        margin=dict(l=10, r=20, t=64, b=40),
        height=height,
        showlegend=legend,
        plot_bgcolor=CARD_BG,
        paper_bgcolor=CARD_BG,
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=AXIS,
                        font=dict(family="Manrope, system-ui, sans-serif",
                                  size=12, color=INK)),
    )
    # Reference look: faint grid, soft axis lines, rounded bars. Axis label and
    # title sizes are set here once so every chart matches.
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=GRID,
                     tickfont=dict(size=TICK_SIZE, color=SUB),
                     title_font=dict(size=AXIS_TITLE_SIZE, color=SUB))
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=GRID,
                     tickfont=dict(size=TICK_SIZE, color=SUB),
                     title_font=dict(size=AXIS_TITLE_SIZE, color=SUB))
    fig.update_traces(marker_cornerradius=5, selector=dict(type="bar"))
    return fig


def _placeholder(title):
    """Stub chart shown until a team member implements the real one, so the
    app still runs and the slot clearly shows which chart is still to build."""
    return _layout(go.Figure(), title,
                   "TODO: this chart is not implemented yet.", height=400)


# --- ANSWER: feature these 10 games -----------------------------------------
def fig_answer(top, note=""):
    """Horizontal stacked bars: growth part + demand part, highest at top."""
    fig = go.Figure()
    if top.empty:
        return _layout(fig, "Feature these games", "No games qualify for this filter.",
                       height=420)
    d = top.iloc[::-1]   # reverse so highest score sits at the TOP
    names = _uniq([_short(n) for n in d["game_name"]])
    growth_part = d["growth_score"] / 2.0
    demand_part = d["demand_score"] / 2.0

    fig.add_bar(y=names, x=growth_part, orientation="h", name="Growing fast",
                marker_color=BLUE, hovertemplate="%{customdata}<extra></extra>",
                customdata=[_hover(r) for _, r in d.iterrows()])
    fig.add_bar(y=names, x=demand_part, orientation="h", name="Waiting to buy",
                marker_color=BLUE_LT, hovertemplate="%{customdata}<extra></extra>",
                customdata=[_hover(r) for _, r in d.iterrows()])

    # End-of-bar text: "+42% players . 3.1 wishlists per purchase".
    totals = growth_part + demand_part
    labels = [f"{r.growth_pct:+.0f}% player growth · {r.wishlist_ratio:.1f} waiting to buy per sale"
              for _, r in d.iterrows()]
    fig.add_scatter(y=names, x=totals, mode="text", text=labels,
                    textposition="middle right", textfont=dict(size=12, color=SUB),
                    showlegend=False, hoverinfo="skip", cliponaxis=False)

    take = ("Each already passed steps 1–2 above (well-reviewed, then engaged with "
            "few players). Here they are ranked on growth + demand.")
    if note:
        take = note + " " + take
    fig = _layout(fig, "Feature these games in next month's banner", take,
                  height=460, legend=True)
    fig.update_layout(barmode="stack",
                      legend=dict(orientation="h", y=-0.06, x=0, yanchor="top"),
                      margin=dict(l=10, r=300, t=64, b=50),
                      xaxis=dict(range=[0, 100], showticklabels=False, title=""),
                      yaxis=dict(title="", tickfont=dict(size=12)))
    return fig


def _hover(r):
    disc = f" ({r.discount_pct}% off)" if r.discount_pct > 0 else ""
    return (f"<b>{r.game_name}</b><br>{r.genre}<br>"
            f"${r.price_usd:.2f}{disc}<br>{r.review_score_pct:.0f}% positive")


# --- CHART 1: review quality -------------------------------------------------
def fig_reviews(counts, n_trusted):
    # TODO(team): Evidence tab - Chart 1 - Review score & number of reviews. Owner: __________
    return _placeholder('Step 1 - Review score and number of reviews')


# --- CHART 2: engaged but few players ---------------------------------------
def fig_engagement(scatter, n_candidates):
    # TODO(team): Evidence tab - Chart 2 - Player base vs. time spent. Owner: __________
    return _placeholder('Step 2 - Player base vs. time spent in game')


# --- CHART 3: fastest growing -----------------------------------------------
def fig_growth(cand, n=15):
    d = cand.iloc[::-1]
    colors = [BLUE_DK if t else BLUE_LT for t in d["featured"]]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["growth_pct"], orientation="h",
        marker_color=colors, text=[f"{v:+.0f}%" for v in d["growth_pct"]],
        textposition="outside", hovertext=d["game_name"], hoverinfo="text",
        showlegend=False))
    _featured_legend(fig)
    fig = _layout(fig, "Step 3 · Player growth over the last 6 months",
                  "15 fastest-growing candidates.",
                  height=520, legend=True)
    lo = min(0.0, float(d["growth_pct"].min())) * 1.25
    hi = max(0.0, float(d["growth_pct"].max())) * 1.30
    fig.update_xaxes(title="Player growth", ticksuffix="%",
                     range=[lo, hi])
    # Force a label on every bar: on a short chart Plotly otherwise auto-thins
    # the category ticks and shows only every other game name.
    fig.update_yaxes(title="", tickmode="linear", dtick=1)
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=78),
                      legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center",
                                  yanchor="top", font=dict(size=10)))
    return fig


# --- CHART 4: waiting to buy -------------------------------------------------
def fig_demand(cand, n=15):
    d = cand.iloc[::-1]
    colors = [BLUE_DK if t else BLUE_LT for t in d["featured"]]
    labels = [f"{v:.1f}×" + ("  · on sale" if s else "")
              for v, s in zip(d["wishlist_ratio"], d["on_sale"])]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["wishlist_ratio"], orientation="h",
        marker_color=colors, text=labels, textposition="outside",
        hovertext=d["game_name"], hoverinfo="text", showlegend=False))
    _featured_legend(fig)
    fig = _layout(fig, "Step 3 · People waiting to buy, per buyer",
                  "15 highest-demand candidates",
                  height=520, legend=True)
    # Extra right-hand room so the end-of-bar labels (e.g. "9.0  · on sale")
    # on the longest bars are not clipped at the plot edge.
    hi = float(d["wishlist_ratio"].max()) * 1.72 if len(d) else 1.0
    fig.update_xaxes(title="Waiting to buy, per buyer", range=[0, hi])
    # Force a label on every bar (see fig_growth): avoids Plotly thinning the
    # category ticks to every other game name on a short chart.
    fig.update_yaxes(title="", tickmode="linear", dtick=1)
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=78),
                      legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center",
                                  yanchor="top", font=dict(size=10)))
    return fig


# --- CHART 5: where to show them ---------------------------------------------
def fig_map(map_df, selected_iso=None):
    """Choropleth of wishlist-to-sale ratio by country.

    With no selection: the usual teal gradient.  When a country is selected
    (via click or the dropdown), every other country is dimmed to grey and the
    chosen one keeps its teal fill with a bold orange outline, so it pops."""
    top3 = map_df.sort_values("wishlist_ratio", ascending=False).head(3)["country_name"].tolist()

    if selected_iso and (map_df["iso3"] == selected_iso).any():
        sel = map_df[map_df["iso3"] == selected_iso]
        # Base: all 10 countries dimmed to a flat grey.
        base = go.Choropleth(
            locations=map_df["iso3"], z=[0] * len(map_df),
            text=map_df["country_name"],
            colorscale=[[0, "#E1E1E8"], [1, "#E1E1E8"]], showscale=False,
            marker_line_color="white", marker_line_width=0.5,
            hovertemplate="%{text}<extra></extra>")
        # Pop: the selected country, teal fill + bold orange border.
        pop = go.Choropleth(
            locations=sel["iso3"], z=sel["wishlist_ratio"],
            text=sel["country_name"],
            colorscale=[[0, BLUE], [1, BLUE]], showscale=False,
            marker_line_color=ORANGE, marker_line_width=2.5,
            hovertemplate="%{text}<br>%{z:.1f} waiting to buy per sale<extra></extra>")
        fig = go.Figure([base, pop])
        sel_name = sel["country_name"].iloc[0]
        sub = (f"Where are people waiting to buy the featured games? — "
               f"showing {sel_name} only; reset to compare all countries.")
    else:
        fig = go.Figure(go.Choropleth(
            locations=map_df["iso3"], z=map_df["wishlist_ratio"],
            text=map_df["country_name"], colorscale=[[0, "#E3EDF9"], [1, BLUE]],
            marker_line_color="white", marker_line_width=0.5,
            colorbar=dict(title="Waiting to<br>buy per sale", len=0.7, thickness=12),
            hovertemplate="%{text}<br>%{z:.1f} waiting to buy per sale<extra></extra>"))
        sub = (f"Where are people waiting to buy the featured games? — "
               f"highest demand: {', '.join(top3)}.")

    fig = _layout(fig, "Wishlist-to-sale ratio by country", sub, height=420)
    # "equirectangular" = flat rectangular map, every country in one view.
    # (Change to "natural earth" or "orthographic" for a curved/globe look.)
    fig.update_geos(showframe=False, showcoastlines=False,
                   projection_type="equirectangular", bgcolor=CARD_BG,
                   landcolor="#ECEAE4", showland=True, lataxis_range=[-58, 85])
    fig.update_layout(margin=dict(l=0, r=0, t=64, b=0))
    return fig


# --- TAB 3: compare featured games over time --------------------------------
def _series_lines(series, value_col, title, question, yaxis, money=False,
                  zero_ref=False, pct=False, flag_free=False,
                  raw_col=None, raw_tmpl=""):
    """Shared builder for the two time-series: one coloured line per game.

    zero_ref=True (or pct=True) keeps the axis around 0 and draws a zero line,
    for a signed measure that can go negative. pct=True formats as a percentage
    (month-over-month growth rate), which is scale-free so games of any size sit
    comparably on one axis.  raw_col + raw_tmpl add the underlying raw change to
    the hover alongside the plotted value (e.g. '+1,234 players')."""
    fig = go.Figure()
    if series.empty:
        return _layout(fig, title, "Pick games above to compare them here.",
                       height=360)
    groups = list(series.groupby("game_name", sort=False))
    for i, (name, g) in enumerate(groups):
        col = LINE_COLORS[i % len(LINE_COLORS)]
        # Free-to-play games ($0 price) earn no store revenue, so their revenue
        # growth is undefined (0/0 = NaN) and no line would draw. Flag them with
        # a muted dotted line pinned at 0 so they stay visible and explained.
        if flag_free and float(g["price_usd"].iloc[0]) == 0.0:
            fig.add_scatter(
                x=g["month"].astype(str), y=[0.0] * len(g),
                mode="lines+markers", name=_short(name, 18) + " · Free-to-play",
                line=dict(color=SUB, width=1.8, dash="dot"),
                marker=dict(size=4, color=SUB),
                hovertemplate=(f"<b>{name}</b><br>Free-to-play — "
                               "no store revenue to track<extra></extra>"))
            continue
        if pct:
            fmt = "%{y:+.1f}%"           # signed percent, e.g. -3.2%
        elif money and zero_ref:
            fmt = "%{y:+$,.0f}"          # signed currency, e.g. -$5,000
        elif money:
            fmt = "$%{y:,.0f}"
        elif zero_ref:
            fmt = "%{y:+,.0f}"
        else:
            fmt = "%{y:,.0f}"
        # Hover shows the plotted value and, when a raw column is given, the
        # underlying raw change alongside it (e.g. "+5.2%  ·  +1,234 players").
        hov = f"<b>{name}</b><br>%{{x}}<br>{fmt}"
        cdata = None
        if raw_col:
            hov += f"  ·  {raw_tmpl}"
            cdata = g[raw_col]
        fig.add_scatter(
            x=g["month"].astype(str), y=g[value_col], mode="lines+markers",
            name=_short(name, 22), line=dict(color=col, width=2.6),
            marker=dict(size=5, color=col), connectgaps=False,
            customdata=cdata,
            hovertemplate=hov + "<extra></extra>")
    fig = _layout(fig, title, question, height=400, legend=True)
    fig.update_layout(
        legend=dict(orientation="h", y=-0.26, x=0, yanchor="top", font=dict(size=11)),
        margin=dict(l=10, r=20, t=64, b=86))
    fig.update_xaxes(title="", tickangle=-30)
    signed = zero_ref or pct
    fig.update_yaxes(title=yaxis, rangemode=("normal" if signed else "tozero"),
                     tickprefix="$" if money else None,
                     ticksuffix="%" if pct else None)
    if signed:
        fig.add_hline(y=0, line_color=SUB, line_width=1)
    return fig


def fig_players_series(series):
    return _series_lines(series, "players_growth_pct", "Player growth per month",
                         "Month-over-month player growth | compare the pattern at any size.",
                         "Player growth vs. last month", pct=True,
                         raw_col="new_players",
                         raw_tmpl="%{customdata:+,.0f} players")


def fig_revenue_series(series):
    return _series_lines(series, "revenue_growth_pct", "Revenue growth per month",
                         "Month-over-month growth | free-to-play titles flagged grey at 0.",
                         "Revenue growth vs. last month", pct=True, flag_free=True,
                         raw_col="new_revenue",
                         raw_tmpl="%{customdata:+$,.0f}")


def fig_demand_series(series):
    return _series_lines(series, "wishlist_growth_pct", "Demand growth per month",
                         "Month-over-month % change in wishlist adds | above 0 = more buyers lining up.",
                         "Wishlist growth vs. last month", pct=True,
                         raw_col="new_wishlists",
                         raw_tmpl="%{customdata:+,.0f} wishlists")


def _big(v):
    """Compact number: 8400 -> 8.4K, 1_200_000 -> 1.2M, else whole."""
    v = float(v)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if abs(v) >= 1_000:
        return f"{v / 1_000:.1f}K"
    return f"{v:.0f}"


def _scorecard_cell(metric, v):
    """The real figure shown in each scorecard cell, formatted per metric."""
    if metric == "Rating":
        return f"{v:.0f}%"
    if metric == "Growth":
        return f"{v:+.0f}%"
    if metric == "Demand":
        return f"{v:.1f}×"
    if metric == "Revenue":
        return "$" + _big(v)
    return _big(v)                       # Players


def fig_scorecard(sc):
    # TODO(team): Evidence tab - Scorecard (banner order). Owner: __________
    return _placeholder('Scorecard: banner order')


def fig_game_trend(series, name=""):
    # TODO(team): The Pick tab - Per-game player-growth vs demand-growth trend. Owner: __________
    return _placeholder('Player growth vs. demand growth')
