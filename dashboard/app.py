"""
app.py — the Hidden Gems Dashboard (Plotly Dash, one page).

Reads the SQLite database (via data.load_from_db), then wires the four
question charts + the top-10 table together with three interactions:
  - a release-year range slider that filters everything,
  - clicking a genre bubble in Q1 to drive Q2/Q3/Q4 + the table,
  - clicking a country on the Q4 map to re-rank the table (with a reset).

Run:  python app.py   ->  http://127.0.0.1:8050
"""

import os

from dash import Dash, html, dcc, dash_table, Input, Output, State, ctx, no_update

from data import load_from_db, genre_summary, enrich_stats
import figures as F

# --- Load data once at startup ----------------------------------------------
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "steam.db")
GAMES, COUNTRIES, STATS = load_from_db(DB_PATH)
ESTATS = enrich_stats(GAMES, COUNTRIES, STATS)   # stats + game/country attrs

YEAR_MIN = int(GAMES["release_year"].min())
YEAR_MAX = int(GAMES["release_year"].max())


def default_genre():
    """Top hidden-gem genre = highest well-reviewed share among the genres
    whose engagement (median rpm) is below the typical genre."""
    s = genre_summary(GAMES)
    low_rpm = s[s["median_rpm"] < s["median_rpm"].median()]
    return low_rpm.sort_values("well_reviewed_share", ascending=False).iloc[0]["genre"]


DEFAULT_GENRE = default_genre()
GENRE_OPTIONS = sorted(GAMES["genre"].unique())


def filter_by_year(year_range):
    """Return (games, summary, enriched_stats) filtered to the year range."""
    lo, hi = year_range
    games = GAMES[(GAMES["release_year"] >= lo) & (GAMES["release_year"] <= hi)]
    summary = genre_summary(games)
    estats = ESTATS[ESTATS["game_id"].isin(games["AppID"])]
    return games, summary, estats


# --- Reusable style bits -----------------------------------------------------
CARD = {"background": "white", "borderRadius": "10px", "padding": "16px",
        "boxShadow": "0 1px 4px rgba(0,0,0,0.08)"}
HIGHLIGHT = F.HIGHLIGHT


def kpi_card(card_id, label):
    return html.Div(style={**CARD, "flex": "1", "textAlign": "center"}, children=[
        html.Div(id=card_id, style={"fontSize": "26px", "fontWeight": "700",
                                    "color": HIGHLIGHT}),
        html.Div(label, style={"fontSize": "13px", "color": "#666",
                               "marginTop": "4px"}),
    ])


# --- App ---------------------------------------------------------------------
app = Dash(__name__)
server = app.server   # for gunicorn / deployment

app.layout = html.Div(
    style={"maxWidth": "1280px", "margin": "0 auto", "padding": "24px",
           "fontFamily": "Arial, sans-serif", "background": "#F7F8FA"},
    children=[
        dcc.Store(id="country-store"),   # holds the clicked country name (or None)

        html.H1("Hidden Gems Dashboard",
                style={"marginBottom": "4px", "color": "#2B2B2B"}),
        html.P("Well-reviewed games that few people play — and where to promote "
               "them. Pick a genre or click the charts to explore.",
               style={"color": "#666", "marginTop": "0"}),

        # Controls
        html.Div(style={"display": "flex", "gap": "24px", "alignItems": "flex-end",
                        "flexWrap": "wrap", "margin": "16px 0"}, children=[
            html.Div(style={"flex": "2", "minWidth": "320px"}, children=[
                html.Label("Release year", style={"fontSize": "13px", "color": "#666"}),
                dcc.RangeSlider(
                    id="year-slider", min=YEAR_MIN, max=YEAR_MAX, step=1,
                    value=[YEAR_MIN, YEAR_MAX],
                    marks={y: str(y) for y in range(YEAR_MIN, YEAR_MAX + 1)},
                    tooltip={"placement": "bottom"},
                ),
            ]),
            html.Div(style={"flex": "1", "minWidth": "200px"}, children=[
                html.Label("Genre", style={"fontSize": "13px", "color": "#666"}),
                dcc.Dropdown(id="genre-dd", options=GENRE_OPTIONS,
                             value=DEFAULT_GENRE, clearable=False),
            ]),
        ]),

        # KPI row
        html.Div(style={"display": "flex", "gap": "16px", "margin": "8px 0 20px"},
                 children=[
            kpi_card("kpi-genres", "hidden-gem genres"),
            kpi_card("kpi-sale", "of selected genre's gems on sale"),
            kpi_card("kpi-country", "top country by wishlists/player"),
        ]),

        # Chart grid: Q1 | Q2
        html.Div(style={"display": "grid", "gridTemplateColumns": "1fr 1fr",
                        "gap": "16px"}, children=[
            html.Div(style=CARD, children=[dcc.Graph(id="q1-graph")]),
            html.Div(style=CARD, children=[dcc.Graph(id="q2-graph")]),
            # Q3 | Q4
            html.Div(style=CARD, children=[dcc.Graph(id="q3-graph")]),
            html.Div(style=CARD, children=[
                dcc.Graph(id="q4-graph"),
                html.Div(style={"display": "flex", "alignItems": "center",
                                "gap": "10px", "marginTop": "6px"}, children=[
                    html.Button("Clear country", id="clear-country", n_clicks=0,
                                style={"fontSize": "12px", "cursor": "pointer"}),
                    html.Span(id="country-label",
                              style={"fontSize": "13px", "color": "#666"}),
                ]),
            ]),
        ]),

        # Output table, full width
        html.Div(style={**CARD, "marginTop": "16px"}, children=[
            html.H3("Top 10 campaign picks", style={"marginTop": "0"}),
            html.P("Hidden gems in the selected genre that are not already on "
                   "sale, ranked by average playtime.",
                   style={"color": "#666", "fontSize": "13px", "marginTop": "0"}),
            dash_table.DataTable(
                id="top10",
                style_cell={"fontFamily": "Arial, sans-serif", "fontSize": "14px",
                            "padding": "8px", "textAlign": "left"},
                style_header={"fontWeight": "700", "backgroundColor": "#F0E4DA"},
                style_data_conditional=[{
                    "if": {"filter_query": "{rank} = 1"},
                    "backgroundColor": "#FBEDE3", "fontWeight": "700",
                }],
            ),
        ]),

        html.P("Country data (players, wishlists, playtime) is synthetic — see "
               "README. Steam data: steam_games_2026.csv.",
               style={"color": "#999", "fontSize": "12px", "marginTop": "16px"}),
    ],
)


