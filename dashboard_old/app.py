"""
app.py — the Hidden Gems Dashboard (Plotly Dash), retro-arcade themed.

Two tabs:
  1. "HOW TO USE"  — instructions / guide.
  2. "DASHBOARD"   — the six question charts + the top-10 pick list.

Features:
  - light ("day") / dark ("night") theme toggle (retro arcade styling in
    assets/arcade.css; figures re-render to match),
  - release month+year range (From / To), a Genre filter with "All genres",
    a Country filter ("All" + each country, also set by clicking the map),
  - clicking a genre bubble to focus, and a Reset that clears every filter.

Run:  python app.py   ->  http://127.0.0.1:8050
"""

import calendar
import os

import pandas as pd
from dash import Dash, html, dcc, dash_table, Input, Output, State, no_update

from data import load_from_db, genre_summary, enrich_stats, read_meta
import figures as F
from figures import GENRE_ALL

# --- Load data once at startup ----------------------------------------------
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "steam.db")
GAMES, COUNTRIES, STATS = load_from_db(DB_PATH)
ESTATS = enrich_stats(GAMES, COUNTRIES, STATS)
META = read_meta(DB_PATH)

GAMES["period"] = GAMES["release_date"].dt.to_period("M").astype(str)
PERIODS = sorted(GAMES["period"].unique())


PERIOD_MIN, PERIOD_MAX = PERIODS[0], PERIODS[-1]

# Separate Year and Month options for the date filter.
YEARS = sorted({int(p[:4]) for p in PERIODS})
YEAR_OPTIONS = [{"label": str(y), "value": y} for y in YEARS]
MONTH_OPTIONS = [{"label": calendar.month_abbr[m], "value": m} for m in range(1, 13)]
FROM_Y, FROM_M = int(PERIOD_MIN[:4]), int(PERIOD_MIN[5:7])
TO_Y, TO_M = int(PERIOD_MAX[:4]), int(PERIOD_MAX[5:7])

GENRE_OPTIONS = [GENRE_ALL] + sorted(GAMES["genre"].unique())
COUNTRY_OPTIONS = ["All"] + list(COUNTRIES.sort_values("country_name")["country_name"])

DEFAULT_THEME = "dark"
DEFAULT_SKIN = "arcade"   # "arcade" (retro) or "plain" (ordinary UI)


def ym_to_period(year, month):
    """Combine separate year + month dropdown values into a 'YYYY-MM' string."""
    year = int(year) if year is not None else FROM_Y
    month = int(month) if month is not None else 1
    return f"{year}-{month:02d}"


def filter_by_period(lo, hi):
    """Return (games, summary, enriched_stats) for a 'YYYY-MM' period range."""
    if lo is None:
        lo = PERIOD_MIN
    if hi is None:
        hi = PERIOD_MAX
    if lo > hi:
        lo, hi = hi, lo
    games = GAMES[(GAMES["period"] >= lo) & (GAMES["period"] <= hi)]
    summary = genre_summary(games)
    estats = ESTATS[ESTATS["game_id"].isin(games["AppID"])]
    return games, summary, estats


# --- Small layout helpers ----------------------------------------------------
def kpi_card(card_id, label):
    return html.Div(className="card kpi", children=[
        html.Div(id=card_id, className="v"),
        html.Div(label, className="l"),
    ])


def updated_line():
    built = META.get("built_at", "unknown")
    snap = META.get("snapshot_date", "—")
    n_games = META.get("n_games", str(len(GAMES)))
    n_real = META.get("n_real", "—")
    n_syn = META.get("n_synthetic", "—")
    return html.Div(className="meta-strip", children=[
        html.Span([html.B("🕹 DATA LAST UPDATED: "), built]),
        html.Span([html.B("SNAPSHOT: "), snap]),
        html.Span([html.B("GAMES: "), f"{n_games} ({n_real} real + {n_syn} synthetic)"]),
    ])


def _tc_row(i, r):
    return html.Div(className="tc-row", children=[
        html.Span(f"{i}", className="tc-rank"),
        html.Span(r["country"], className="tc-name"),
        html.Span(f"{r['wpp']:.2f}", className="tc-val"),
    ])


