"""
figures.py — one function per chart for the Home Page Dashboard (v4).

Style rules (plan section 10): plotly_white, font >= 13, only orange / light
orange / grey, no legends except the Answer chart, plain words only (no
"percentile", "median", "proxy", "log", "quadrant" on screen).
"""

import plotly.graph_objects as go

# Palette — modelled on the Plotly "Clinical Trial Enrollment" template: a
# light, warm canvas with a teal primary and a quiet warm-grey for everything
# else.  BLUE* names are kept so every chart that already references them
# recolours in one place.
BLUE = "#0E6F6A"         # featured / important  (teal primary)
BLUE_LT = "#9ACFCA"      # second part of the Answer bars / candidates
BLUE_DK = "#0A504C"      # the final 10 picks, so they stand out from candidates
GREY = "#CFCDC5"         # everything else (warm grey)
AMBER = "#0E6F6A"        # accent (kept name): the "feature" corner highlight
INK = "#1D1E2C"
SUB = "#585A6E"
GRID = "#EDEEF4"
AXIS = "#D6D7E2"
CARD_BG = "#FFFFFF"      # match the (now white) card background behind figures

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


def _k(v):
    """Whole numbers, thousands as 12.3K."""
    v = float(v)
    if abs(v) >= 1000:
        return f"{v/1000:.1f}K"
    return f"{v:.0f}"


def _layout(fig, question, takeaway, height=340, legend=False):
    fig.update_layout(
        template="plotly_white",
        title=dict(
            text=f"<b>{question}</b><br><span style='font-size:13px;color:{SUB}'>{takeaway}</span>",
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
    # Reference look: faint grid, soft axis lines, rounded bars.
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=GRID)
    fig.update_traces(marker_cornerradius=5, selector=dict(type="bar"))
    return fig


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
    """Stacked bars: dark blue = passes BOTH trust rules (80%+ and 1,000+
    reviews); grey = fails one of them. The dark-blue total is n_trusted."""
    # Games that are well-rated (80%+) but fall short on review count.
    well_rated = counts["label"].isin(("Overwhelmingly Positive", "Very Positive"))
    few_but_rated = int(counts.loc[well_rated, "few"].sum())

    fig = go.Figure()
    fig.add_bar(x=counts["label"], y=counts["trusted"], name="Ready to feature",
                marker_color=BLUE,
                text=[v if v else "" for v in counts["trusted"]],
                textposition="outside",
                hovertemplate="%{x}<br>%{y} games — 80%+ and 1,000+ reviews<extra></extra>")
    fig.add_bar(x=counts["label"], y=counts["few"], name="Not enough score or reviews",
                marker_color=GREY,
                hovertemplate="%{x}<br>%{y} games — not safe to feature yet<extra></extra>")

    take = (f"{n_trusted} pass both rules; {few_but_rated} more are "
            f"well-rated but short on reviews.")
    fig = _layout(fig, "Which games are rated well enough to feature?", take, legend=True)
    fig.update_layout(barmode="stack",
                      legend=dict(orientation="h", y=-0.32, x=0.5, xanchor="center",
                                  yanchor="top", font=dict(size=10)))
    fig.update_xaxes(title="", tickangle=-20, tickfont=dict(size=11))
    totals = counts["trusted"] + counts["few"]
    ymax = max(totals) if len(totals) else 1
    fig.update_yaxes(title="Number of games", range=[0, ymax * 1.18])
    return fig


# --- CHART 2: engaged but few players ---------------------------------------
def fig_engagement(scatter, n_candidates):
    fig = go.Figure()
    others = scatter[~scatter["candidate"]]
    cands = scatter[scatter["candidate"] & ~scatter["top10"]]
    top = scatter[scatter["top10"]]

    # Shade the "feature" corner (top-left) so the eye goes there first.
    fig.add_shape(type="rect", x0=-3, x1=50, y0=50, y1=108,
                  line=dict(color=AMBER, width=1, dash="dot"),
                  fillcolor="rgba(14,111,106,0.10)", layer="below")

    # Light blue = good candidates; dark blue (bigger, ringed) = the final 10.
    fig.add_scatter(x=others["players_pct"], y=others["hours_pct"], mode="markers",
                    name="Other games", marker=dict(color=GREY, size=6),
                    hovertext=others["game_name"], hoverinfo="text")
    fig.add_scatter(x=cands["players_pct"], y=cands["hours_pct"], mode="markers",
                    name="Good candidates", marker=dict(color=BLUE_LT, size=9,
                                line=dict(color=BLUE, width=1)),
                    hovertext=cands["game_name"], hoverinfo="text")
    # The 10 picks: dark blue + ringed so they stand out WITHOUT crowded labels.
    fig.add_scatter(x=top["players_pct"], y=top["hours_pct"], mode="markers",
                    name="The 10 we recommend",
                    marker=dict(color=BLUE_DK, size=15, symbol="circle",
                                line=dict(color="white", width=2)),
                    hovertext=top["game_name"], hoverinfo="text")

    fig.add_hline(y=50, line_dash="dash", line_color=GREY)
    fig.add_vline(x=50, line_dash="dash", line_color=GREY)

    ann = [(3, 104, "Engaged, few players → feature", BLUE_DK),
           (97, 104, "Popular and engaged", SUB),
           (3, 2, "Low priority", SUB),
           (97, 2, "Many players, low engagement", SUB)]
    for x, y, txt, col in ann:
        fig.add_annotation(x=x, y=y, text=txt, showarrow=False,
                           font=dict(size=11, color=col),
                           bgcolor="rgba(255,255,255,0.85)",
                           xanchor="left" if x < 50 else "right")

    fig = _layout(fig, "Trusted games: engaged but under-played?",
                  "Teal = candidates; the 10 picks are the large dark dots.",
                  height=430, legend=True)
    fig.update_xaxes(title=dict(text="Fewer players ←            → More players",
                                font=dict(size=10)),
                     range=[-3, 103], showticklabels=False, zeroline=False,
                     automargin=True)
    fig.update_yaxes(title=dict(text="Less time played ←      → More time played",
                                font=dict(size=10)),
                     range=[-3, 112], showticklabels=False, zeroline=False,
                     automargin=True)
    fig.update_layout(margin=dict(l=28, r=20, t=80, b=96),
                      legend=dict(orientation="h", y=-0.24, x=0.5, xanchor="center",
                                  yanchor="top", font=dict(size=11)))
    return fig


# --- CHART 3: fastest growing -----------------------------------------------
def fig_growth(cand, n=15):
    d = cand.iloc[::-1]
    colors = [BLUE_DK if t else BLUE_LT for t in d["top10"]]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["growth_pct"], orientation="h",
        marker_color=colors, text=[f"{v:+.0f}%" for v in d["growth_pct"]],
        textposition="outside", hovertext=d["game_name"], hoverinfo="text"))
    fig = _layout(fig, "Which candidates are gaining players fastest?",
                  "Dark bars = the 10 picks (chosen on growth and demand).")
    lo = min(0.0, float(d["growth_pct"].min())) * 1.25
    hi = max(0.0, float(d["growth_pct"].max())) * 1.30
    fig.update_xaxes(title="Player growth, last 3 months", ticksuffix="%",
                     range=[lo, hi])
    fig.update_yaxes(title="", tickfont=dict(size=11))
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=40))
    return fig


