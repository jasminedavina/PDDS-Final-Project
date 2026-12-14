"""
app.py — Steam Home Page Dashboard (v4).

Answer-first: the question at the top, the 10 recommended games right below it,
and five charts as the evidence. One genre dropdown + a clickable country map
drive every chart through a single callback.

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

BLUE = figures.BLUE
GREY = figures.GREY

app = dash.Dash(__name__)
app.title = "Steam Home Page Dashboard"

CARD = {"flex": "1", "background": "white", "border": "1px solid #E6E6E6",
        "borderRadius": "10px", "padding": "14px 18px", "textAlign": "center"}
BIG = {"fontSize": "30px", "fontWeight": "700", "color": BLUE, "margin": "0"}
SMALL = {"fontSize": "13px", "color": "#6B6B6B", "margin": "2px 0 0 0"}
GRAPHCARD = {"background": "white", "border": "1px solid #E6E6E6",
             "borderRadius": "10px", "padding": "6px"}


def kpi(idv, label):
    return html.Div(style=CARD, className="card-lift", children=[
        html.P(id=idv, style=BIG, children="-"),
        html.P(label, style=SMALL)])


app.layout = html.Div(
    style={"maxWidth": "1180px", "margin": "0 auto", "padding": "18px 22px",
           "background": "#F4F6F8", "fontFamily": "Segoe UI, Arial, sans-serif"},
    children=[
        dcc.Store(id="country-store", data="All"),

        html.H1("Which 10 games should we feature in next month's top banner?",
                style={"fontSize": "24px", "color": "#2B2B2B", "margin": "0 0 4px 0"}),
        html.P("Feature well-reviewed games that keep players engaged but that few "
               "people play yet, ranked by how fast they are growing and how many "
               "people are waiting to buy them.",
               style={"color": "#6B6B6B", "margin": "0 0 14px 0", "fontSize": "14px"}),

        # Controls.
        html.Div(style={"display": "flex", "gap": "16px", "alignItems": "center",
                        "margin": "0 0 14px 0", "flexWrap": "wrap"}, children=[
            html.Div([
                html.Label("Genre", style={"fontSize": "13px", "color": "#6B6B6B",
                                           "marginRight": "8px"}),
                dcc.Dropdown(id="genre-dd",
                             options=[{"label": "All genres", "value": "All"}]
                             + [{"label": g, "value": g} for g in GENRES],
                             value="All", clearable=False,
                             style={"width": "220px", "display": "inline-block",
                                    "verticalAlign": "middle"})],
                style={"display": "flex", "alignItems": "center"}),
            html.Div(id="country-label",
                     style={"fontSize": "14px", "color": "#2B2B2B", "fontWeight": "600"}),
            html.Button("Reset to all countries", id="reset-btn", n_clicks=0,
                        className="reset-btn",
                        style={"border": "1px solid #CCC", "background": "white",
                               "borderRadius": "6px", "padding": "6px 12px",
                               "cursor": "pointer", "fontSize": "13px"}),
        ]),

        # Number cards.
        html.Div(style={"display": "flex", "gap": "14px", "margin": "0 0 16px 0"},
                 children=[kpi("kpi-trusted", "Trusted games"),
                           kpi("kpi-candidates", "Candidates"),
                           kpi("kpi-featured", "Featured")]),

        # The answer.
        html.Div(style=GRAPHCARD, className="card-lift", children=[
            dcc.Graph(id="answer-fig", config={"displaylogo": False})]),

        # Evidence: 2x2 then full-width map.
        html.Div(style={"display": "flex", "gap": "14px", "margin": "14px 0"}, children=[
            html.Div(style={**GRAPHCARD, "flex": "1"}, className="card-lift",
                     children=[dcc.Graph(id="c1", config={"displaylogo": False})]),
            html.Div(style={**GRAPHCARD, "flex": "1"}, className="card-lift",
                     children=[dcc.Graph(id="c2", config={"displaylogo": False})]),
        ]),
        html.Div(style={"display": "flex", "gap": "14px", "margin": "14px 0"}, children=[
            html.Div(style={**GRAPHCARD, "flex": "1"}, className="card-lift",
                     children=[dcc.Graph(id="c3", config={"displaylogo": False})]),
            html.Div(style={**GRAPHCARD, "flex": "1"}, className="card-lift",
                     children=[dcc.Graph(id="c4", config={"displaylogo": False})]),
        ]),
        html.Div(style=GRAPHCARD, className="card-lift", children=[
            dcc.Graph(id="c5", config={"displaylogo": False})]),
        html.P("Tip: click a country on the map to filter every chart, then use "
               "“Reset to all countries” to clear it.", className="map-hint"),

        html.P("Data as of March 2026. Review scores and game details are real "
               "(Kaggle Top Steam Games). Players, playtime, wishlists, purchases "
               "and the country split are synthetic.",
               style={"color": "#8A8A8A", "fontSize": "12px", "margin": "16px 0 0 0"}),
    ])


# --- country selection: map click or reset ----------------------------------
@app.callback(Output("country-store", "data"),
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
    Output("kpi-featured", "children"), Output("country-label", "children"),
    Output("answer-fig", "figure"), Output("c1", "figure"), Output("c2", "figure"),
    Output("c3", "figure"), Output("c4", "figure"), Output("c5", "figure"),
    Input("genre-dd", "value"), Input("country-store", "data"))
def update(genre, country):
    conn = sqlite3.connect(DB)
    try:
        frame = metrics.compute(conn, genre, country)
        n_trusted, n_candidate, n_featured = metrics.card_counts(frame)

        top = metrics.top10_table(frame)
        note = (f"Only {n_featured} games qualify for this filter."
                if n_featured < 10 else "")

        answer = figures.fig_answer(top, note=note)
        c1 = figures.fig_reviews(metrics.review_label_counts(frame), n_trusted)
        c2 = figures.fig_engagement(metrics.scatter_trusted(frame), n_candidate)
        c3 = figures.fig_growth(metrics.top_candidates_by(frame, "growth_pct"))
        c4 = figures.fig_demand(metrics.top_candidates_by(frame, "wishlist_ratio"))
        c5 = figures.fig_map(metrics.map_data(conn, list(top["game_id"])))
    finally:
        conn.close()

    label = ("All countries" if country in (None, "All")
             else f"Country: {COUNTRY_NAME.get(country, country)}")
    return (f"{n_trusted}", f"{n_candidate}", f"{n_featured}", label,
            answer, c1, c2, c3, c4, c5)


if __name__ == "__main__":
    app.run(debug=False, port=8054)
