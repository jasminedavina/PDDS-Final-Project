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

import dash
from dash import dcc, html, Input, Output, State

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
app.title = "Steam Home Page Dashboard"

# The underlying Flask server, exposed for production WSGI servers (gunicorn):
#   gunicorn app:server
server = app.server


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
        html.Th("Growth (6 mo)"),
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
            html.Td([html.Div([r.game_name]
                              + ([html.Span("sample", className="gl-chip")]
                                 if int(getattr(r, "is_synthetic", 0)) else []),
                              className="gl-name"),
                     html.Div(meta, className="gl-meta")]),
            html.Td(html.Div(_stars(r.review_score_pct)
                             + [html.Span(f"{r.review_score_pct:.0f}%",
                                          className="gl-pct")],
                             className="gl-rating")),
            html.Td(f"{r.growth_pct:+.0f}%", className="gl-metric"),
            html.Td(f"{r.wishlist_ratio:.1f}× waiting", className="gl-metric"),
        ]))

    out = []
    if note:
        out.append(html.Div(note, className="gl-note"))
    out.append(html.Table([head, html.Tbody(rows)], className="game-list"))
    return out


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
               "growth + demand", className="side-help"),
    ]),
])


# --- funnel explainer: how the five charts lead to the top 10 ---------------
def funnel_step(badge, title, desc, ref, final=False):
    """One box in the 'how we chose these 10' flow: a numbered badge, a title
    and description, and (for the gates) which chart shows it."""
    cls = "funnel-step" + (" funnel-step--final" if final else "")
    kids = [html.Div(className="funnel-head", children=[
                html.Div(badge, className="funnel-badge"),
                html.Div(title, className="funnel-title"),
            ]),
            html.Div(desc, className="funnel-desc")]
    if ref:
        kids.append(html.Div(ref, className="funnel-ref"))
    return html.Div(className=cls, children=kids)


howto = html.Div(className="card howto", children=[
    html.Div(className="list-head", children=[
        html.H2("How the featured list is chosen", className="card-title"),
        html.P("Every game passes three gates. The survivors are then ranked, and "
               "you pick how many make the banner. See it in the Evidence tab.",
               className="card-sub"),
    ]),
    html.Div(className="funnel", children=[
        funnel_step("1", "Trusted", "80%+ positive and 1,000+ reviews", "Chart 1"),
        html.Div("→", className="funnel-arrow"),
        funnel_step("2", "Candidates", "Played a lot, but by few people", "Chart 2"),
        html.Div("→", className="funnel-arrow"),
        funnel_step("3", "Ranked", "Growth score + demand score, averaged",
                    "Charts 3 & 4"),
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
        kpi("kpi-trusted", "✓", "Trusted games", "80%+ positive & 1,000+ reviews"),
        kpi("kpi-candidates", "◎", "Candidates", "engaged, with few players"),
        kpi("kpi-featured", "★", "Featured", "by growth + demand", tone="accent"),
    ]),
    html.Div(className="card card-lift", children=[
        html.Div(className="list-head", children=[
            html.H2("Feature these games in next month's banner",
                    id="list-title", className="card-title"),
            html.P("The picks — already well-reviewed and engaged, "
                   "ranked on growth + demand.", className="card-sub"),
        ]),
        html.Div(id="answer-list", className="list-wrap"),
    ]),
    # Placement scorecard — orders the featured list for the banner; it lives
    # with the answer so the "what to feature" and "in what order" live together.
    chart_card("heatmap",
               "Each cell is the game's real figure — Rating (% positive), Revenue, "
               "Growth (last 6 months) and Demand (people waiting to buy per buyer). "
               "Darker = stronger than the other featured games in that column. "
               "How the order is decided: among the featured games, each one is "
               "scored 0–100 on these four measures (its rank versus the others on "
               "that measure); those four scores are averaged, and the highest "
               "average takes the top row — the first banner slot. Player counts "
               "aren't ranked here — being under-played is the point — so they live "
               "in the KPIs and the engagement chart instead.",
               extra="stack-gap"),
    howto,
])