# --- CHART 4: waiting to buy -------------------------------------------------
def fig_demand(cand, n=15):
    d = cand.iloc[::-1]
    colors = [BLUE_DK if t else BLUE_LT for t in d["top10"]]
    labels = [f"{v:.1f}" + ("  · on sale" if s else "")
              for v, s in zip(d["wishlist_ratio"], d["on_sale"])]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["wishlist_ratio"], orientation="h",
        marker_color=colors, text=labels, textposition="outside",
        hovertext=d["game_name"], hoverinfo="text"))
    fig = _layout(fig, "Which candidates have the most pent-up demand?",
                  "Higher = more people waiting. Dark bars = the 10 picks.")
    hi = float(d["wishlist_ratio"].max()) * 1.35 if len(d) else 1.0
    fig.update_xaxes(title="Wishlist adds per copy sold", range=[0, hi])
    fig.update_yaxes(title="", tickfont=dict(size=11))
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=40))
    return fig


# --- CHART 5: where to show them ---------------------------------------------
def fig_map(map_df):
    top3 = map_df.sort_values("wishlist_ratio", ascending=False).head(3)["country_name"].tolist()
    fig = go.Figure(go.Choropleth(
        locations=map_df["iso3"], z=map_df["wishlist_ratio"],
        text=map_df["country_name"], colorscale=[[0, "#E3F1EF"], [1, BLUE]],
        marker_line_color="white", marker_line_width=0.5,
        colorbar=dict(title="Waiting to<br>buy per sale", len=0.7, thickness=12),
        hovertemplate="%{text}<br>%{z:.1f} waiting to buy per sale<extra></extra>"))
    fig = _layout(fig, "Where are people waiting to buy the featured games?",
                  f"Highest waiting demand: {', '.join(top3)}.", height=420)
    # "equirectangular" = flat rectangular map, every country in one view.
    # (Change to "natural earth" or "orthographic" for a curved/globe look.)
    fig.update_geos(showframe=False, showcoastlines=False,
                   projection_type="equirectangular", bgcolor=CARD_BG,
                   landcolor="#ECEAE4", showland=True, lataxis_range=[-58, 85])
    fig.update_layout(margin=dict(l=0, r=0, t=64, b=0))
    return fig
