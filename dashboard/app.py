"""
app.py — Steam Home Page Dashboard (v4).

Answer-first across three tabs: "The Pick" (how many to feature + the ranked
list + why), "Evidence" (the four supporting charts) and "Homepage order"
(compare featured games over time + a scorecard for the banner order).  A light
"control panel" sidebar holds the genre, country and featured-count controls.

Visual design: a light warm canvas, white cards, Manrope / Poppins type and a
single teal accent — with a restrained gaming feel.

Run:  python app.py    (after make_db.py)
"""

import os
import sqlite3
import urllib.parse

import dash
from dash import dcc, html, Input, Output, State, ALL, ctx

import figures
import metrics

# Sparkline colours mirror the pinned trend chart: player = blue, demand = rose.
SPARK_PLAYER = "#4C78B5"
SPARK_DEMAND = "#C9798F"

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "steam.db")

# Genre list + country lookup (read once).
with sqlite3.connect(DB) as _conn:
    GENRES = [r[0] for r in _conn.execute(
        "SELECT genre_name FROM Genre ORDER BY genre_name").fetchall()]
    COUNTRY_NAME = dict(_conn.execute(
        "SELECT country_id, country_name FROM Country").fetchall())
    ISO_TO_ID = dict(_conn.execute(
        "SELECT iso3, country_id FROM Country").fetchall())
    # game_id -> name, so the compare tab can name a game that drops out of the
    # featured list when the filter changes.
    GAME_NAME = dict(_conn.execute(
        "SELECT game_id, game_name FROM Game").fetchall())
    # Every month present in the data ("YYYY-MM", oldest -> newest). Drives the
    # Tab 3 period filter; "YYYY-MM" strings sort chronologically as-is.
    MONTHS = metrics.all_months(_conn)
ID_TO_ISO = {cid: iso for iso, cid in ISO_TO_ID.items()}

