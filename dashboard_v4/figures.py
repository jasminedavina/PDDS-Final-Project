"""
figures.py — one function per chart for the Home Page Dashboard (v4).

Style rules (plan section 10): plotly_white, font >= 13, only orange / light
orange / grey, no legends except the Answer chart, plain words only (no
"percentile", "median", "proxy", "log", "quadrant" on screen).
"""

import plotly.graph_objects as go

BLUE = "#2563EB"         # featured / important  (was orange #F28C28)
BLUE_LT = "#93C5FD"      # second part of the Answer bars
GREY = "#C8C8C8"         # everything else
INK = "#2B2B2B"
SUB = "#6B6B6B"

FONT = dict(family="Segoe UI, Arial, sans-serif", size=14, color=INK)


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
            x=0, xanchor="left", font=dict(size=16, color=INK)),
        font=FONT,
        margin=dict(l=10, r=20, t=64, b=40),
        height=height,
        showlegend=legend,
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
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

    take = "Ranked by how fast they are growing and how many people are waiting to buy them."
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
    colors = [BLUE if l in ("Overwhelmingly Positive", "Very Positive") else GREY
              for l in counts["label"]]
    fig = go.Figure(go.Bar(
        x=counts["label"], y=counts["n"], marker_color=colors,
        text=counts["n"], textposition="outside",
        hovertemplate="%{x}<br>%{y} games<extra></extra>"))
    fig = _layout(fig, "Which games are rated well enough to feature?",
                  f"{n_trusted} games have 80%+ positive reviews and 1,000+ reviews, "
                  f"so they are safe to feature.")
    fig.update_xaxes(title="", tickangle=-20, tickfont=dict(size=11))
    ymax = max(counts["n"]) if len(counts) else 1
    fig.update_yaxes(title="Number of games", range=[0, ymax * 1.18])
    return fig


# --- CHART 2: engaged but few players ---------------------------------------
def fig_engagement(scatter, n_candidates):
    fig = go.Figure()
    others = scatter[~scatter["candidate"]]
    cands = scatter[scatter["candidate"] & ~scatter["top10"]]
    top = scatter[scatter["top10"]]

    # Shade the "feature" corner (top-left) so the eye goes there first.
    fig.add_shape(type="rect", x0=-3, x1=50, y0=50, y1=108, line_width=0,
                  fillcolor="rgba(37,99,235,0.07)", layer="below")

    fig.add_scatter(x=others["players_pct"], y=others["hours_pct"], mode="markers",
                    name="Other games", marker=dict(color=GREY, size=6),
                    hovertext=others["game_name"], hoverinfo="text")
    fig.add_scatter(x=cands["players_pct"], y=cands["hours_pct"], mode="markers",
                    name="Good candidates", marker=dict(color=BLUE, size=9),
                    hovertext=cands["game_name"], hoverinfo="text")
    # The 10 picks: ringed so they stand out WITHOUT crowded text labels.
    fig.add_scatter(x=top["players_pct"], y=top["hours_pct"], mode="markers",
                    name="The 10 we recommend",
                    marker=dict(color=BLUE, size=14, symbol="circle",
                                line=dict(color=INK, width=2)),
                    hovertext=top["game_name"], hoverinfo="text")

    fig.add_hline(y=50, line_dash="dash", line_color=GREY)
    fig.add_vline(x=50, line_dash="dash", line_color=GREY)

    ann = [(3, 104, "Engaged, few players → feature", BLUE),
           (97, 104, "Popular and engaged", SUB),
           (3, 2, "Low priority", SUB),
           (97, 2, "Many players, low engagement", SUB)]
    for x, y, txt, col in ann:
        fig.add_annotation(x=x, y=y, text=txt, showarrow=False,
                           font=dict(size=11, color=col),
                           bgcolor="rgba(255,255,255,0.85)",
                           xanchor="left" if x < 50 else "right")

    fig = _layout(fig, "Which trusted games keep players engaged but have few players?",
                  "Loved but under-played games are in the shaded corner; the 10 picks are ringed.",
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
    colors = [BLUE if t else GREY for t in d["top10"]]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["growth_pct"], orientation="h",
        marker_color=colors, text=[f"{v:+.0f}%" for v in d["growth_pct"]],
        textposition="outside", hovertext=d["game_name"], hoverinfo="text"))
    fig = _layout(fig, "Which candidates are gaining players fastest?",
                  "Orange bars are the 10 we recommend featuring.")
    lo = min(0.0, float(d["growth_pct"].min())) * 1.25
    hi = max(0.0, float(d["growth_pct"].max())) * 1.30
    fig.update_xaxes(title="Player growth over the last 3 months", ticksuffix="%",
                     range=[lo, hi])
    fig.update_yaxes(title="", tickfont=dict(size=11))
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=40))
    return fig


# --- CHART 4: waiting to buy -------------------------------------------------
def fig_demand(cand, n=15):
    d = cand.iloc[::-1]
    colors = [BLUE if t else GREY for t in d["top10"]]
    labels = [f"{v:.1f}" + ("  On sale" if s else "")
              for v, s in zip(d["wishlist_ratio"], d["on_sale"])]
    fig = go.Figure(go.Bar(
        y=_uniq([_short(x) for x in d["game_name"]]), x=d["wishlist_ratio"], orientation="h",
        marker_color=colors, text=labels, textposition="outside",
        hovertext=d["game_name"], hoverinfo="text"))
    fig = _layout(fig, "Which candidates do many people want but haven't bought yet?",
                  "For each sale, how many have it wishlisted. Higher = more pent-up demand.")
    hi = float(d["wishlist_ratio"].max()) * 1.35 if len(d) else 1.0
    fig.update_xaxes(title="People waiting to buy, per sale", range=[0, hi])
    fig.update_yaxes(title="", tickfont=dict(size=11))
    fig.update_layout(margin=dict(l=10, r=30, t=64, b=40))
    return fig


# --- CHART 5: where to show them ---------------------------------------------
def fig_map(map_df):
    top3 = map_df.sort_values("wishlist_ratio", ascending=False).head(3)["country_name"].tolist()
    fig = go.Figure(go.Choropleth(
        locations=map_df["iso3"], z=map_df["wishlist_ratio"],
        text=map_df["country_name"], colorscale=[[0, "#E8F0FE"], [1, BLUE]],
        marker_line_color="white", marker_line_width=0.5,
        colorbar=dict(title="Waiting to<br>buy per sale", len=0.7, thickness=12),
        hovertemplate="%{text}<br>%{z:.1f} waiting to buy per sale<extra></extra>"))
    fig = _layout(fig, "Where are people waiting to buy the featured games?",
                  f"Highest waiting demand: {', '.join(top3)}.", height=420)
    fig.update_geos(showframe=False, showcoastlines=False,
                   projection_type="natural earth", bgcolor="white",
                   landcolor="#EFEFEF", showland=True)
    fig.update_layout(margin=dict(l=0, r=0, t=64, b=0))
    return fig