def _top_countries_children(estats, genre):
    """Ranked 'Top Countries' list beside the map — two columns (1-5, 6-10)."""
    rows = F.top_countries(estats, genre, n=10)
    if not rows:
        return None
    half = (len(rows) + 1) // 2
    col1 = [_tc_row(i, r) for i, r in enumerate(rows[:half], 1)]
    col2 = [_tc_row(i, r) for i, r in enumerate(rows[half:], half + 1)]
    return [
        html.Div(className="tc-head", children="TOP COUNTRIES · wishlists / player"),
        html.Div(className="tc-cols", children=[
            html.Div(className="tc-col", children=col1),
            html.Div(className="tc-col", children=col2),
        ]),
        html.Div(className="tc-foot", children="1.00 = normal for that country · "
                 "higher = more wishlists per player. Country data is synthetic."),
    ]


def _price_callout_children(c):
    """Text summary beside chart 5."""
    if not c:
        return None
    all_label = "all games" if c["noun"] == "all genres" else f"all {c['noun']} games"
    return [
        html.Div("💡 READ-OUT", className="callout-head"),
        html.P([
            "Most hidden gems sit in the ", html.B(c["band"]), " band.",
        ]),
        html.P([
            "Typical hidden gem: ", html.B(f"${c['gem_median']:.2f}"),
            html.Br(),
            "vs ", html.B(f"${c['all_median']:.2f}"),
            f" for {all_label}.",
        ]),
    ]


def chart_card(graph_id, extra=None):
    children = [dcc.Graph(id=graph_id, config={"displaylogo": False})]
    if extra is not None:
        children.append(extra)
    return html.Div(className="card", children=children)


# --- Tab content -------------------------------------------------------------
def instructions_layout():
    return html.Div(className="card info-card", children=[
        html.H2("▸ HOW TO PLAY"),
        html.P("This dashboard hunts for HIDDEN GEMS: games that are genuinely "
               "well-reviewed but that few people have on their wishlist — the "
               "ones worth promoting. Use it to pick which games (and which "
               "countries) a monthly promotion campaign should target.", className="lead"),

        html.H3("THE CONTROLS"),
        html.Ul(children=[
            html.Li([html.B("Released (month & year)"), " — set a From / To "
                     "range to look at games released in a particular window."]),
            html.Li([html.B("Genre"), " — leave on ", html.B("“All genres”"),
                     " to see everything, or pick one to focus charts 3, 5, 6 "
                     "and the table. Clicking a bubble in chart 1 also sets it."]),
            html.Li([html.B("Country"), " — leave on ", html.B("“All”"), ", or "
                     "pick a country (or click it on the map) to rank the Top-10 "
                     "table by average playtime there."]),
            html.Li([html.B("Reset"), " — clears every filter back to the start."]),
            html.Li([html.B("☀ / 🌙 toggle"), " (top-right) — switch between day "
                     "and night mode."]),
            html.Li([html.B("▦ Plain UI / 🎮 Arcade UI toggle"), " (top-right) — "
                     "switch between the retro arcade look and a plain, ordinary "
                     "dashboard. Works with day or night mode."]),
        ]),

        html.H3("THE SIX CHARTS"),
        html.Ul(children=[
            html.Li([html.B("1 · Loved but wishlisted less?"), " Each bubble is a "
                     "genre: high + left = well-reviewed but low demand = worth "
                     "promoting (orange)."]),
            html.Li([html.B("2 · Gem share by genre."), " How much of each genre "
                     "is a hidden gem vs. already-popular vs. lower-rated."]),
            html.Li([html.B("3 · Which games are hidden gems?"), " Every game in "
                     "the selection — orange dots above the 85% line and left of "
                     "the median are the gems."]),
            html.Li([html.B("4 · Already on sale?"), " Share of each genre that is "
                     "already discounted. A short bar = promotion headroom."]),
            html.Li([html.B("5 · Gem price ladder."), " What hidden gems cost, "
                     "split into not-yet-on-sale vs. already-on-sale."]),
            html.Li([html.B("6 · Where do people want games most?"), " Wishlists "
                     "per player by country — darker = more untapped interest."]),
        ]),

        html.H3("HOW THE NUMBERS ARE WORKED OUT"),
        html.Ul(children=[
            html.Li([html.Span("GEM", className="badge gem"),
                     html.B("Hidden gem"), " = well-reviewed, but fewer wishlist "
                     "players than the median game of its genre (in the period)."]),
            html.Li([html.Span("POP", className="badge pop"),
                     html.B("Well reviewed, popular"), " = 85%+ positive & 1,000+ "
                     "reviews, but plenty of wishlist players already."]),
            html.Li([html.Span("LOW", className="badge low"),
                     html.B("Lower rated"), " = below the well-reviewed bar."]),
            html.Li([html.B("Wishlist players"), " = a synthetic estimate of how "
                     "many people have a game on their wishlist (Steam publishes "
                     "no wishlist data)."]),
        ]),
    ])