_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Which months exist in each year (so the Month dropdown can be clamped to the
# real data: 2023 offers only Dec, 2026 only Jan–Nov, full years offer all 12).
YEARS = sorted({int(m[:4]) for m in MONTHS})
MONTHS_BY_YEAR = {}
for _m in MONTHS:
    MONTHS_BY_YEAR.setdefault(int(_m[:4]), []).append(int(_m[5:7]))
YEAR_OPTIONS = [{"label": str(y), "value": y} for y in YEARS]


def _month_opts(year):
    """Month dropdown options for a given year — only months with data."""
    return [{"label": _MON[mo - 1], "value": mo} for mo in MONTHS_BY_YEAR[year]]


# Full-span defaults: earliest month of the first year .. latest of the last.
FROM_Y, TO_Y = YEARS[0], YEARS[-1]
FROM_M = MONTHS_BY_YEAR[FROM_Y][0]
TO_M = MONTHS_BY_YEAR[TO_Y][-1]
MIN_MONTH, MAX_MONTH = MONTHS[0], MONTHS[-1]

# Google Fonts — Manrope (body) + Poppins (headings / big numbers).
FONTS = [
    "https://fonts.googleapis.com/css2?"
    "family=Manrope:wght@400;500;600;700;800&"
    "family=Poppins:wght@500;600;700&display=swap",
]

app = dash.Dash(__name__, external_stylesheets=FONTS)
app.title = "Steam Homepage Planner Dashboard"

# The underlying Flask server, exposed for production WSGI servers (gunicorn):
#   gunicorn app:server
server = app.server

# Browser-tab favicon: Dash only auto-links assets/favicon.ico, so point an
# explicit <link> at the square Steam logo SVG instead. get_asset_url keeps the
# path correct under any deployment prefix.
app.index_string = """<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        <link rel="icon" type="image/png" href="__FAVICON__">
        {%favicon%}
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>""".replace("__FAVICON__", app.get_asset_url("steam-logo-square.png"))


def kpi(idv, icon, label, sub="", tone="plain", jump=""):
    """An icon-led stat card: icon tile + label, big number, small caption.

    tone="accent" fills the card teal — used only for the final "Featured"
    step, so the single pop of colour lands on the payoff.  jump makes the card
    a clickable link to the chart that produced the number (see kpi_jump): it
    adds a small "→" hint and an id/n_clicks the callback listens to."""
    body = [html.Div(label, className="stat-label"),
            html.Div(id=idv, className="stat-value", children="-")]
    if sub:
        body.append(html.Div(sub, className="stat-sub"))
    if jump:
        body.append(html.Div(jump, className="stat-jump"))
    cls = "stat card-lift" + (" stat--accent" if tone == "accent" else "")
    kwargs = {}
    if jump:
        cls += " stat--link"
        kwargs = {"id": idv + "-card", "n_clicks": 0}
    return html.Div(className=cls, **kwargs, children=[
        html.Div(icon, className="stat-icon"),
        html.Div(body, className="stat-body"),
    ])


# Steam's public CDN: game_id is the Steam AppID, so the cover art is here.
STEAM_IMG = "https://cdn.cloudflare.steamstatic.com/steam/apps/{}/header.jpg"


def _stars(pct):
    """review_score_pct (0-100) -> five star glyphs, filled then empty."""
    filled = max(0, min(5, int(round(pct / 20.0))))
    return [html.Span("★" * filled, className="gl-star-on"),
            html.Span("★" * (5 - filled), className="gl-star-off")]


def build_game_list(top, note=""):
    """The answer: the featured games as a list (logo, name, rating, metrics),
    highest final score first — mirrors the requested list layout."""
    if top.empty:
        out = []
        if note:
            out.append(html.Div(note, className="gl-note"))
        out.append(html.Div("No games qualify for this filter.",
                            className="gl-empty-msg"))
        return out

    head = html.Thead(html.Tr([
        html.Th("", className="gl-pick-h"),
        html.Th("#", className="gl-num-h"),
        html.Th("", className="gl-logo-h"),
        html.Th("Game"),
        html.Th("Rating"),
        html.Th("Growth (6 mo)"),
        html.Th("Waiting to buy"),
    ]))

    rows = []
    for i, (_, r) in enumerate(top.iterrows(), start=1):
        meta = f"{r.genre} · ${r.price_usd:.2f}"
        if r.on_sale:
            meta += f" · {int(r.discount_pct)}% off"
        rows.append(html.Tr(className="gl-row", children=[
            # Single-select tick (a radio dot): picks the one game shown in the
            # growth-vs-demand chart below. Clicking reports via n_clicks only;
            # the filled state is driven one-way from the sel-game store, so
            # there is no read/write loop on the control itself.
            html.Td(html.Div(className="gl-tick", title="Show this game below",
                             id={"type": "pick", "index": int(r.game_id)},
                             n_clicks=0), className="gl-pick"),
            html.Td(str(i), className="gl-num"),
            html.Td(html.Img(src=STEAM_IMG.format(int(r.game_id)),
                             className="gl-thumb", alt=str(r.game_name))),
            html.Td([html.Div([r.game_name]
                              + ([html.Span("sample", className="gl-chip")]
                                 if int(getattr(r, "is_synthetic", 0)) else []),
                              className="gl-name"),
                     html.Div(meta, className="gl-meta")]),
            html.Td(html.Div(_stars(r.review_score_pct)
                             + [html.Span(f"{r.review_score_pct:.0f}%",
                                          className="gl-pct")],
                             className="gl-rating")),
            html.Td(f"{r.growth_pct:+.0f}%", className="gl-metric gl-hov",
                    **{"data-game": str(int(r.game_id))}),
            html.Td(f"{r.wishlist_ratio:.1f}× waiting", className="gl-metric gl-hov",
                    **{"data-game": str(int(r.game_id))}),
        ]))

    out = []
    if note:
        out.append(html.Div(note, className="gl-note"))
    out.append(html.Table([head, html.Tbody(rows)], className="game-list"))
    return out


# --- hover sparklines: a tiny player-vs-demand preview per featured game -----
# Rendered as a lightweight inline SVG (no Plotly) so the hover tooltip is
# instant. The cells carry data-game; a small assets/hover.js clones the
# matching hidden node into a floating card that follows the cursor.
def _sparkline_svg(player, demand, w=240, h=58, pad=6):
    """Two-line sparkline (player growth, demand growth) as an SVG data URI."""
    pts = [(p, q) for p, q in zip(player, demand) if p == p and q == q]  # drop NaN
    if len(pts) < 2:
        pts = [(0.0, 0.0), (0.0, 0.0)]
    pa = [p for p, _ in pts]
    pb = [q for _, q in pts]
    lo = min(min(pa), min(pb), 0.0)
    hi = max(max(pa), max(pb), 0.0)
    if hi == lo:
        hi = lo + 1.0
    n = len(pts)

    def px(i):
        return pad + (w - 2 * pad) * (i / (n - 1))

    def py(v):
        return pad + (h - 2 * pad) * (1.0 - (v - lo) / (hi - lo))

    def line(vals):
        return " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))

    zero = py(0.0)
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' "
        f"viewBox='0 0 {w} {h}'>"
        f"<line x1='{pad}' y1='{zero:.1f}' x2='{w - pad}' y2='{zero:.1f}' "
        f"stroke='#C9CBD8' stroke-width='1' stroke-dasharray='3 3'/>"
        f"<polyline fill='none' stroke='{SPARK_PLAYER}' stroke-width='2' "
        f"stroke-linejoin='round' points='{line(pa)}'/>"
        f"<polyline fill='none' stroke='{SPARK_DEMAND}' stroke-width='2' "
        f"stroke-linejoin='round' points='{line(pb)}'/>"
        f"</svg>")
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