# --- Tab 2: "Evidence" — the five charts ------------------------------------
tab_evidence = html.Div(id="pane-evidence", className="tab-pane",
                        style={"display": "none"}, children=[
    # Header card: the 3-step flow, so the charts below read as a pipeline.
    html.Div(className="card howto", children=[
        html.Div(className="list-head", children=[
            html.H2("How the picks are found — in 3 steps", className="card-title"),
            html.P("Each chart below is one step. Read them in order to see how "
                   "the featured list is built.", className="card-sub"),
        ]),
        html.Div(className="funnel", children=[
            funnel_step("1", "Well-reviewed", "High share of positive reviews",
                        "Chart 1"),
            html.Div("→", className="funnel-arrow"),
            funnel_step("2", "Under-played gems",
                        "Loved per player, but played by few", "Chart 2"),
            html.Div("→", className="funnel-arrow"),
            funnel_step("3", "Ranked", "Top player growth + buyer demand",
                        "Charts 3 & 4", final=True),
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
    # Charts 3 & 4 are horizontal bar charts with long game-name rows, so they
    # get the full width (stacked) rather than being squeezed side by side.
    chart_card("c3",
               "Growth % = how much the player base has changed over the last "
               "6 months (the latest month vs. 6 months ago). The Growth score "
               "ranks each candidate 0–100 on this. "
               "Why only some games? Only candidates that passed Charts 1–2 are "
               "ranked here, and just the top 15 by growth are shown.",
               extra="stack-gap"),
    chart_card("c4",
               "Demand = how many people are waiting to buy for each one who "
               "already has (wishlist adds ÷ sales), measured over the last "
               "6 months so it tracks recent momentum like Growth. “9×” means "
               "9 people wishlisted it for every 1 who bought it in that window. "
               "The Demand score ranks each candidate 0–100 on this. "
               "Why only some games? Only candidates that passed Charts 1–2 are "
               "ranked here, and just the top 15 by demand are shown.",
               extra="stack-gap"),
    html.P("Tip: use the Country filter in the sidebar to focus every chart on "
           "one country, then “Reset to all countries” to clear it.",
           className="map-hint"),
])


# --- Tab 3: "Homepage order" — compare featured games + ordering scorecard ---
tab_order = html.Div(id="pane-order", className="tab-pane",
                     style={"display": "none"}, children=[
    html.Div(className="card compare-card", children=[
        html.Div(className="list-head", children=[
            html.H2("Compare featured games", className="card-title"),
            html.P("Pick games to compare, month by month: their player growth, "
                   "revenue growth and demand growth (change in wishlist adds). ",
                   className="card-sub"),
        ]),
        html.Div(className="compare-wrap", children=[
            dcc.Dropdown(id="compare-dd", className="filter-dd", multi=True,
                         placeholder="Select featured games to compare…"),
        ]),
        # Shown when a filter change drops games that are no longer featured, so
        # the user isn't confused about why a line disappeared.
        html.Div(id="compare-note", className="compare-note"),
        # Remembers the selection the main callback last set, so a genuine user
        # edit of the dropdown can be told apart from a programmatic update and
        # clear the drop note.
        dcc.Store(id="note-sel"),
        # Period filter: separate Month + Year dropdowns for the start and end
        # of the window. The Month list is clamped per year (see callbacks), so
        # a month with no data can't be selected.
        html.Div(className="period-row", children=[
            html.Div(className="period-group", children=[
                html.Label("From", className="side-label"),
                html.Div(className="period-pair", children=[
                    dcc.Dropdown(id="from-month", className="filter-dd period-mo",
                                 options=_month_opts(FROM_Y), value=FROM_M,
                                 clearable=False),
                    dcc.Dropdown(id="from-year", className="filter-dd period-yr",
                                 options=YEAR_OPTIONS, value=FROM_Y,
                                 clearable=False),
                ]),
            ]),
            html.Div(className="period-group", children=[
                html.Label("To", className="side-label"),
                html.Div(className="period-pair", children=[
                    dcc.Dropdown(id="to-month", className="filter-dd period-mo",
                                 options=_month_opts(TO_Y), value=TO_M,
                                 clearable=False),
                    dcc.Dropdown(id="to-year", className="filter-dd period-yr",
                                 options=YEAR_OPTIONS, value=TO_Y,
                                 clearable=False),
                ]),
            ]),
            html.Button("Reset period", id="period-reset", className="reset-btn",
                        n_clicks=0),
        ]),
    ]),
    chart_card("ts-players",
               "Player growth = month-over-month % change in active players "
               "((this − last) ÷ last). Shown as a rate so games of any size compare "
               "on one axis; below 0 means the player base shrank that month.",
               extra="stack-gap"),
    chart_card("ts-demand",
               "Demand growth = month-over-month % change in wishlists added "
               "((this − last) ÷ last). Above 0 means more people added it to their "
               "wishlist than the month before; below 0 means fewer — so the line "
               "traces when demand is building or cooling. Shown as a rate so games "
               "of any size compare on one axis.",
               extra="stack-gap"),
    chart_card("ts-revenue",
               "Revenue growth = month-over-month % change in revenue, where "
               "Revenue = purchases × price × (1 − discount). Below 0 means revenue "
               "fell from the prior month, even if the game is still profitable. "
               "Free-to-play titles (price $0) earn through in-game purchases the "
               "dataset doesn’t track, so they’re flagged grey at 0 rather than plotted.",
               extra="stack-gap"),
])


# --- main column ------------------------------------------------------------
main = html.Div(className="main", children=[
    html.Div(className="page-head", children=[
        html.Div([
            html.H1("Which games should we feature next month?",
                    id="page-title", className="page-title"),
            html.P("A home-page planner dashboard that features well-reviewed "
                   "games that keep players engaged but that few people play — "
                   "ranked by how fast they are growing and how many people are "
                   "waiting to buy them.",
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
        dcc.Tab(label="Each Game Comparison", value="order",
                className="navtab", selected_className="navtab--on"),
    ]),
    tab_pick,
    tab_evidence,
    tab_order,
])


app.layout = html.Div(className="app-shell", children=[sidebar, main])


# --- the Reset button clears the Region dropdown (the single source of truth
#     every chart reads from) -----------------------------------------------
@app.callback(Output("country-dd", "value"),
              Input("reset-btn", "n_clicks"),
              prevent_initial_call=True)
def set_country(_reset):
    return "All"


# --- tab switch: show one pane, hide the others (all stay mounted) -----------
@app.callback(Output("pane-pick", "style"), Output("pane-evidence", "style"),
              Output("pane-order", "style"), Input("tabs", "value"))
def switch_tab(tab):
    shown, hidden = {"display": "block"}, {"display": "none"}
    return (shown if tab == "pick" else hidden,
            shown if tab == "evidence" else hidden,
            shown if tab == "order" else hidden)


# --- featured-count label mirrors the slider --------------------------------
@app.callback(Output("n-label", "children"), Input("n-featured", "value"))
def _n_label(n):
    return f"Feature {int(n)} games"


# --- main callback: everything recomputes together --------------------------
@app.callback(
    Output("kpi-trusted", "children"), Output("kpi-candidates", "children"),
    Output("kpi-featured", "children"),
    Output("answer-list", "children"), Output("c1", "figure"), Output("c2", "figure"),
    Output("c3", "figure"), Output("c4", "figure"),
    Output("heatmap", "figure"),
    Output("compare-dd", "options"), Output("compare-dd", "value"),
    Output("page-title", "children"), Output("list-title", "children"),
    Output("compare-note", "children"), Output("note-sel", "data"),
    Input("genre-dd", "value"), Input("country-dd", "value"),
    Input("n-featured", "value"), State("compare-dd", "value"))
def update(genre, country, n, compare_sel):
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
        c3 = figures.fig_growth(metrics.top_candidates_by(frame, "growth_pct"))
        c4 = figures.fig_demand(metrics.top_candidates_by(frame, "wishlist_ratio"))
        heat = figures.fig_scorecard(metrics.placement_scorecard(frame))
    finally:
        conn.close()

    # Compare dropdown: options = the featured games.
    options = [{"label": nm, "value": int(gid)}
               for gid, nm in zip(top["game_id"], top["game_name"])]
    option_vals = {o["value"] for o in options}
    top3 = [o["value"] for o in options[:3]]
    # Keep the user's comparison picks across ANY filter change (country, genre
    # or N) — a filter change shouldn't wipe their selection. Only the first
    # load (no selection yet) seeds the top 3.
    if compare_sel:
        # Keep the still-featured picks. If none survive the new filter, clear
        # the comparison (empty) rather than substituting other games — the
        # chart then shows its "pick games" empty state and the note says why.
        default = [v for v in compare_sel if v in option_vals]
    else:
        default = top3   # first load: start with the top 3

    # If the filter change dropped games the user was comparing, say which ones
    # and why, so a disappearing line isn't mistaken for missing data.
    dropped = [v for v in (compare_sel or []) if v not in option_vals]
    if dropped:
        names = ", ".join(GAME_NAME.get(v, "a game") for v in dropped)
        verb = "aren’t" if len(dropped) > 1 else "isn’t"
        compare_note = (f"{names} {verb} in the featured list for this filter, "
                        f"so {'they were' if len(dropped) > 1 else 'it was'} "
                        "removed from the comparison.")
    else:
        compare_note = ""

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
    if n_featured == 0:
        # No games qualify — drop the "0" and stay generic; the real count is
        # already visible in the KPI and the note below.
        page_title = "Which games should we feature next month?"
        list_title = "No games match this filter yet"
    else:
        noun = "game" if n_featured == 1 else "games"
        page_title = f"Which {n_featured} {noun} should we feature next month?"
        this_these = "this" if n_featured == 1 else "these"
        list_title = f"Feature {this_these} {n_featured} {noun} in next month's banner"

    return (trusted_val, candidate_val, featured_val,
            answer, c1, c2, c3, c4, heat, options, default,
            page_title, list_title, compare_note, default)


# --- clear the drop note once the user edits the comparison themselves -------
# Fires on every compare-dd change. If the new value equals what the main
# callback last set (note-sel), it's a programmatic update from a filter change,
# so the note is kept; any other change is a real user edit and clears it.
@app.callback(Output("compare-note", "children", allow_duplicate=True),
              Input("compare-dd", "value"), State("note-sel", "data"),
              prevent_initial_call=True)
def clear_compare_note(value, last_set):
    if (value or []) == (last_set or []):
        return dash.no_update
    return ""


# --- Tab 3 time-series: react to the compare selection, country + period -----
@app.callback(Output("ts-players", "figure"), Output("ts-revenue", "figure"),
              Output("ts-demand", "figure"),
              Input("compare-dd", "value"), Input("country-dd", "value"),
              Input("from-month", "value"), Input("from-year", "value"),
              Input("to-month", "value"), Input("to-year", "value"))
def update_series(selected, country, fm, fy, tm, ty):
    # Build "YYYY-MM" from the Month + Year dropdowns (fall back to full span
    # if a value is momentarily None while the options refresh).
    frm = f"{int(fy):04d}-{int(fm):02d}" if fm and fy else MIN_MONTH
    to = f"{int(ty):04d}-{int(tm):02d}" if tm and ty else MAX_MONTH
    if frm > to:                      # user inverted the range -> swap so it holds
        frm, to = to, frm
    conn = sqlite3.connect(DB)
    try:
        # Growth is computed over the FULL history, then the window is sliced,
        # so the first shown month still has a real month-over-month value.
        series = metrics.monthly_series(conn, selected or [], country)
    finally:
        conn.close()
    if not series.empty:
        m = series["month"].astype(str)
        series = series[(m >= frm) & (m <= to)]
    return (figures.fig_players_series(series),
            figures.fig_revenue_series(series),
            figures.fig_demand_series(series))


# --- clamp the Month list to the selected Year, for From and To ------------
# When the year changes, rebuild the month options and keep the current month
# if it still exists that year, else snap to the nearest valid one.
@app.callback(Output("from-month", "options"), Output("from-month", "value"),
              Input("from-year", "value"), State("from-month", "value"))
def _from_months(year, cur):
    months = MONTHS_BY_YEAR[int(year)]
    val = cur if cur in months else months[0]      # From -> earliest valid
    return _month_opts(int(year)), val


@app.callback(Output("to-month", "options"), Output("to-month", "value"),
              Input("to-year", "value"), State("to-month", "value"))
def _to_months(year, cur):
    months = MONTHS_BY_YEAR[int(year)]
    val = cur if cur in months else months[-1]     # To -> latest valid
    return _month_opts(int(year)), val


# --- period "Reset" restores the full span (months auto-correct after) ------
@app.callback(Output("from-year", "value"), Output("to-year", "value"),
              Output("from-month", "value", allow_duplicate=True),
              Output("to-month", "value", allow_duplicate=True),
              Input("period-reset", "n_clicks"), prevent_initial_call=True)
def _reset_period(_n):
    return FROM_Y, TO_Y, FROM_M, TO_M


if __name__ == "__main__":
    app.run(debug=False, port=8054)
