"""Streamlit frontend. It gets all data from the FastAPI backend.

Run:  python -m streamlit run app.py
"""
import copy
import os
import time

import pandas as pd
import plotly.express as px
import plotly.io as pio
import requests
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")

LABELS = {
    "inflation": "Inflation (%)",
    "food_inflation": "Food inflation (%)",
    "gdp_growth": "GDP growth (%)",
    "unemployment": "Unemployment (%)",
    "real_rate": "Real interest rate (%)",
    "lending_rate": "Lending rate (%)",
    "price_level": "Cost index (US = 100)",
}

ORANGE, WHITE = "#ff6a1a", "#f2f2f2"
PALETTE = [ORANGE, WHITE, "#ffb347", "#8a8a93", "#ff3d00", "#ffd6b0"]
ORANGE_SCALE = ["#2a1205", "#7a2e0a", "#ff6a1a", "#ffd2a8"]
DIV_SCALE = [[0, "#5b6270"], [0.5, "#f2f2f2"], [1, "#ff6a1a"]]

st.set_page_config(page_title="Global Economy Dashboard", page_icon="🌍", layout="wide")

# ---- look and feel: near-black, orange glow, glass cards -------------------
tpl = copy.deepcopy(pio.templates["plotly_dark"])
tpl.layout.paper_bgcolor = "rgba(0,0,0,0)"
tpl.layout.plot_bgcolor = "rgba(0,0,0,0)"
tpl.layout.xaxis.gridcolor = "rgba(255,255,255,0.07)"
tpl.layout.yaxis.gridcolor = "rgba(255,255,255,0.07)"
px.defaults.template = tpl
px.defaults.color_discrete_sequence = PALETTE

st.markdown(
    """<style>
    .stApp { background: radial-gradient(900px 440px at 50% -6%, rgba(255,106,26,0.24),
             transparent 70%), #0a0a0c; }
    .hero { position: relative; overflow: hidden; text-align: center;
            border: 1px solid rgba(255,255,255,0.08); border-radius: 22px;
            background: rgba(255,255,255,0.03); padding: 34px 24px 70px; margin-bottom: 22px; }
    .hero::after { content: ""; position: absolute; left: 50%; bottom: -150px;
            width: 560px; height: 240px; transform: translateX(-50%); border-radius: 50%;
            border-top: 3px solid rgba(255,190,140,0.85);
            box-shadow: 0 -8px 60px rgba(255,106,26,0.6), inset 0 18px 50px rgba(255,106,26,0.35); }
    .hero .pill { display: inline-block; background: #ff6a1a; color: #fff; font-weight: 700;
            font-size: 0.78rem; padding: 4px 12px; border-radius: 999px; margin-bottom: 14px; }
    .hero h1 { margin: 0; font-size: 2.3rem; color: #fff; padding: 0; font-weight: 700; }
    .hero p { margin: 8px 0 0; color: #a8a8b2; font-size: 1.02rem; }
    [data-testid="stMetric"] { background: rgba(255,255,255,0.035);
            border: 1px solid rgba(255,255,255,0.08); border-top: 2px solid #ff6a1a;
            border-radius: 16px; padding: 14px 18px; }
    [data-testid="stMetric"]:hover { box-shadow: 0 0 22px rgba(255,106,26,0.35); }
    [data-testid="stMetricValue"] { color: #ffffff; font-weight: 800; }
    div[data-baseweb="tab-list"] { gap: 8px; }
    button[data-baseweb="tab"] { font-weight: 600; font-size: 0.98rem; border-radius: 999px;
            padding: 6px 16px; background: rgba(255,255,255,0.04); }
    button[data-baseweb="tab"][aria-selected="true"] { background: #ff6a1a; color: #fff;
            box-shadow: 0 0 16px rgba(255,106,26,0.5); }
    div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none; }
    .stButton > button { background: linear-gradient(180deg, #ff7a2e, #ff5a0a); color: #fff;
            border: 0; border-radius: 10px; font-weight: 700;
            box-shadow: 0 0 18px rgba(255,106,26,0.45); }
    [data-testid="stSidebar"] { background: #0f0f12; }
    </style>""",
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="hero"><span class="pill">Live data</span>'
    "<h1>Global Economy Intelligence</h1>"
    "<p>Inflation, growth, jobs and cost of living across 200+ countries. "
    "Source: World Bank.</p></div>",
    unsafe_allow_html=True,
)


def show(fig):
    st.plotly_chart(fig, use_container_width=True, theme=None)