def build_spark_nodes(series, top):
    """One hidden node per featured game (keyed by data-game) holding its
    sparkline + a tiny legend, which hover.js copies into the floating card."""
    nodes = []
    for _, r in top.iterrows():
        gid = int(r.game_id)
        g = series[series["game_id"] == gid].sort_values("month")
        uri = _sparkline_svg(g["players_growth_pct"].tolist(),
                             g["wishlist_growth_pct"].tolist())
        nodes.append(html.Div(className="spark-hidden", **{"data-game": str(gid)},
                              children=[
            html.Div(r.game_name, className="spark-name"),
            html.Img(src=uri, className="spark-img", alt=""),
            html.Div([
                html.Span(className="spark-key spark-key--p"), "Player growth",
                html.Span(className="spark-key spark-key--d"), "Demand growth",
            ], className="spark-legend"),
            html.Div("Month-over-month %", className="spark-foot"),
        ]))
    return nodes


# --- sidebar (the "control panel") ------------------------------------------
sidebar = html.Div(className="sidebar", children=[
    html.Div(className="brand", children=[
        html.Div(className="brand-text", children=[
            html.Div("PDDS Final Project", className="brand-name"),
            html.Img(src=app.get_asset_url("steam-logo.png"),
                     className="brand-logo", alt="Steam"),
        ]),
    ]),

    html.Div([
        html.Div("Filters", className="side-section"),
        html.Div(className="side-block", children=[
            html.Label("Genre", className="side-label"),
            dcc.Dropdown(
                id="genre-dd", className="filter-dd",
                options=[{"label": "All genres", "value": "All"}]
                + [{"label": g, "value": g} for g in GENRES],
                value="All", clearable=False,
                style={"marginTop": "8px"}),
        ]),
    ]),

    html.Div([
        html.Div("Number of Games to feature", className="side-section"),
        html.Div(className="side-block", children=[
            html.Label("Feature 10 games", id="n-label", className="side-label"),
            dcc.Slider(id="n-featured", min=5, max=15, step=1, value=10,
                       marks={5: "5", 10: "10", 15: "15"},
                       tooltip={"placement": "bottom", "always_visible": False},
                       className="n-slider"),
            html.P("How many games fill the home-page banner.",
                   className="side-help", style={"marginTop": "8px",
                                                 "marginBottom": "0"}),
        ]),
    ]),

    html.Div([
        html.Div("Region", className="side-section"),
        html.Div(className="side-block", children=[
            html.Label("Country", className="side-label"),
            dcc.Dropdown(
                id="country-dd", className="filter-dd",
                options=[{"label": "All countries", "value": "All"}]
                + [{"label": COUNTRY_NAME[cid], "value": cid}
                   for cid in sorted(COUNTRY_NAME, key=COUNTRY_NAME.get)],
                value="All", clearable=False,
                style={"marginTop": "8px"}),
            html.Button("Reset to all countries", id="reset-btn", n_clicks=0,
                        className="reset-btn"),
            html.P("Pick a country here to filter every chart.",
                   className="side-help", style={"marginTop": "12px",
                                                 "marginBottom": "0"}),
        ]),
    ]),

    html.Div(className="side-foot", children=[
        html.Div("How this works", className="side-section"),
        html.P("Games pass three steps: well-reviewed → high engagement "
               "but few player → highest combination score of "
               "player growth + demand", className="side-help"),
    ]),
])


