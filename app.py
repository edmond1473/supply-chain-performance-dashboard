"""
Step 4 - Interactive Supply Chain Performance dashboard.

Run:  .venv/bin/streamlit run app.py
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / "src"))
from metrics import (COST_LABELS, DEFAULT_COST_ASSUMPTIONS, cost_what_if,  # noqa: E402
                     headline_kpis, late_rate_by, margin_by_discount, profit_leak,
                     promise_what_if, shipped)

# Chart colours (validated colour-blind-safe palette)
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#c2c2c2"
MODE_ORDER = ["Same Day", "First Class", "Second Class", "Standard Class"]

st.set_page_config(page_title="Supply Chain Performance", page_icon="📦", layout="wide")


@st.cache_data
def load():
    data = ROOT / "data" / "processed"
    return pd.read_parquet(data / "orders.parquet"), pd.read_parquet(data / "order_lines.parquet")


def style(fig, height=340, pct_axis=None):
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=10, r=10, t=40, b=10),
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color="#191919"),
        title_font=dict(size=15),
        hoverlabel=dict(bgcolor="white"), bargap=0.35, bargroupgap=0.06,
    )
    fig.update_xaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title_font_color="#666666")
    fig.update_yaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title_font_color="#666666")
    # Legend goes between title and plot: below the plot it covers the axis labels when they rotate.
    if len(fig.data) > 1:
        fig.update_layout(margin_t=75, title=dict(y=1, yref="container", yanchor="top", pad_t=12),
                          legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", title=None))
    # Extra headroom above 100% so "outside" value labels (e.g. "100%") are never clipped.
    # Sideways, that needs a fixed pixel margin: a % headroom shrinks with the chart, the label doesn't.
    if pct_axis == "x":
        fig.update_layout(margin_r=45)
        fig.update_xaxes(tickformat=".0%", range=[0, 1.15], tickvals=[0, .25, .5, .75, 1])
    if pct_axis == "y":
        fig.update_yaxes(tickformat=".0%", range=[0, 1.12], tickvals=[0, .25, .5, .75, 1])
    fig.update_traces(cliponaxis=False, selector=dict(type="bar"))
    return fig


def kpi_row(cards):
    """Row of KPI cards that wraps on narrow screens instead of cutting numbers off ("65,…").
    Each card is (label, value) or (label, value, delta); a falling delta is shown as good."""
    row = st.container(horizontal=True, gap="medium")
    for card in cards:
        row.metric(*card, delta_color="inverse", width="content")


orders_all, lines_all = load()

# ---------------- Sidebar filters ----------------
st.sidebar.header("Filters")
months = sorted(orders_all["order_month"].dt.date.unique())
start, end = st.sidebar.select_slider("Order month", options=months, value=(months[0], months[-1]),
                                      format_func=lambda d: d.strftime("%b %Y"))
markets = st.sidebar.multiselect("Market", sorted(orders_all["market"].unique()))
modes = st.sidebar.multiselect("Shipping mode", MODE_ORDER)
segments = st.sidebar.multiselect("Customer segment", sorted(orders_all["customer_segment"].unique()))
st.sidebar.caption("Empty filter = all values.")


def apply_filters(df):
    m = df["order_month"].dt.date.between(start, end)
    if markets:
        m &= df["market"].isin(markets)
    if modes:
        m &= df["shipping_mode"].isin(modes)
    if segments:
        m &= df["customer_segment"].isin(segments)
    return df[m]


orders, lines = apply_filters(orders_all), apply_filters(lines_all)
if orders.empty:
    st.warning("No orders match these filters.")
    st.stop()

# ---------------- Header + KPI cards ----------------
st.title("📦 Supply Chain Performance Dashboard")
st.caption("DataCo Global · 180k order lines · 65k orders · Jan 2015 – Jan 2018 · "
           "Question: are we delivering on time, where does it break, and what should we fix first?")

k = headline_kpis(orders, lines)
kpi_row([
    ("Orders", f"{k['orders']:,}"),
    ("On-time delivery", f"{k['on_time_rate']:.1%}"),
    ("Late delivery", f"{k['late_rate']:.1%}"),
    ("Avg delay (late orders)", f"{k['avg_delay_when_late']:.1f} days"),
    ("Sales", f"${k['sales'] / 1e6:,.1f}M"),
    ("Profit margin", f"{k['margin']:.1%}"),
])

tab1, tab2, tab3, tab4 = st.tabs(["🚚 Delivery performance", "🧪 What-if: realistic promises",
                                  "💰 Profitability", "📝 Findings & recommendations"])

# ---------------- Tab 1: delivery ----------------
with tab1:
    left, right = st.columns(2)

    by_mode = late_rate_by(orders, "shipping_mode")
    by_mode["shipping_mode"] = pd.Categorical(by_mode["shipping_mode"], MODE_ORDER, ordered=True)
    by_mode = by_mode.sort_values("shipping_mode")

    fig = px.bar(by_mode, x="late_rate", y="shipping_mode", orientation="h", text="late_rate",
                 title="Late-delivery rate by shipping mode",
                 custom_data=["orders"], labels={"late_rate": "Late rate", "shipping_mode": ""})
    fig.update_traces(marker_color=BLUE, texttemplate="%{text:.0%}", textposition="outside",
                      hovertemplate="%{y}<br>Late rate: %{x:.1%}<br>Orders: %{customdata[0]:,}<extra></extra>")
    left.plotly_chart(style(fig, pct_axis="x"), width="stretch")

    days = by_mode.melt(id_vars="shipping_mode", value_vars=["avg_days_promised", "avg_days_actual"],
                        var_name="kind", value_name="days")
    days["kind"] = days["kind"].map({"avg_days_promised": "Promised", "avg_days_actual": "Actual"})
    fig = px.bar(days, x="shipping_mode", y="days", color="kind", barmode="group",
                 title="Promised vs actual shipping days", text="days",
                 color_discrete_map={"Promised": BLUE, "Actual": ORANGE},
                 labels={"shipping_mode": "", "days": "Days", "kind": ""})
    fig.update_traces(texttemplate="%{text:.1f}", textposition="outside",
                      hovertemplate="%{x}<br>%{fullData.name}: %{y:.2f} days<extra></extra>")
    right.plotly_chart(style(fig), width="stretch")

    left, right = st.columns(2)
    trend = (shipped(orders).groupby("order_month")
             .agg(on_time=("is_late", lambda s: 1 - s.mean()), orders=("order_id", "size")).reset_index())
    fig = px.line(trend, x="order_month", y="on_time", title="On-time delivery rate by month",
                  labels={"order_month": "", "on_time": "On-time rate"}, custom_data=["orders"])
    fig.update_traces(line=dict(color=BLUE, width=2),
                      hovertemplate="%{x|%b %Y}<br>On-time: %{y:.1%}<br>Orders: %{customdata[0]:,}<extra></extra>")
    fig.update_layout(hovermode="x unified")
    left.plotly_chart(style(fig, pct_axis="y"), width="stretch")

    by_market = late_rate_by(orders, "market").sort_values("late_rate")
    fig = px.bar(by_market, x="late_rate", y="market", orientation="h", text="late_rate",
                 title="Late rate by market", labels={"late_rate": "Late rate", "market": ""},
                 custom_data=["orders"])
    fig.update_traces(marker_color=BLUE, texttemplate="%{text:.1%}", textposition="outside",
                      hovertemplate="%{y}<br>Late rate: %{x:.1%}<br>Orders: %{customdata[0]:,}<extra></extra>")
    right.plotly_chart(style(fig, pct_axis="x"), width="stretch")

    by_region = late_rate_by(orders, "region").sort_values("late_rate")
    fig = px.bar(by_region, x="late_rate", y="region", orientation="h", text="late_rate",
                 title="Late rate by region: every region is 50-60% late, so geography is not the root cause",
                 labels={"late_rate": "Late rate", "region": ""}, custom_data=["orders"])
    fig.update_traces(marker_color=BLUE, texttemplate="%{text:.1%}", textposition="outside",
                      hovertemplate="%{y}<br>Late rate: %{x:.1%}<br>Orders: %{customdata[0]:,}<extra></extra>")
    st.plotly_chart(style(fig, height=560, pct_axis="x"), width="stretch")

# ---------------- Tab 2: what-if ----------------
with tab2:
    st.markdown("**Most late orders are caused by promises the network can't keep, not by slow regions.** "
                "Change the promised days per shipping mode and see how the late rate would move "
                "with the *same* actual delivery times.")
    cols = st.columns(4)
    current = {"Same Day": 0, "First Class": 1, "Second Class": 2, "Standard Class": 4}
    suggested = {"Same Day": 0, "First Class": 2, "Second Class": 4, "Standard Class": 4}
    new_promise = {m: cols[i].number_input(f"{m} (now {current[m]}d)", 0, 7, suggested[m], key=m)
                   for i, m in enumerate(MODE_ORDER)}

    table, before, after = promise_what_if(orders, new_promise)
    kpi_row([
        ("Late rate today", f"{before:.1%}"),
        ("Late rate with new promises", f"{after:.1%}", f"{(after - before) * 100:+.1f} pts"),
        ("Orders moved to on-time", f"{int(round((before - after) * len(shipped(orders)))):,}"),
    ])

    table["shipping_mode"] = pd.Categorical(table["shipping_mode"], MODE_ORDER, ordered=True)
    table = table.sort_values("shipping_mode")
    fig = go.Figure([
        go.Bar(name="Today", x=table["shipping_mode"], y=table["late_now"], marker_color=GREY,
               text=table["late_now"], texttemplate="%{text:.0%}", textposition="outside",
               hovertemplate="%{x}<br>Today: %{y:.1%}<extra></extra>"),
        go.Bar(name="With new promises", x=table["shipping_mode"], y=table["late_new"], marker_color=BLUE,
               text=table["late_new"], texttemplate="%{text:.0%}", textposition="outside",
               hovertemplate="%{x}<br>New: %{y:.1%}<extra></extra>"),
    ])
    fig.update_layout(title="Late rate by shipping mode: today vs new promises", barmode="group")
    st.plotly_chart(style(fig, pct_axis="y"), width="stretch")
    st.caption("Trade-off: a longer promise is less attractive to customers, so the next step is to price "
               "premium modes on reliability, or work with carriers to actually hit the shorter window.")

    # ---- What does lateness cost? ----
    st.subheader("💸 What does late delivery cost per year?")
    st.caption("The dataset has no cost data, and it shows no measurable drop in repeat purchases after a late "
               "order (it appears simulated). So this estimate uses **assumptions you can change below**. "
               "Read it as an order of magnitude, not an exact figure.")
    d = DEFAULT_COST_ASSUMPTIONS
    with st.expander("Assumptions (adjust to test sensitivity)"):
        x1, x2, x3 = st.columns(3)
        a = {
            "contact_rate": x1.slider("Late orders that contact customer service", 0, 60,
                                      int(d["contact_rate"] * 100), format="%d%%") / 100,
            "cost_per_contact": x1.slider("Cost per contact", 1, 20, int(d["cost_per_contact"]), format="$%d"),
            "comp_rate": x2.slider("Late orders given a voucher / refund", 0, 50,
                                   int(d["comp_rate"] * 100), format="%d%%") / 100,
            "comp_pct": x2.slider("Voucher size (% of order value)", 0, 30,
                                  int(d["comp_pct"] * 100), format="%d%%") / 100,
            "churn_uplift": x3.slider("Customers lost because of a late order", 0, 10,
                                      int(d["churn_uplift"] * 100), format="%d%%") / 100,
            "lost_future_orders": x3.slider("Future orders lost per lost customer", 0.0, 6.0,
                                            d["lost_future_orders"], step=0.5),
        }
    cost_now, cost_new = cost_what_if(orders, new_promise, a)
    total_now, total_new = sum(cost_now.values()), sum(cost_new.values())
    kpi_row([
        ("Cost of late delivery today", f"${total_now / 1e3:,.0f}K / year"),
        ("With new promises", f"${total_new / 1e3:,.0f}K / year"),
        ("Annual saving", f"${(total_now - total_new) / 1e3:,.0f}K / year"),
    ])

    comp = pd.DataFrame({"component": [COST_LABELS[c] for c in cost_now],
                         "Today": list(cost_now.values()), "With new promises": list(cost_new.values())})
    fig = go.Figure([
        go.Bar(name=col, y=comp["component"], x=comp[col], orientation="h", marker_color=color,
               text=comp[col], texttemplate="$%{text:,.0f}", textposition="outside", cliponaxis=False,
               hovertemplate="%{y}<br>" + col + ": $%{x:,.0f} / year<extra></extra>")
        for col, color in [("With new promises", BLUE), ("Today", GREY)]
    ])
    fig.update_layout(title="Annual cost by component", barmode="group",
                      legend=dict(traceorder="reversed"))
    fig.update_xaxes(tickprefix="$", range=[0, comp["Today"].max() * 1.25])
    st.plotly_chart(style(fig, height=320).update_layout(margin_r=45), width="stretch")

# ---------------- Tab 3: profit ----------------
with tab3:
    p = profit_leak(lines)
    kpi_row([
        ("Order lines sold at a loss", f"{p['loss_line_share']:.1%}"),
        ("Money lost on those lines", f"${-p['loss_amount'] / 1e6:,.2f}M"),
        ("Share of gross profit wiped out", f"{p['share_of_profit_wiped']:.0%}"),
    ])

    left, right = st.columns(2)
    disc = margin_by_discount(lines)
    fig = px.bar(disc, x="discount_band", y="margin", text="margin", title="Profit margin by discount level",
                 labels={"discount_band": "Discount", "margin": "Margin"}, custom_data=["lines"])
    fig.update_traces(marker_color=BLUE, texttemplate="%{text:.1%}", textposition="outside",
                      hovertemplate="Discount %{x}<br>Margin: %{y:.1%}<br>Lines: %{customdata[0]:,}<extra></extra>")
    fig.update_yaxes(tickformat=".0%", range=[0, disc["margin"].max() * 1.25])
    left.plotly_chart(style(fig), width="stretch")

    cat = (lines[~lines["is_cancelled"]].groupby("category")
           .agg(sales=("sales", "sum"), profit=("profit", "sum")).nlargest(10, "sales").reset_index())
    cat["margin"] = cat["profit"] / cat["sales"]
    cat = cat.sort_values("sales")
    fig = px.bar(cat, x="sales", y="category", orientation="h", title="Top 10 categories by sales",
                 labels={"sales": "Sales ($)", "category": ""}, custom_data=["margin", "profit"])
    fig.update_traces(marker_color=BLUE, hovertemplate="%{y}<br>Sales: $%{x:,.0f}<br>"
                      "Profit: $%{customdata[1]:,.0f}<br>Margin: %{customdata[0]:.1%}<extra></extra>")
    right.plotly_chart(style(fig, height=380), width="stretch")

# ---------------- Tab 4: findings ----------------
with tab4:
    st.info("Findings below are for the **full dataset** and do not change with the sidebar filters.")
    st.markdown("""