@st.cache_data(ttl=300)
def get(path, **params):
    r = requests.get(f"{API}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def fetch_with_wait(path, **params):
    """Call backend, waiting briefly if it is still booting."""
    attempts = 20 if os.getenv("WAIT_FOR_BACKEND") == "1" else 1
    if attempts == 1:
        return get(path, **params)
    with st.spinner("Starting backend and loading economic data..."):
        for i in range(attempts):
            try:
                return get(path, **params)
            except requests.RequestException:
                if i == attempts - 1:
                    raise
                time.sleep(3)


try:
    years_list = fetch_with_wait("/api/years")
except requests.RequestException:
    st.error("Cannot reach the backend. Start it first: "
             "open a terminal in the backend folder and run "
             "`python -m uvicorn main:app --reload`.")
    st.stop()

with st.sidebar:
    st.header("Data")
    year_choice = st.selectbox("Year", ["Latest available"] + years_list, index=0)
    if st.button("Refresh data from World Bank"):
        with st.spinner("Downloading..."):
            res = requests.post(f"{API}/api/refresh", timeout=180).json()
        get.clear()
        st.success(f"Saved {res['rows_saved']} rows.")
        if res["failed"]:
            st.warning("Some indicators failed: " + "; ".join(res["failed"]))
        st.rerun()
    st.caption("Source: World Bank. The latest year differs by country and "
               "measure because countries report with a delay.")

selected_year = None if year_choice == "Latest available" else int(year_choice)
try:
    df = pd.DataFrame(get("/api/latest") if selected_year is None else get("/api/latest", year=selected_year))
except requests.RequestException as exc:
    st.error(f"Could not load data from the backend: {exc}")
    st.stop()

measures = [k for k in LABELS if k in df.columns and df[k].notna().any()]
if not measures:
    if selected_year is not None:
        st.warning(f"No data reported for {selected_year} yet. Select another year or 'Latest available' in the sidebar.")
    else:
        st.warning("The database is empty. Click 'Refresh data from World Bank' "
                   "in the sidebar (internet is needed).")
    st.stop()


def top(col, highest=True):
    d = df.dropna(subset=[col])
    row = d.loc[d[col].idxmax() if highest else d[col].idxmin()]
    return row["country"], row[col]


k1, k2, k3 = st.columns(3)
if "inflation" in measures:
    name, v = top("inflation", True)
    k1.metric(f"🔥 Highest inflation: {name}", f"{v:.1f}%")
    name, v = top("inflation", False)
    k2.metric(f"🧊 Lowest inflation: {name}", f"{v:.1f}%")
if "gdp_growth" in measures:
    name, v = top("gdp_growth", True)
    k3.metric(f"🚀 Fastest GDP growth: {name}", f"{v:.1f}%")
st.caption(
    "Latest year available for each country. The year can differ between countries."
    if selected_year is None
    else f"Showing World Bank data for {selected_year}."
)

df = df.sort_values("country").reset_index(drop=True)
names = list(df["country"])

tab_cmp, tab_rank, tab_trend, tab_conv, tab_data = st.tabs(
    ["⚖️ Compare two countries", "🗺️ Ranking and map", "📈 Trends over time",
     "💱 Cost-of-living converter", "🗂️ Data"])

# ---- Compare two countries -------------------------------------------------
with tab_cmp:
    c1, c2 = st.columns(2)
    a = c1.selectbox("Country 1", names,
                     index=names.index("India") if "India" in names else 0, key="cmp_a")
    b = c2.selectbox("Country 2", names,
                     index=names.index("United States") if "United States" in names else 1,
                     key="cmp_b")
    if a == b:
        st.info("Pick two different countries to compare.")
    else:
        sub = (df[df["country"].isin([a, b])]
               .melt(id_vars=["country"], value_vars=measures,
                     var_name="indicator", value_name="value")
               .dropna(subset=["value"]))
        sub["indicator"] = sub["indicator"].map(LABELS)
        fig = px.bar(sub, x="country", y="value", color="country",
                     facet_col="indicator", facet_col_wrap=3, text="value",
                     category_orders={"country": [a, b]},
                     color_discrete_map={a: ORANGE, b: WHITE})
        fig.update_traces(texttemplate="%{text:.1f}")
        fig.update_yaxes(matches=None, showticklabels=True, title=None)
        fig.update_xaxes(title=None, showticklabels=False)
        fig.for_each_annotation(lambda an: an.update(text=an.text.split("=")[-1]))
        fig.update_layout(height=620, legend_title_text="", margin=dict(t=40))
        show(fig)

        st.subheader("What the comparison shows")
        label_to_key = {LABELS[k]: k for k in measures}
        row_a = df.loc[df["country"] == a].iloc[0]
        row_b = df.loc[df["country"] == b].iloc[0]
        pivot = sub.pivot(index="indicator", columns="country", values="value")
        for ind_label, r in pivot.iterrows():
            if pd.notna(r.get(a)) and pd.notna(r.get(b)):
                hi = a if r[a] > r[b] else b
                yr_col = label_to_key[ind_label] + "_year"
                ya = f" ({int(row_a[yr_col])})" if yr_col in row_a and pd.notna(row_a[yr_col]) else ""
                yb = f" ({int(row_b[yr_col])})" if yr_col in row_b and pd.notna(row_b[yr_col]) else ""
                st.write(f"- **{ind_label}**: {a} {r[a]:.1f}{ya} vs {b} {r[b]:.1f}{yb}. "
                         f"{hi} is higher.")

# ---- Ranking and map -------------------------------------------------------
with tab_rank:
    c1, c2 = st.columns([2, 3])
    key = c1.selectbox("Measure", measures, format_func=LABELS.get)
    scope = c2.radio("Show", ["All countries", "Top 10", "Bottom 10"], horizontal=True)
    d = df.dropna(subset=[key]).sort_values(key, ascending=False)
    if scope == "Top 10":
        d = d.head(10)
    elif scope == "Bottom 10":
        d = d.tail(10)
    scale = DIV_SCALE if key == "real_rate" else ORANGE_SCALE

    st.subheader(f"World map: {scope.lower()}")
    year_col = f"{key}_year"
    hover_extra = {year_col: True} if year_col in d.columns else None
    fig = px.choropleth(d, locations="code", color=key, hover_name="country",
                        hover_data=hover_extra,
                        color_continuous_scale=scale,
                        labels={key: LABELS[key], year_col: "Year"})
    fig.update_geos(showframe=False, showcoastlines=False, showland=True,
                    landcolor="#17171b", showcountries=True, countrycolor="#0a0a0c",
                    bgcolor="rgba(0,0,0,0)", projection_type="natural earth")
    fig.update_layout(height=430, margin=dict(l=0, r=0, t=0, b=0))
    show(fig)
    st.caption(f"{len(d)} countries shown. Dark grey countries have no data for this measure "
               "or are not in the selection.")

    st.subheader("Ranked countries")
    if scope == "All countries":
        cols = ["country", key] + ([year_col] if year_col in d.columns else [])
        table = d[cols].reset_index(drop=True)
        if year_col in table.columns:
            table[year_col] = table[year_col].astype("Int64")
        table.insert(0, "rank", range(1, len(table) + 1))
        st.dataframe(table.rename(columns={key: LABELS[key], year_col: "Year"}),
                     hide_index=True, use_container_width=True, height=380)
    else:
        ranked = d.sort_values(key)
        fig = px.bar(ranked, x=key, y="country", orientation="h", text=key,
                     color=key, color_continuous_scale=scale,
                     labels={key: LABELS[key], "country": ""})
        fig.update_traces(texttemplate="%{text:.1f}")
        fig.update_layout(height=80 + 38 * len(ranked), coloraxis_showscale=False)
        show(fig)

# ---- Trends over time ------------------------------------------------------
with tab_trend:
    ind = st.selectbox("Measure ", measures, format_func=LABELS.get, key="trend_ind")
    series = pd.DataFrame(get(f"/api/series/{ind}"))
    if series.empty:
        st.info("No yearly data for this measure. Click 'Refresh data' in the sidebar.")
    else:
        avail = sorted(series["country"].unique())
        default = [c for c in ("India", "United States", "Brazil", "Turkey") if c in avail]
        chosen = st.multiselect("Countries", avail, default=default)
        st.subheader("How it changed year by year")
        if chosen:
            fig = px.line(series[series["country"].isin(chosen)], x="year", y="value",
                          color="country", markers=True,
                          labels={"value": LABELS[ind], "year": ""})
            fig.update_xaxes(dtick=1)
            fig.update_layout(height=420, legend_title_text="")
            show(fig)
        else:
            st.info("Select at least one country.")

        if chosen:
            st.subheader("Selected countries at a glance")
            grid = series[series["country"].isin(chosen)].pivot(
                index="country", columns="year", values="value")
            vals = grid.stack()
            fig = px.imshow(grid, text_auto=".1f", aspect="auto",
                            color_continuous_scale=ORANGE_SCALE,
                            zmin=float(vals.quantile(0.05)), zmax=float(vals.quantile(0.95)),
                            labels={"color": LABELS[ind], "x": "", "y": ""})
            fig.update_layout(height=120 + 34 * len(grid), coloraxis_showscale=False)
            show(fig)
            st.caption("Colours are capped at the 5th and 95th percentile so one extreme "
                       "country does not wash out the rest. The numbers are the real values.")

# ---- Cost-of-living converter ----------------------------------------------
with tab_conv:
    conv = df.dropna(subset=["currency"])
    cnames = list(conv["country"])
    code_of = dict(zip(conv["country"], conv["code"]))
    cur_of = dict(zip(conv["country"], conv["currency"]))
    rate_of = dict(zip(df["country"], df.get("exchange_rate", pd.Series(dtype=float))))
    a, b, c = st.columns(3)
    src = a.selectbox("From (where you live now)", cnames,
                      index=cnames.index("India") if "India" in cnames else 0)
    dst = b.selectbox("To (where you will move)", cnames,
                      index=cnames.index("Japan") if "Japan" in cnames else 1)
    r_from = rate_of.get(src)
    default_amt = float(round(1000 * r_from, -2)) if r_from and r_from == r_from else 1000.0
    amt = c.number_input(f"Monthly budget in {cur_of[src]}", min_value=0.0,
                         value=default_amt, step=100.0, key=f"amt_{src}")
    try:
        o = get("/api/convert", from_code=code_of[src], to_code=code_of[dst], amount=amt)
    except requests.RequestException as exc:
        st.error(f"The backend could not answer: {exc}")
        st.stop()
    fc, tc = o["from_currency"], o["to_currency"]
    if o["missing"]:
        st.warning("Data missing for: " + ", ".join(o["missing"]) +
                   ". Click 'Refresh data from World Bank' in the sidebar. If it is "
                   "still missing, the World Bank has no recent value for it.")
    if "exchange_amount" in o:
        when = f" ({o['rate_date']} UTC)" if o["rate_source"] == "live" else ""
        st.subheader(f"1 USD = {o['rate_from']:,.2f} {fc}  |  1 USD = {o['rate_to']:,.2f} {tc}")
        st.caption(f"Exchange rate source: {o['rate_source']}{when}.")
        m1, m2 = st.columns(2)
        m1.metric(f"Currency exchange ({fc} to {tc})", f"{o['exchange_amount']:,.0f} {tc}",
                  help="Plain currency swap at the exchange rate. It ignores price differences.")
        if "cost_equivalent_local" in o:
            m2.metric(f"Same lifestyle in {dst}", f"{o['cost_equivalent_local']:,.0f} {tc}",
                      help="Amount needed in the new country to buy the same everyday basket.")
    if "cost_equivalent_local" in o:
        text = (f"If you spend **{amt:,.0f} {fc}** per month in {src}, you need about "
                f"**{o['cost_equivalent_local']:,.0f} {tc}** per month in {dst} for the "
                f"same lifestyle. ")
        if "cost_ratio" in o:
            pct = abs(1 - o["cost_ratio"]) * 100
            word = "cheaper" if o["cost_ratio"] < 1 else "more expensive"
            text += (f"That is **{pct:.0f}% {word}** than a plain currency exchange gives "
                     f"({o['exchange_amount']:,.0f} {tc}), because everyday prices in {dst} "
                     f"are {word} than in {src} once converted.")
        st.write(text)
        with st.expander("How is this calculated?"):
            if "exchange_amount" in o:
                st.markdown(
                    f"1. **Currency exchange:** {amt:,.0f} {fc} ÷ {o['rate_from']:,.2f} "
                    f"= ${o['amount_in_usd']:,.2f}; ${o['amount_in_usd']:,.2f} × "
                    f"{o['rate_to']:,.2f} = **{o['exchange_amount']:,.0f} {tc}**")
            st.markdown(
                f"2. **Same lifestyle:** the World Bank PPP factor says how much local money "
                f"buys the same basket. {dst} needs **{o['ppp_ratio']:.4f} {tc}** for every "
                f"1 {fc} spent in {src}, so {amt:,.0f} × {o['ppp_ratio']:.4f} = "
                f"**{o['cost_equivalent_local']:,.0f} {tc}**")
    st.caption("The lifestyle figure uses World Bank PPP data (latest year, usually 2024 or "
               "2025) and ignores price rises since then. It is a rough guide for everyday "
               "spending, not for rent in a specific city.")

# ---- Data ------------------------------------------------------------------
with tab_data:
    st.dataframe(df.set_index("country"), use_container_width=True)
    st.caption("Blank cells mean the World Bank has no value for that country and measure.")
    st.download_button("Download CSV", df.to_csv(index=False).encode(),
                       "economy_data.csv", "text/csv")