# --- funnel explainer: how the five charts lead to the top 10 ---------------
def funnel_step(badge, title, desc, ref, final=False, target=None, key=None):
    """One box in the 'how we chose these 10' flow: a numbered badge, a title
    and description, and (for the gates) which chart shows it.

    target = a chart id (c1, c2, heatmap) makes the box a clickable link that
    jumps to that chart on the Evidence tab (see funnel_jump); key must be unique
    across every funnel step so the pattern-matching ids don't collide."""
    cls = "funnel-step" + (" funnel-step--final" if final else "")
    kids = [html.Div(className="funnel-head", children=[
                html.Div(badge, className="funnel-badge"),
                html.Div(title, className="funnel-title"),
            ]),
            html.Div(desc, className="funnel-desc")]
    if ref:
        kids.append(html.Div(ref, className="funnel-ref"))
    kw = {}
    if target:
        cls += " funnel-step--link"
        kw = {"id": {"type": "funnel", "target": target, "index": key or title},
              "n_clicks": 0}
    return html.Div(className=cls, **kw, children=kids)


howto = html.Div(className="card howto", children=[
    html.Div(className="list-head", children=[
        html.H2("How the featured list is chosen", className="card-title"),
        html.P("Every game passes three gates. The survivors are then ranked, and "
               "you pick how many make the banner. See it in the Evidence tab.",
               className="card-sub"),
    ]),
    html.Div(className="funnel", children=[
        funnel_step("1", "Trusted", "80%+ positive and 1,000+ reviews", "Chart 1",
                    target="c1", key="h1"),
        html.Div("→", className="funnel-arrow"),
        funnel_step("2", "Candidates", "Played a lot, but by few people", "Chart 2",
                    target="c2", key="h2"),
        html.Div("→", className="funnel-arrow"),
        funnel_step("3", "Ranked", "Player Growth score + demand score, averaged",
                    "Scorecard", target="heatmap", key="h3"),
        html.Div("→", className="funnel-arrow"),
        funnel_step("★", "Featured", "The top N by all-round score", "", final=True),
    ]),
    html.P([
        "The rank is the ", html.B("average"), " of each game's growth score and "
        "demand score (each 0–100, measured among the candidates). That is why a "
        "game can reach the featured list ",
        html.B("without being #1 on any single chart"),
        " — it wins on the best all-round combination, not by leading one measure.",
    ], className="howto-note"),
])


# --- chart cards: the figure plus an inline "how it's measured" caption ------
# Each metric is explained right under the chart that uses it, so the method
# reads together with the visual instead of living in a separate glossary.
def chart_card(graph_id, note, extra=""):
    cls = "card card-lift" + (f" {extra}" if extra else "")
    return html.Div(className=cls, children=[
        # Pad the graph so its title lines up with the card/section titles above
        # it, instead of bleeding to the card's left edge.
        html.Div(className="chart-graph", children=[
            dcc.Graph(id=graph_id, config={"displaylogo": False}),
        ]),
        html.P([html.B("How it's measured: "), note], className="chart-note"),
    ])


# --- Tab 1: "The Pick" — KPIs, the answer list, and how we got there --------
tab_pick = html.Div(id="pane-pick", className="tab-pane", children=[
    html.Div(className="kpi-row", children=[
        kpi("kpi-trusted", "✓", "Trusted games", "80%+ positive & 1,000+ reviews",
            jump="See Chart 1 →"),
        kpi("kpi-candidates", "◎", "Candidates", "engaged, with few players",
            jump="See Chart 2 →"),
        kpi("kpi-featured", "★", "Featured", "by player growth + demand", tone="accent",
            jump="See the scorecard →"),
    ]),
    html.Div(className="card card-lift", children=[
        html.Div(className="list-head", children=[
            html.H2("Feature these games in next month's banner",
                    id="list-title", className="card-title"),
            html.P("The picks — already well-reviewed and engaged, "
                   "ranked on player growth + demand. Tick one game to inspect it in more detail below.",
                   className="card-sub"),
        ]),
        html.Div(id="answer-list", className="list-wrap"),
    ]),
    # Per-game drill-down: the player-growth vs demand-growth story for the one
    # game ticked in the list above (see single_select + update_trend).
    html.Div(className="card card-lift stack-gap", children=[
        html.Div(className="chart-graph", children=[
            dcc.Graph(id="game-trend", config={"displaylogo": False}),
        ]),
        html.P([html.B("Why this matters: "),
                "if demand (wishlist adds) is climbing while player growth stays "
                "flat, lots of people want the game but haven't bought it yet — "
                "featuring it on the home page (with a discount) can convert those "
                "wishlisters into buyers, and players follow."],
               className="chart-note"),
    ]),
    howto,
])


