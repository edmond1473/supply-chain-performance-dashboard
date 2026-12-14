"""
Step 2 - KPI definitions shared by the analysis script and the dashboard.

Keeping the formulas in one place means the numbers in the README and the
numbers on the dashboard can never disagree.
"""

import pandas as pd


def shipped(orders: pd.DataFrame) -> pd.DataFrame:
    """Orders that actually shipped (cancelled ones are excluded from delivery KPIs)."""
    return orders[~orders["is_cancelled"]]


def headline_kpis(orders: pd.DataFrame, lines: pd.DataFrame) -> dict:
    s = shipped(orders)
    late = s[s["is_late"]]
    return {
        "orders": len(orders),
        "on_time_rate": 1 - s["is_late"].mean(),           # OTD = delivered on or before promise
        "late_rate": s["is_late"].mean(),
        "avg_delay_when_late": late["delay_days"].mean(),  # how many days late, among late orders
        "cancel_rate": orders["is_cancelled"].mean(),
        "sales": lines["sales"].sum(),
        "profit": lines["profit"].sum(),
        "margin": lines["profit"].sum() / lines["sales"].sum(),
    }


def late_rate_by(orders: pd.DataFrame, col: str) -> pd.DataFrame:
    """Late-delivery rate and order count for each value of `col`, worst first."""
    s = shipped(orders)
    out = (
        s.groupby(col)
        .agg(orders=("order_id", "size"), late_rate=("is_late", "mean"),
             avg_days_promised=("days_scheduled", "mean"), avg_days_actual=("days_actual", "mean"))
        .sort_values("late_rate", ascending=False)
        .reset_index()
    )
    out["share_of_orders"] = out["orders"] / out["orders"].sum()
    return out


def promise_what_if(orders: pd.DataFrame, new_promise: dict[str, int]) -> pd.DataFrame:
    """Re-score every order as if each shipping mode promised `new_promise[mode]` days.

    An order is late when actual days > promised days (this matches the dataset's
    own 'Late delivery' label exactly).
    """
    s = shipped(orders).copy()
    s["new_promise"] = s["shipping_mode"].map(new_promise).fillna(s["days_scheduled"])
    s["late_new"] = s["days_actual"] > s["new_promise"]
    return (
        s.groupby("shipping_mode")
        .agg(orders=("order_id", "size"),
             promise_now=("days_scheduled", "first"), promise_new=("new_promise", "first"),
             late_now=("is_late", "mean"), late_new=("late_new", "mean"))
        .reset_index()
    ), s["is_late"].mean(), s["late_new"].mean()


def profit_leak(lines: pd.DataFrame) -> dict:
    """How much money loss-making order lines cost the business."""
    s = lines[~lines["is_cancelled"]]
    loss = s.loc[s["profit"] < 0, "profit"].sum()
    gain = s.loc[s["profit"] >= 0, "profit"].sum()
    return {
        "loss_line_share": (s["profit"] < 0).mean(),
        "loss_amount": loss,
        "gross_profit_before_losses": gain,
        "share_of_profit_wiped": -loss / gain,
    }


def margin_by_discount(lines: pd.DataFrame) -> pd.DataFrame:
    s = lines[~lines["is_cancelled"]].copy()
    bands = [-0.01, 0.05, 0.10, 0.15, 0.20, 0.30]
    labels = ["0-5%", "5-10%", "10-15%", "15-20%", "20-25%"]
    s["discount_band"] = pd.cut(s["discount_rate"], bands, labels=labels)
    out = s.groupby("discount_band", observed=True).agg(lines=("order_id", "size"),
                                                        sales=("sales", "sum"), profit=("profit", "sum"))
    out["margin"] = out["profit"] / out["sales"]
    return out.reset_index()


# ---------------------------------------------------------------------------
# Cost of late delivery
# ---------------------------------------------------------------------------
# The dataset has no cost data, and it shows no link between late delivery and
# repeat purchases (tested in analysis.py; the data appears simulated). So the
# cost model is assumption-based. Every assumption is explicit and adjustable
# in the dashboard. These are illustrative defaults, not measured facts.
DEFAULT_COST_ASSUMPTIONS = {
    "contact_rate": 0.25,       # share of late orders where the customer contacts support
    "cost_per_contact": 5.0,    # $ handling cost per support contact
    "comp_rate": 0.10,          # share of late orders that get a voucher / partial refund
    "comp_pct": 0.10,           # voucher size as % of order value
    "churn_uplift": 0.03,       # extra share of customers lost because their order was late
    "lost_future_orders": 2.0,  # future orders lost per churned customer
}

COST_LABELS = {
    "support": "Customer service contacts",
    "compensation": "Vouchers & refunds",
    "churn": "Lost repeat business",
}


def annualise_factor(orders: pd.DataFrame) -> float:
    months = (orders["order_month"].max().to_period("M") - orders["order_month"].min().to_period("M")).n + 1
    return 12 / months


def late_cost(orders: pd.DataFrame, late_mask: pd.Series, a: dict = DEFAULT_COST_ASSUMPTIONS) -> dict:
    """Annual cost of the orders flagged in `late_mask` (aligned to `orders`), split by component."""
    s = shipped(orders)
    late = s[late_mask.loc[s.index]]
    profit_per_order = s["profit"].mean()
    k = annualise_factor(orders)
    return {
        "support": len(late) * a["contact_rate"] * a["cost_per_contact"] * k,
        "compensation": late["sales"].sum() * a["comp_rate"] * a["comp_pct"] * k,
        "churn": len(late) * a["churn_uplift"] * a["lost_future_orders"] * profit_per_order * k,
    }


def cost_what_if(orders: pd.DataFrame, new_promise: dict[str, int],
                 a: dict = DEFAULT_COST_ASSUMPTIONS) -> tuple[dict, dict]:
    """Annual late-delivery cost today vs. with new promised days."""
    s = shipped(orders)
    promise = s["shipping_mode"].map(new_promise).fillna(s["days_scheduled"])
    late_new = (s["days_actual"] > promise).reindex(orders.index, fill_value=False)
    late_now = orders["is_late"]
    return late_cost(orders, late_now, a), late_cost(orders, late_new, a)