# --- Interaction 1: click a Q1 bubble -> set the genre dropdown --------------
@app.callback(
    Output("genre-dd", "value"),
    Input("q1-graph", "clickData"),
    prevent_initial_call=True,
)
def genre_from_click(click):
    if not click:
        return no_update
    return click["points"][0]["customdata"][0]


# --- Interaction 2: click the Q4 map -> set country; clear button resets -----
@app.callback(
    Output("country-store", "data"),
    Input("q4-graph", "clickData"),
    Input("clear-country", "n_clicks"),
    prevent_initial_call=True,
)
def set_country(click, _clear):
    if ctx.triggered_id == "clear-country":
        return None
    if click:
        iso3 = click["points"][0]["location"]
        match = COUNTRIES.loc[COUNTRIES["iso3"] == iso3, "country_name"]
        return match.iloc[0] if len(match) else None
    return no_update


# --- Main update: everything reacts to year, genre and country ---------------
@app.callback(
    Output("q1-graph", "figure"),
    Output("q2-graph", "figure"),
    Output("q3-graph", "figure"),
    Output("q4-graph", "figure"),
    Output("top10", "columns"),
    Output("top10", "data"),
    Output("kpi-genres", "children"),
    Output("kpi-sale", "children"),
    Output("kpi-country", "children"),
    Output("country-label", "children"),
    Input("year-slider", "value"),
    Input("genre-dd", "value"),
    Input("country-store", "data"),
)
def update(year_range, genre, country):
    games, summary, estats = filter_by_year(year_range)

    # Charts
    q1 = F.fig_q1_genres(summary, genre)
    q2 = F.fig_q2_games(games, genre)
    q3 = F.fig_q3_promotion(summary, genre)
    q4 = F.fig_q4_countries(estats, genre)
    columns, data = F.top10_table(games, estats, genre, country)

    # KPI 1: number of hidden-gem genres
    n_gem_genres = int((summary["n_hidden_gems"] > 0).sum())

    # KPI 2: % of selected genre's hidden gems that are already on sale
    gems = games[(games["genre"] == genre) & (games["hidden_gem"])]
    sale_pct = f"{gems['on_sale'].mean() * 100:.0f}%" if len(gems) else "—"

    # KPI 3: top country by wishlists per player for those gems
    sel = estats[(estats["genre"] == genre) & (estats["hidden_gem"])]
    if len(sel):
        by_c = sel.groupby("country_name").apply(
            lambda d: d["wishlists"].sum() / max(d["players"].sum(), 1),
            include_groups=False,
        )
        top_country = by_c.idxmax()
    else:
        top_country = "—"

    label = f"Ranking playtime in: {country}" if country else "Ranking: global average"

    return (q1, q2, q3, q4, columns, data,
            str(n_gem_genres), sale_pct, top_country, label)


if __name__ == "__main__":
    app.run(debug=True)