# --- Tab 2: "Evidence" — the five charts ------------------------------------
tab_evidence = html.Div(id="pane-evidence", className="tab-pane",
                        style={"display": "none"}, children=[
    html.Div(className="kpi-row", children=[
            kpi("kpi-trusted-ev", "✓", "Trusted games", "80%+ positive & 1,000+ reviews",
                jump="Jump to Chart 1 →"),
            kpi("kpi-candidates-ev", "◎", "Candidates", "engaged, with few players",
                jump="Jump to Chart 2 →"),
            kpi("kpi-featured-ev", "★", "Featured", "by player growth + demand", tone="accent",
                jump="Jump to the scorecard →"),
        ]),
    # Header card: the 3-step flow, so the charts below read as a pipeline.
    html.Div(className="card howto", children=[
        html.Div(className="list-head", children=[
            html.H2("How the picks are found — in 3 steps", className="card-title"),
            html.P("Each chart below is one step. Read them in order to see how "
                   "the featured list is built.", className="card-sub"),
        ]),
        html.Div(className="funnel", children=[
            funnel_step("1", "Well-reviewed", "High share of positive reviews",
                        "Chart 1", target="c1", key="e1"),
            html.Div("→", className="funnel-arrow"),
            funnel_step("2", "Under-played gems",
                        "Loved per player, but played by few", "Chart 2",
                        target="c2", key="e2"),
            html.Div("→", className="funnel-arrow"),
            funnel_step("3", "Ranked", "Top player growth + buyer demand",
                        "Scorecard", final=True, target="heatmap", key="e3"),
        ]),
    ]),
    html.Div(className="grid-2", children=[
        chart_card("c1",
                   "Review score = positive reviews ÷ total reviews. A game is "
                   "Trusted when that score is ≥ 80% and it has "
                   "≥ 1,000 reviews."),
        chart_card("c2",
                   "Hours per player = total playtime ÷ total players. A Good candidate "
                   "is a trusted game with above-median hours-per-player but "
                   "below-median players, among trusted games in the current filter."),
    ]),
    # Step 3 — the scorecard: it folds the old growth + demand bar charts into
    # one ranked table. Growth = player growth %, Demand = wishlist adds per
    # buyer, Overall = the final score that orders the featured list.
    chart_card("heatmap",
               "Each row is a featured game, each cell its real figure. "
               "Player Growth = player-base change over the last 6 months; Demand = "
               "wishlist adds per buyer over the same window (“9×” = 9 wishlists "
               "for every 1 sale); Overall = the final 0–100 score that ranks the "
               "list — the average of the game's Growth score and Demand score "
               "(each a 0–100 rank among the candidates). Rows are ordered by "
               "Overall, so the top row is the first banner slot. darker = "
               "stronger than the other featured games in that column.",
               extra="stack-gap"),
    html.P("Tip: use the Country filter in the sidebar to focus every chart on "
           "one country, then “Reset to all countries” to clear it.",
           className="map-hint"),
])


# --- main column ------------------------------------------------------------
main = html.Div(className="main", children=[
    html.Div(className="page-head", children=[
        html.Div([
            html.H1("Steam Home-page Planner Dashboard: Which games should we feature next month?",
                    id="page-title", className="page-title"),
            html.P("Well-reviewed, engaging games that few people play — "
                   "ranked by growth and buyer demand.",
                   className="page-sub"),
        ]),
        html.Div(className="head-badges", children=[
            html.Span("Data through Nov 2026", className="badge"),
        ]),
    ]),

    # The tab bar is only a selector; both panes stay mounted (below) so the
    # single data callback can always write to every chart and KPI.  A small
    # callback toggles which pane is visible.
    dcc.Tabs(id="tabs", value="pick", className="navtabs", children=[
        dcc.Tab(label="The Pick", value="pick",
                className="navtab", selected_className="navtab--on"),
        dcc.Tab(label="Evidence", value="evidence",
                className="navtab", selected_className="navtab--on"),
    ]),
    tab_pick,
    tab_evidence,

    # State shared by the KPI-jump and single-select callbacks.
    dcc.Store(id="sel-game"),          # game_id ticked in the list
    dcc.Store(id="scroll-target"),     # {id, t} a KPI click asks to scroll to
    dcc.Store(id="scroll-dummy"),      # clientside scroll output sink
])


