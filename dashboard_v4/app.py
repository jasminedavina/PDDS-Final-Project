"""
app.py — Steam Home Page Dashboard (v4).

Answer-first: the question at the top, the 10 recommended games right below it,
and five charts as the evidence.  A dark "control panel" sidebar holds the one
genre dropdown and the country selection; a clickable country map drives every
chart through a single callback.

Visual design follows the Plotly Cloud "Peak Demand Outlook" template: a light,
warm canvas, a near-black sidebar, white cards, Space Grotesk / Manrope type and
an amber accent — with a restrained gaming feel.

Run:  python app.py    (after make_db.py)
"""

import os
import sqlite3

import dash
from dash import dcc, html, Input, Output, State, ctx

import figures
import metrics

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

# Google Fonts — Manrope (body) + Poppins (headings / big numbers).
FONTS = [
    "https://fonts.googleapis.com/css2?"
    "family=Manrope:wght@400;500;600;700;800&"
    "family=Poppins:wght@500;600;700&display=swap",
]

app = dash.Dash(__name__, external_stylesheets=FONTS)
app.title = "Steam Home Page Dashboard"


def kpi(idv, icon, label, sub="", tone="plain"):
    """An icon-led stat card: icon tile + label, big number, small caption.

    tone="accent" fills the card teal — used only for the final "Featured"
    step, so the single pop of colour lands on the payoff."""
    body = [html.Div(label, className="stat-label"),
            html.Div(id=idv, className="stat-value", children="-")]
    if sub:
        body.append(html.Div(sub, className="stat-sub"))
    cls = "stat card-lift" + (" stat--accent" if tone == "accent" else "")
    return html.Div(className=cls, children=[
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
        html.Th("#", className="gl-num-h"),
        html.Th("", className="gl-logo-h"),
        html.Th("Game"),
        html.Th("Rating"),
        html.Th("Growth"),
        html.Th("Waiting to buy"),
    ]))

    rows = []
    for i, (_, r) in enumerate(top.iterrows(), start=1):
        meta = f"{r.genre} · ${r.price_usd:.2f}"
        if r.on_sale:
            meta += f" · {int(r.discount_pct)}% off"
        rows.append(html.Tr(className="gl-row", children=[
            html.Td(str(i), className="gl-num"),
            html.Td(html.Img(src=STEAM_IMG.format(int(r.game_id)),
                             className="gl-thumb", alt=str(r.game_name))),
            html.Td([html.Div(r.game_name, className="gl-name"),
                     html.Div(meta, className="gl-meta")]),
            html.Td(html.Div(_stars(r.review_score_pct)
                             + [html.Span(f"{r.review_score_pct:.0f}%",
                                          className="gl-pct")],
                             className="gl-rating")),
            html.Td(f"{r.growth_pct:+.0f}%", className="gl-metric"),
            html.Td(f"{r.wishlist_ratio:.1f} / sale", className="gl-metric"),
        ]))

    out = []
    if note:
        out.append(html.Div(note, className="gl-note"))
    out.append(html.Table([head, html.Tbody(rows)], className="game-list"))
    return out


# --- sidebar (the "control panel") ------------------------------------------
sidebar = html.Div(className="sidebar", children=[
    html.Div(className="brand", children=[
        html.Div(className="brand-mark"),
        html.Div([
            html.Div("FEATURE SCOUT", className="brand-name"),
            html.Div("Steam home-page planner", className="brand-sub"),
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
            html.P("Pick a country here, or click one on the map below — both "
                   "filter every chart.",
                   className="side-help", style={"marginTop": "12px",
                                                 "marginBottom": "0"}),
        ]),
    ]),

    html.Div(className="side-foot", children=[
        html.Div("How this works", className="side-section"),
        html.P("Games pass three steps: trusted (well reviewed) → candidate "
               "(engaged, few players) → featured (top 10 by growth + demand).",
               className="side-help"),
    ]),
])


