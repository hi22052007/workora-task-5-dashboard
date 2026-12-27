from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(__file__).parent / "data"

st.set_page_config(
    page_title="Zephyrlink Fibre | Customer & Revenue Dashboard",
    page_icon="📊",
    layout="wide",
)

def inr(value):
    """Format a number using Indian comma grouping."""
    value = int(round(float(value)))
    sign = "-" if value < 0 else ""
    digits = str(abs(value))
    if len(digits) <= 3:
        return sign + digits
    last_three = digits[-3:]
    rest = digits[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return sign + ",".join(groups + [last_three])

@st.cache_data
def load_data():
    bills = pd.read_csv(DATA / "monthly_bills.csv")
    customers = pd.read_csv(
        DATA / "customers.csv",
        parse_dates=["SignupDate", "ChurnDate"],
    )
    plans = pd.read_csv(DATA / "plans.csv")
    cities = pd.read_csv(DATA / "cities.csv")

    customers = customers.merge(
        cities[["City", "Region"]],
        on="City",
        how="left",
    )
    data = (
        bills.merge(
            customers[["CustomerID", "City", "Region", "PaymentMethod", "ChurnDate"]],
            on="CustomerID",
            how="left",
        )
        .merge(
            plans[["PlanID", "PlanCategory"]],
            on="PlanID",
            how="left",
        )
    )
    data["BillMonth"] = data["BillMonth"].astype(str)
    data["LeftThisMonth"] = (
        data["ChurnDate"].dt.strftime("%Y-%m") == data["BillMonth"]
    )
    data["AmountINR"] = pd.to_numeric(data["AmountINR"], errors="coerce").fillna(0)
    return data

try:
    bills = load_data()
except Exception as exc:
    st.error("The dashboard could not load its data files.")
    st.exception(exc)
    st.stop()

months = sorted(bills["BillMonth"].dropna().unique().tolist())
if not months:
    st.error("No billing months were found in monthly_bills.csv.")
    st.stop()

def month_label(value):
    return pd.to_datetime(value + "-01").strftime("%b %Y")

st.title("Zephyrlink Fibre: customers and revenue")
st.caption("Made-up practice data · Workora Data Analytics, Task 5")

st.subheader("Filters")
f1, f2, f3 = st.columns([2, 1, 1])
start, end = f1.select_slider(
    "Date range",
    options=months,
    value=(months[0], months[-1]),
    format_func=month_label,
)
all_regions = sorted(bills["Region"].dropna().unique().tolist())
all_categories = ["Basic", "Standard", "Premium", "Ultra"]
regions = f2.multiselect("Region", all_regions, placeholder="All regions")
categories = f3.multiselect("Plan category", all_categories, placeholder="All categories")

view = bills[(bills["BillMonth"] >= start) & (bills["BillMonth"] <= end)].copy()
if regions:
    view = view[view["Region"].isin(regions)]
if categories:
    view = view[view["PlanCategory"].isin(categories)]

if view.empty:
    st.warning("No bills match these filters. Clear a filter or widen the date range.")
    st.stop()

# KPI calculations
total_revenue = view["AmountINR"].sum()
active_users = view.loc[view["BillMonth"] == end, "CustomerID"].nunique()
billed_customers = view["CustomerID"].nunique()
churned_customers = view.loc[view["LeftThisMonth"], "CustomerID"].nunique()
churn_rate = (churned_customers / billed_customers * 100) if billed_customers else 0
average_ticket = total_revenue / len(view) if len(view) else 0

st.subheader("KPI summary")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total revenue", f"₹{inr(total_revenue)}")
k2.metric(f"Active users ({month_label(end)})", inr(active_users))
k3.metric("Churn %", f"{churn_rate:.1f}%")
k4.metric("Avg ticket size", f"₹{average_ticket:,.0f}")

st.caption(
    "Churn % = customers who left during the selected months ÷ customers billed "
    "during those months. Average ticket size = revenue ÷ number of bills. "
    "All figures use the supplied practice dataset."
)

# Chart 1: revenue trend
st.subheader("Revenue by month (₹)")
monthly = (
    view.groupby("BillMonth", as_index=False)["AmountINR"]
    .sum()
    .sort_values("BillMonth")
)
monthly["Month"] = pd.to_datetime(monthly["BillMonth"] + "-01")
fig_month = px.line(
    monthly,
    x="Month",
    y="AmountINR",
    markers=True,
    labels={"Month": "Month", "AmountINR": "Revenue (₹)"},
)
fig_month.update_layout(yaxis_tickformat=",.0f", margin=dict(l=10, r=10, t=20, b=10))
fig_month.update_yaxes(rangemode="tozero")
st.plotly_chart(fig_month, use_container_width=True)

# Chart 2: revenue by region
left, right = st.columns(2)
with left:
    st.subheader("Revenue by region (₹)")
    region_data = (
        view.groupby("Region", as_index=False)["AmountINR"]
        .sum()
        .sort_values("AmountINR", ascending=False)
    )
    fig_region = px.bar(
        region_data,
        x="Region",
        y="AmountINR",
        color="Region",
        labels={"AmountINR": "Revenue (₹)", "Region": "Region"},
    )
    fig_region.update_layout(showlegend=False, yaxis_tickformat=",.0f", margin=dict(l=5, r=5, t=20, b=5))
    fig_region.update_yaxes(rangemode="tozero")
    st.plotly_chart(fig_region, use_container_width=True)

# Chart 3: churn by plan category
with right:
    st.subheader("Churn by plan category (%)")
    category_data = (
        view.groupby("PlanCategory")
        .agg(
            billed_customers=("CustomerID", "nunique"),
            churned_customers=("LeftThisMonth", lambda s: view.loc[s.index].loc[s, "CustomerID"].nunique()),
        )
        .reset_index()
    )
    category_data["ChurnRate"] = (
        category_data["churned_customers"]
        / category_data["billed_customers"].replace(0, pd.NA)
        * 100
    ).fillna(0)
    fig_churn = px.bar(
        category_data,
        x="PlanCategory",
        y="ChurnRate",
        color="PlanCategory",
        labels={"PlanCategory": "Plan category", "ChurnRate": "Churn (%)"},
    )
    fig_churn.update_layout(showlegend=False, yaxis_ticksuffix="%", margin=dict(l=5, r=5, t=20, b=5))
    fig_churn.update_yaxes(rangemode="tozero")
    st.plotly_chart(fig_churn, use_container_width=True)

# Chart 4: top cities
st.subheader("Top 10 cities by revenue (₹)")
city_data = (
    view.groupby("City", as_index=False)["AmountINR"]
    .sum()
    .sort_values("AmountINR", ascending=False)
    .head(10)
    .sort_values("AmountINR", ascending=True)
)
fig_city = px.bar(
    city_data,
    x="AmountINR",
    y="City",
    orientation="h",
    labels={"AmountINR": "Revenue (₹)", "City": "City"},
)
fig_city.update_layout(xaxis_tickformat=",.0f", margin=dict(l=10, r=10, t=20, b=10))
fig_city.update_xaxes(rangemode="tozero")
st.plotly_chart(fig_city, use_container_width=True)

st.divider()
st.caption(
    "Note: Zephyrlink Fibre is a fictional practice case. The dataset is synthetic "
    "and is intended for learning and dashboard demonstration."
)