app.layout = html.Div(className="app-shell", children=[
    sidebar, main,
    # Hidden per-game sparklines (filled by the main callback) + the floating
    # card that hover.js moves to the cursor when a Growth/Waiting cell is hovered.
    html.Div(id="spark-store", style={"display": "none"}),
    html.Div(id="hover-card", className="hover-card"),
])


# --- the Reset button clears the Region dropdown (the single source of truth
#     every chart reads from) -----------------------------------------------
@app.callback(Output("country-dd", "value"),
              Input("reset-btn", "n_clicks"),
              prevent_initial_call=True)
def set_country(_reset):
    return "All"


# --- tab switch: show one pane, hide the other (both stay mounted) -----------
@app.callback(Output("pane-pick", "style"), Output("pane-evidence", "style"),
              Input("tabs", "value"))
def switch_tab(tab):
    shown, hidden = {"display": "block"}, {"display": "none"}
    return (shown if tab == "pick" else hidden,
            shown if tab == "evidence" else hidden)


# --- featured-count label mirrors the slider --------------------------------
@app.callback(Output("n-label", "children"), Input("n-featured", "value"))
def _n_label(n):
    return f"Feature {int(n)} games"


# --- main callback: everything recomputes together --------------------------
@app.callback(
    Output("kpi-trusted", "children"), Output("kpi-candidates", "children"),
    Output("kpi-featured", "children"),
    Output("answer-list", "children"), Output("c1", "figure"), Output("c2", "figure"),
    Output("heatmap", "figure"), Output("sel-game", "data"),
    Output("page-title", "children"), Output("list-title", "children"),
    Output("spark-store", "children"),
    Input("genre-dd", "value"), Input("country-dd", "value"),
    Input("n-featured", "value"))
def update(genre, country, n):
    n = int(n or 10)
    conn = sqlite3.connect(DB)
    try:
        frame = metrics.compute(conn, genre, country, n)
        n_trusted, n_candidate, n_featured = metrics.card_counts(frame)

        top = metrics.featured_table(frame)
        note = (f"Only {n_featured} of {n} slots can be filled for this filter."
                if n_featured < n else "")

        answer = build_game_list(top, note=note)
        c1 = figures.fig_reviews(metrics.review_quality_counts(frame), n_trusted)
        c2 = figures.fig_engagement(metrics.scatter_trusted(frame), n_candidate)
        # The scorecard is fed the featured table directly: Growth (growth_pct),
        # Demand (wishlist_ratio) and Overall (final_score), already rank-ordered.
        heat = figures.fig_scorecard(top)
        # Hover sparklines for the Growth/Waiting cells (featured games only).
        fids = [int(g) for g in top["game_id"]] if not top.empty else []
        spark_series = metrics.monthly_series(conn, fids, country)
        sparks = build_spark_nodes(spark_series, top) if fids else []
    finally:
        conn.close()

    # Default the per-game drill-down to rank 1 whenever the list changes; a
    # click then overrides it (see pick_click). None when nothing qualifies.
    sel_default = int(top["game_id"].iloc[0]) if not top.empty else None

    # Big number + a muted "/ base" so the three cards read as a funnel:
    # trusted  →  candidates (of trusted)  →  featured (of candidates).
    trusted_val = f"{n_trusted}"
    candidate_val = [html.Span(f"{n_candidate}"),
                     html.Span(f" / {n_trusted}", className="stat-denom")]
    featured_val = [html.Span(f"{n_featured}"),
                    html.Span(f" / {n_candidate}", className="stat-denom")]

    # Dynamic headlines that name the actual number of games being featured, so
    # the page title and the list title stay in step with the N slider (and with
    # how many slots could really be filled). Singular when only one game.
    # Name the scope in the headline: worldwide when no country filter is set,
    # otherwise the selected country (so the question tracks the Region filter).
    where = ("worldwide" if country in (None, "All")
             else f"in {COUNTRY_NAME.get(int(country), 'this country')}")
    if n_featured == 0:
        # No games qualify — drop the "0" and stay generic; the real count is
        # already visible in the KPI and the note below.
        page_title = f"Which games should we feature next month {where}?"
        list_title = "No games match this filter yet"
    else:
        noun = "game" if n_featured == 1 else "games"
        page_title = f"Which {n_featured} {noun} should we feature next month {where}?"
        this_these = "this" if n_featured == 1 else "these"
        list_title = f"Feature {this_these} {n_featured} {noun} in next month's banner"

    return (trusted_val, candidate_val, featured_val,
            answer, c1, c2, heat, sel_default,
            page_title, list_title, sparks)