# --- main column ------------------------------------------------------------
main = html.Div(className="main", children=[
    html.Div(className="page-head", children=[
        html.Div([
            html.H1("Which 10 games should we feature next month?",
                    className="page-title"),
            html.P("Feature well-reviewed games that keep players engaged but "
                   "that few people play yet — ranked by how fast they are "
                   "growing and how many people are waiting to buy them.",
                   className="page-sub"),
        ]),
        html.Div(className="head-badges", children=[
            html.Span("Data as of March 2026", className="badge"),
            html.Span("Engagement metrics synthetic", className="badge"),
        ]),
    ]),

    # Number cards.
    html.Div(className="kpi-row", children=[
        kpi("kpi-trusted", "✓", "Trusted games", "80%+ positive & 1,000+ reviews"),
        kpi("kpi-candidates", "◎", "Candidates", "engaged, with few players"),
        kpi("kpi-featured", "★", "Featured", "top 10 by growth + demand", tone="accent"),
    ]),

    # The answer — the 10 featured games, as a list.
    html.Div(className="card card-lift", children=[
        html.Div(className="list-head", children=[
            html.H2("Feature these games in next month's banner",
                    className="card-title"),
            html.P("Your 10 picks — already well-reviewed and engaged, "
                   "ranked on growth + demand.", className="card-sub"),
        ]),
        html.Div(id="answer-list", className="list-wrap"),
    ]),

    # Evidence: 2x2 then full-width map.
    html.Div(className="grid-2", children=[
        html.Div(className="card card-lift",
                 children=[dcc.Graph(id="c1", config={"displaylogo": False})]),
        html.Div(className="card card-lift",
                 children=[dcc.Graph(id="c2", config={"displaylogo": False})]),
    ]),
    html.Div(className="grid-2", children=[
        html.Div(className="card card-lift",
                 children=[dcc.Graph(id="c3", config={"displaylogo": False})]),
        html.Div(className="card card-lift",
                 children=[dcc.Graph(id="c4", config={"displaylogo": False})]),
    ]),
    html.Div(className="card card-lift stack-gap", children=[
        dcc.Graph(id="c5", config={"displaylogo": False})]),
    html.P("Tip: click a country on the map to filter every chart, then use "
           "“Reset to all countries” in the sidebar to clear it.",
           className="map-hint"),

    html.P("Data as of March 2026. Review scores and game details are real "
           "(Kaggle Top Steam Games). Players, playtime, wishlists, purchases "
           "and the country split are synthetic.", className="foot-note"),
])


app.layout = html.Div(className="app-shell", children=[sidebar, main])


# --- country selection: a map click or reset drives the Region dropdown, so
#     the dropdown is the single source of truth every chart reads from -------
@app.callback(Output("country-dd", "value"),
              Input("c5", "clickData"), Input("reset-btn", "n_clicks"),
              prevent_initial_call=True)
def set_country(click, _reset):
    if ctx.triggered_id == "reset-btn":
        return "All"
    if click and click.get("points"):
        iso = click["points"][0].get("location")
        return ISO_TO_ID.get(iso, "All")
    return dash.no_update


# --- main callback: everything recomputes together --------------------------
@app.callback(
    Output("kpi-trusted", "children"), Output("kpi-candidates", "children"),
    Output("kpi-featured", "children"),
    Output("answer-list", "children"), Output("c1", "figure"), Output("c2", "figure"),
    Output("c3", "figure"), Output("c4", "figure"), Output("c5", "figure"),
    Input("genre-dd", "value"), Input("country-dd", "value"))
def update(genre, country):
    conn = sqlite3.connect(DB)
    try:
        frame = metrics.compute(conn, genre, country)
        n_trusted, n_candidate, n_featured = metrics.card_counts(frame)

        top = metrics.top10_table(frame)
        note = (f"Only {n_featured} games qualify for this filter."
                if n_featured < 10 else "")

        answer = build_game_list(top, note=note)
        c1 = figures.fig_reviews(metrics.review_quality_counts(frame), n_trusted)
        c2 = figures.fig_engagement(metrics.scatter_trusted(frame), n_candidate)
        c3 = figures.fig_growth(metrics.top_candidates_by(frame, "growth_pct"))
        c4 = figures.fig_demand(metrics.top_candidates_by(frame, "wishlist_ratio"))
        c5 = figures.fig_map(metrics.map_data(conn, list(top["game_id"])))
    finally:
        conn.close()

    # Big number + a muted "/ base" so the three cards read as a funnel:
    # trusted  →  candidates (of trusted)  →  featured (of candidates).
    trusted_val = f"{n_trusted}"
    candidate_val = [html.Span(f"{n_candidate}"),
                     html.Span(f" / {n_trusted}", className="stat-denom")]
    featured_val = [html.Span(f"{n_featured}"),
                    html.Span(f" / {n_candidate}", className="stat-denom")]
    return (trusted_val, candidate_val, featured_val,
            answer, c1, c2, c3, c4, c5)


if __name__ == "__main__":
    app.run(debug=False, port=8054)
