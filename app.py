import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
BANDS = ["Night 00-04", "Morning 06-12", "Afternoon 12-17", "Evening 17-24"]
COLORS = {"Night": "#6C5CE7", "Day": "#E1A100"}

@st.cache_data
def load():
    d = pd.read_parquet("dashboard_orders.parquet")
    d["band"] = pd.cut(d.hr, [-1, 3, 11, 16, 23], labels=BANDS).astype(str)
    d["period"] = np.where(d.hr < 4, "Night", "Day")
    d["date"] = pd.to_datetime(d.date).dt.date
    return d

def summary(d, by):
    g = d.groupby(by).agg(orders=("gmv", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                          margin_per_order=("margin", "mean"), on_time_pct=("on_time", "mean"))
    g["on_time_pct"] *= 100
    repeat = d.groupby([by, "customer"]).size() >= 2
    g["repeat_pct"] = repeat.groupby(level=0).mean() * 100
    return g.round(2).reset_index()

data = load()
st.title("Zippto Night Owl: do late-night orders make money?")

f = st.sidebar
cities = f.multiselect("City", sorted(data.city.unique()), default=sorted(data.city.unique()))
bands = f.multiselect("Hour band", BANDS, default=BANDS)
last = int(data.week.max())
weeks = f.slider("Week (night delivery launched in week 9)", 1, last, (min(9, last), last))
group = f.radio("Experiment group", ["All", "control", "free_delivery"])

d = data[data.city.isin(cities) & data.band.isin(bands) & data.week.between(*weeks)]
if group != "All":
    d = d[d.grp == group]
if d.empty:
    st.warning("No orders match these filters. Widen the city, hour band or week selection.")
    st.stop()

k = st.columns(6)
k[0].metric("Orders", f"{len(d):,}")
k[1].metric("GMV", f"₹{d.gmv.sum() / 1e7:.2f} Cr")
k[2].metric("Average order value", f"₹{d.gmv.mean():.0f}")
k[3].metric("Margin per order", f"₹{d.margin.mean():.2f}")
k[4].metric("Repeat rate", f"{(d.customer.value_counts() >= 2).mean() * 100:.1f}%")
k[5].metric("On time", f"{d.on_time.mean() * 100:.1f}%")

st.subheader("Night against day")
st.dataframe(summary(d, "period"), hide_index=True)

left, right = st.columns(2)
weekly = d.groupby(["week", "period"], as_index=False).margin.mean()
left.plotly_chart(px.line(weekly, x="week", y="margin", color="period", color_discrete_map=COLORS,
                          markers=True, title="Margin per order by week (₹)"))
hourly = d.groupby(["hr", "period"], as_index=False).size()
right.plotly_chart(px.bar(hourly, x="hr", y="size", color="period", color_discrete_map=COLORS,
                          title="Orders by hour (IST)"))

st.subheader("Drill down: city, then store, then day")
st.dataframe(summary(d, "city"), hide_index=True)
city = st.selectbox("City to open", sorted(d.city.unique()))
in_city = d[d.city == city]
st.dataframe(summary(in_city, "store"), hide_index=True)
store = st.selectbox("Store to open", sorted(in_city.store.unique()))
st.dataframe(summary(in_city[in_city.store == store], "date"), hide_index=True)

st.subheader("Experiment groups")
st.dataframe(summary(d, "grp"), hide_index=True)
st.caption("Margin includes rider, packaging and night store cost, and excludes refunds. "
           "Per-user experiment tests are in the report.")