# --- single-select tick: clicking a row's dot selects that one game ----------
# n_clicks is Input-only (no write-back to the control), so there is no circular
# dependency; the main callback defaults sel-game to rank 1 on any list change.
@app.callback(Output("sel-game", "data", allow_duplicate=True),
              Input({"type": "pick", "index": ALL}, "n_clicks"),
              prevent_initial_call=True)
def pick_click(_clicks):
    trig = ctx.triggered_id
    if isinstance(trig, dict) and trig.get("type") == "pick" and any(_clicks):
        return trig["index"]
    return dash.no_update


# --- reflect the current selection as the filled dot (one-way, no loop) ------
# The dots' n_clicks is also an Input so this re-runs when the list is rebuilt
# (new dots appear), not only when sel-game changes value.
@app.callback(Output({"type": "pick", "index": ALL}, "className"),
              Input("sel-game", "data"),
              Input({"type": "pick", "index": ALL}, "n_clicks"),
              State({"type": "pick", "index": ALL}, "id"))
def mark_selected(sel, _clicks, ids):
    return ["gl-tick gl-tick--on" if i["index"] == sel else "gl-tick"
            for i in ids]


# --- the ticked game's player-growth vs demand-growth trend ------------------
@app.callback(Output("game-trend", "figure"),
              Input("sel-game", "data"), Input("country-dd", "value"))
def update_trend(gid, country):
    if not gid:
        return figures.fig_game_trend(None, "")
    conn = sqlite3.connect(DB)
    try:
        series = metrics.monthly_series(conn, [int(gid)], country)
    finally:
        conn.close()
    return figures.fig_game_trend(series, GAME_NAME.get(int(gid), ""))


# --- KPI cards jump to the chart that produced the number --------------------
# Clicking a KPI switches to the Evidence tab and asks the clientside callback
# below to scroll the matching chart into view.
_KPI_TARGET = {"kpi-trusted-card": "c1", "kpi-candidates-card": "c2",
               "kpi-featured-card": "heatmap",
               # Same cards duplicated on the Evidence tab (distinct ids).
               "kpi-trusted-ev-card": "c1", "kpi-candidates-ev-card": "c2",
               "kpi-featured-ev-card": "heatmap"}


# The Evidence KPIs show the same numbers — mirror them from the Pick KPIs,
# which the main callback already fills, instead of computing them twice.
@app.callback(Output("kpi-trusted-ev", "children"),
              Output("kpi-candidates-ev", "children"),
              Output("kpi-featured-ev", "children"),
              Input("kpi-trusted", "children"),
              Input("kpi-candidates", "children"),
              Input("kpi-featured", "children"))
def mirror_kpis(t, c, f):
    return t, c, f


@app.callback(Output("tabs", "value"), Output("scroll-target", "data"),
              Input("kpi-trusted-card", "n_clicks"),
              Input("kpi-candidates-card", "n_clicks"),
              Input("kpi-featured-card", "n_clicks"),
              Input("kpi-trusted-ev-card", "n_clicks"),
              Input("kpi-candidates-ev-card", "n_clicks"),
              Input("kpi-featured-ev-card", "n_clicks"),
              prevent_initial_call=True)
def kpi_jump(*clicks):
    target = _KPI_TARGET.get(ctx.triggered_id)
    if not target:
        return dash.no_update, dash.no_update
    # n_clicks (ever-increasing) makes the Store value change every click, so the
    # clientside scroll fires even when the same card is clicked twice.
    total = sum(c or 0 for c in clicks)
    return "evidence", {"id": target, "t": total}


app.clientside_callback(
    """function(d){
        if (d && d.id) {
            setTimeout(function(){
                var el = document.getElementById(d.id);
                if (el) el.scrollIntoView({behavior: 'smooth', block: 'start'});
            }, 180);
        }
        return '';
    }""",
    Output("scroll-dummy", "data"), Input("scroll-target", "data"))


if __name__ == "__main__":
    app.run(debug=False, port=8054)