#### 1. Fewer than half of orders arrive on time (42.7% on-time, 57.3% late)
Late orders arrive **1.6 days late** on average. This is the single biggest service problem.

#### 2. The premium shipping modes are the *least* reliable
- **First Class:** promised 1 day, always takes 2 → **100% late**
- **Second Class:** promised 2 days, takes ~4 → **80% late**
- **Standard Class (cheapest):** promised 4 days, takes ~4 → only **40% late**

Customers paying the most get the worst service, which puts the highest-value customers at risk.

#### 3. It's not a regional problem
Late rate ranges only from **52.6% to 60.0%** across all 23 regions and is flat over 3 years.
Spending money on "fixing" a specific region or carrier lane would not move the number.

#### 4. Setting realistic promises cuts the late rate from 57.3% to 34.3%
Changing First Class to 2 days and Second Class to 4 days (matching what the network actually
delivers) moves **~14,500 orders** from late to on-time with zero extra operating cost.

#### 5. Late delivery costs an estimated ~\\$122K a year (~9.5% of profit)
Base-case assumptions: customer-service contacts, vouchers/refunds and lost repeat business.
Realistic promises would save **~\\$49K a year** (range \\$22K–\\$91K across low and high scenarios).
The data shows no repeat-purchase drop after late orders (it appears simulated), so churn is an assumption.

#### 6. Discounts and loss-making lines leak profit
**18.7%** of order lines are sold at a loss, wiping out **49%** of gross profit ($3.7M).
Margin falls steadily from **11.7%** (0–5% discount) to **9.3%** (20–25% discount).

---
#### Recommendations
1. **Re-set delivery promises** for First and Second Class to match actual lead times (quick win, ~\\$49K a year).
2. **Then** negotiate carrier SLAs to bring premium modes back to their original promise, and charge
   for premium shipping only when it's actually faster.
3. **Track on-time delivery by shipping mode weekly** (this dashboard) rather than by region.
4. **Cap discounts above 15%** and review products that are repeatedly sold at a loss.
""")

with st.expander("View filtered order data"):
    st.dataframe(orders.head(1000), width="stretch")
    st.download_button("Download filtered orders (CSV)", orders.to_csv(index=False), "orders_filtered.csv")