def dashboard_layout():
    return html.Div(children=[
        # --- Filter bar ---
        html.Div(className="card filterbar", children=[
            html.Div(className="field", style={"flex": "2.4", "minWidth": "380px"},
                     children=[
                html.Label("Released (from → to)"),
                html.Div(style={"display": "flex", "gap": "8px",
                                "alignItems": "center"}, children=[
                    dcc.Dropdown(id="from-month", options=MONTH_OPTIONS, value=FROM_M,
                                 clearable=False, style={"flex": "1", "minWidth": "78px"}),
                    dcc.Dropdown(id="from-year", options=YEAR_OPTIONS, value=FROM_Y,
                                 clearable=False, style={"flex": "1", "minWidth": "84px"}),
                    html.Span("to", className="sep"),
                    dcc.Dropdown(id="to-month", options=MONTH_OPTIONS, value=TO_M,
                                 clearable=False, style={"flex": "1", "minWidth": "78px"}),
                    dcc.Dropdown(id="to-year", options=YEAR_OPTIONS, value=TO_Y,
                                 clearable=False, style={"flex": "1", "minWidth": "84px"}),
                ]),
            ]),
            html.Div(className="field", style={"flex": "1", "minWidth": "150px"},
                     children=[
                html.Label("Genre"),
                dcc.Dropdown(id="genre-dd", options=GENRE_OPTIONS,
                             value=GENRE_ALL, clearable=False),
            ]),
            html.Div(className="field", style={"flex": "1", "minWidth": "150px"},
                     children=[
                html.Label("Country"),
                dcc.Dropdown(id="country-dd", options=COUNTRY_OPTIONS,
                             value="All", clearable=False),
            ]),
            html.Button("RESET", id="reset-btn", n_clicks=0, className="btn"),
        ]),

        # --- KPI row ---
        html.Div(className="kpi-row", children=[
            kpi_card("kpi-genres", "hidden-gem genres"),
            kpi_card("kpi-sale", "of the shown gems are already on sale"),
            kpi_card("kpi-country", "top country by wishlists/player"),
        ]),

        # --- Charts 1-4 in the 2-column grid ---
        html.Div(className="chart-grid", children=[
            chart_card("c1-graph"),
            chart_card("c2-graph"),
            chart_card("c3-graph"),
            chart_card("c4-graph"),
        ]),

        # --- Chart 5 (full width): price ladder + side callout ---
        html.Div(className="card wide-card", children=[
            html.Div(className="wide-main", children=[
                dcc.Graph(id="c5-graph", config={"displaylogo": False}),
            ]),
            html.Div(className="wide-side", children=[
                html.Div(id="price-callout", className="callout"),
            ]),
        ]),

        # --- Chart 6 (full width): map + Top Countries list ---
        html.Div(className="card wide-card", children=[
            html.Div(className="wide-main", children=[
                dcc.Graph(id="c6-graph", config={"displaylogo": False}),
                html.Div(className="map-note", children=[
                    html.Span("Tip: click a country to rank the table by its playtime.",
                              className="tip"),
                    html.Span(id="country-label", className="rank"),
                ]),
            ]),
            html.Div(className="wide-side", children=[
                html.Div(id="top-countries", className="top-countries"),
            ]),
        ]),

        # --- Top-10 table ---
        html.Div(className="card table-card", children=[
            html.Div(className="table-head", children=[
                html.H3("🏆 TOP 10 CAMPAIGN PICKS"),
                dcc.Checklist(
                    id="hide-sale",
                    options=[{"label": " Hide games already on sale", "value": "hide"}],
                    value=["hide"],
                    style={"fontSize": "13px"},
                ),
            ]),
            html.P("Hidden gems ranked by average playtime (how sticky they are "
                   "where people play).", className="caption"),
            dash_table.DataTable(
                id="top10",
                style_cell={"fontFamily": "Space Mono, monospace", "fontSize": "14px",
                            "padding": "8px", "textAlign": "left",
                            "border": "none"},
                style_header={"fontWeight": "700"},
                style_data_conditional=[{
                    "if": {"filter_query": "{rank} = 1"},
                    "fontWeight": "700",
                }],
                style_as_list_view=True,
            ),
        ]),

        # --- Methodology ---
        html.Div(className="card method-card", children=[
            html.H3("HOW THE NUMBERS ARE WORKED OUT"),
            html.Ul(children=[
                html.Li([html.B("Wishlist players"), " — a synthetic estimate of "
                         "how many people have a game on their wishlist (our demand "
                         "proxy). Steam publishes no wishlist data."]),
                html.Li([html.B("Well reviewed"), " = 85%+ positive and 1,000+ "
                         "reviews."]),
                html.Li([html.B("Hidden gem"), " = a well-reviewed game with fewer "
                         "wishlist players than the median game of its genre, in "
                         "the selected period."]),
                html.Li([html.B("Untapped interest"), " = wishlists per player "
                         "(1.00 = that country's normal); higher means interest "
                         "not yet converted to players."]),
            ]),
        ]),
    ])


# --- App ---------------------------------------------------------------------
app = Dash(__name__, suppress_callback_exceptions=True)
app.title = "Steam Game Hidden Gems Dashboard"
server = app.server

app.layout = html.Div(className="app-root", children=[
    dcc.Store(id="theme-store", data=DEFAULT_THEME),
    html.Div(id="theme-sink", style={"display": "none"}),
    dcc.Store(id="skin-store", data=DEFAULT_SKIN),
    html.Div(id="skin-sink", style={"display": "none"}),

    html.Div(className="app-header", children=[
        html.Div(children=[
            html.H1("★ Steam Game Hidden Gems Dashboard ★", className="page-title"),
            html.P("Well-reviewed games that few people wishlist and where to "
                   "promote them.", className="subtitle"),
        ]),
        html.Div(className="header-btns", children=[
            html.Button("▦ PLAIN UI", id="skin-btn", n_clicks=0,
                        className="theme-btn skin-btn"),
            html.Button("☀ DAY MODE", id="theme-btn", n_clicks=0, className="theme-btn"),
        ]),
    ]),

    updated_line(),

    dcc.Tabs(id="tabs", value="info", className="app-tabs", children=[
        dcc.Tab(label="📖 HOW TO USE", value="info",
                className="app-tab", selected_className="app-tab--selected"),
        dcc.Tab(label="📊 DASHBOARD", value="dash",
                className="app-tab", selected_className="app-tab--selected"),
    ]),
    html.Div(id="tab-content"),
])


# --- Tab switch: render the active tab's content -----------------------------
@app.callback(Output("tab-content", "children"), Input("tabs", "value"))
def render_tab(tab):
    return dashboard_layout() if tab == "dash" else instructions_layout()


# --- Theme toggle ------------------------------------------------------------
@app.callback(
    Output("theme-store", "data"),
    Output("theme-btn", "children"),
    Input("theme-btn", "n_clicks"),
    State("theme-store", "data"),
    prevent_initial_call=True,
)
def toggle_theme(_n, current):
    new = "light" if (current or DEFAULT_THEME) == "dark" else "dark"
    label = "☀ DAY MODE" if new == "dark" else "🌙 NIGHT MODE"
    return new, label


# Apply the theme to <html> so CSS variables (and portaled menus) follow it.
app.clientside_callback(
    "function(theme){document.documentElement.setAttribute("
    "'data-theme', theme || 'dark'); return '';}",
    Output("theme-sink", "children"),
    Input("theme-store", "data"),
)


# --- Skin toggle (arcade <-> plain UI) --------------------------------------
@app.callback(
    Output("skin-store", "data"),
    Output("skin-btn", "children"),
    Input("skin-btn", "n_clicks"),
    State("skin-store", "data"),
    prevent_initial_call=True,
)
def toggle_skin(_n, current):
    new = "plain" if (current or DEFAULT_SKIN) == "arcade" else "arcade"
    # Button shows the skin you'd switch TO.
    label = "▦ PLAIN UI" if new == "arcade" else "🎮 ARCADE UI"
    return new, label


# Apply the skin to <html> so the plain-skin CSS overrides kick in.
app.clientside_callback(
    "function(skin){document.documentElement.setAttribute("
    "'data-skin', skin || 'arcade'); return '';}",
    Output("skin-sink", "children"),
    Input("skin-store", "data"),
)


# --- Interaction: click a chart-1 bubble -> set the genre dropdown -----------
@app.callback(
    Output("genre-dd", "value"),
    Input("c1-graph", "clickData"),
    prevent_initial_call=True,
)
def genre_from_click(click):
    if not click:
        return no_update
    return click["points"][0]["customdata"][0]


# --- Interaction: click the map -> set the Country dropdown ------------------
@app.callback(
    Output("country-dd", "value"),
    Input("c6-graph", "clickData"),
    prevent_initial_call=True,
)
def country_from_click(click):
    if not click:
        return no_update
    iso3 = click["points"][0]["location"]
    match = COUNTRIES.loc[COUNTRIES["iso3"] == iso3, "country_name"]
    return match.iloc[0] if len(match) else no_update


# --- Interaction: Reset clears every filter ---------------------------------
@app.callback(
    Output("from-month", "value"),
    Output("from-year", "value"),
    Output("to-month", "value"),
    Output("to-year", "value"),
    Output("genre-dd", "value", allow_duplicate=True),
    Output("country-dd", "value", allow_duplicate=True),
    Input("reset-btn", "n_clicks"),
    prevent_initial_call=True,
)
def reset_filters(_n):
    return FROM_M, FROM_Y, TO_M, TO_Y, GENRE_ALL, "All"


# --- Main update -------------------------------------------------------------
@app.callback(
    Output("c1-graph", "figure"),
    Output("c2-graph", "figure"),
    Output("c3-graph", "figure"),
    Output("c4-graph", "figure"),
    Output("c5-graph", "figure"),
    Output("c6-graph", "figure"),
    Output("price-callout", "children"),
    Output("top10", "columns"),
    Output("top10", "data"),
    Output("top-countries", "children"),
    Output("kpi-genres", "children"),
    Output("kpi-sale", "children"),
    Output("kpi-country", "children"),
    Output("country-label", "children"),
    Input("from-month", "value"),
    Input("from-year", "value"),
    Input("to-month", "value"),
    Input("to-year", "value"),
    Input("genre-dd", "value"),
    Input("country-dd", "value"),
    Input("hide-sale", "value"),
    Input("theme-store", "data"),
    Input("skin-store", "data"),
)
def update(from_month, from_year, to_month, to_year,
           genre, country, hide_sale, theme, skin):
    dark = (theme or DEFAULT_THEME) == "dark"
    skin = skin or DEFAULT_SKIN
    lo = ym_to_period(from_year, from_month)
    hi = ym_to_period(to_year, to_month)
    games, summary, estats = filter_by_period(lo, hi)

    c1 = F.fig_q1_genres(summary, genre, dark)
    c2 = F.fig_gem_share(summary, genre, dark)
    c3 = F.fig_q2_games(games, genre, dark)
    c4 = F.fig_q3_promotion(summary, genre, dark)
    c5 = F.fig_gem_price(games, genre, dark)
    c6 = F.fig_q4_countries(estats, genre, dark)
    for fig in (c1, c2, c3, c4, c5, c6):
        F.apply_skin(fig, skin)
    callout = _price_callout_children(F.price_callout(games, genre))

    hide_on_sale = bool(hide_sale) and "hide" in hide_sale
    columns, data = F.top10_table(games, estats, genre, country, hide_on_sale)
    top_countries_list = _top_countries_children(estats, genre)

    n_gem_genres = int((summary["n_hidden_gems"] > 0).sum()) if not summary.empty else 0

    gsel = games if genre == GENRE_ALL else games[games["genre"] == genre]
    esel = estats if genre == GENRE_ALL else estats[estats["genre"] == genre]

    gems = gsel[gsel["hidden_gem"]]
    sale_pct = f"{gems['on_sale'].mean() * 100:.0f}%" if len(gems) else "—"

    sel = esel[esel["hidden_gem"]]
    if len(sel):
        by_c = sel.groupby("country_name").apply(
            lambda d: d["wishlists"].sum() / max(d["players"].sum(), 1),
            include_groups=False,
        )
        top_country = by_c.idxmax()
    else:
        top_country = "—"

    label = (f"Ranking playtime in: {country}"
             if country and country != "All" else "Ranking: global average")

    return (c1, c2, c3, c4, c5, c6, callout, columns, data, top_countries_list,
            str(n_gem_genres), sale_pct, top_country, label)


if __name__ == "__main__":
    app.run(debug=True)
