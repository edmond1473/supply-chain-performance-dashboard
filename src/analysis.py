"""
Step 3 - Print the key findings with real numbers (these feed the README).

Run:  .venv/bin/python src/analysis.py
"""

from pathlib import Path

import pandas as pd

from metrics import (COST_LABELS, DEFAULT_COST_ASSUMPTIONS, annualise_factor, cost_what_if,
                     headline_kpis, late_rate_by, margin_by_discount, profit_leak,
                     promise_what_if, shipped)

DATA = Path(__file__).resolve().parent.parent / "data" / "processed"
pd.set_option("display.width", 160)
pd.set_option("display.float_format", lambda x: f"{x:,.3f}")


def main() -> None:
    orders = pd.read_parquet(DATA / "orders.parquet")
    lines = pd.read_parquet(DATA / "order_lines.parquet")

    # Sanity check: our "late" rule (actual > promised) must match the dataset's label.
    s = shipped(orders)
    assert ((s["delay_days"] > 0) == s["is_late"]).all(), "late definition mismatch"

    k = headline_kpis(orders, lines)
    print("== Headline KPIs ==")
    print(f"Orders: {k['orders']:,} | On-time: {k['on_time_rate']:.1%} | Late: {k['late_rate']:.1%} "
          f"| Avg delay when late: {k['avg_delay_when_late']:.2f} days | Cancelled: {k['cancel_rate']:.1%}")
    print(f"Sales: ${k['sales']:,.0f} | Profit: ${k['profit']:,.0f} | Margin: {k['margin']:.1%}\n")

    print("== Finding 1: Late rate by shipping mode ==")
    print(late_rate_by(orders, "shipping_mode").to_string(index=False), "\n")

    print("== Finding 2: Late rate by market / region (spread is small) ==")
    print(late_rate_by(orders, "market").to_string(index=False))
    r = late_rate_by(orders, "region")
    print(f"Regions: best {r['late_rate'].min():.1%} -> worst {r['late_rate'].max():.1%}\n")

    print("== Finding 3: What if promises matched reality? ==")
    table, before, after = promise_what_if(orders, {"First Class": 2, "Second Class": 4})
    print(table.to_string(index=False))
    print(f"Overall late rate: {before:.1%} -> {after:.1%}\n")

    print("== Finding 4: Profit leakage ==")
    p = profit_leak(lines)
    print(f"{p['loss_line_share']:.1%} of order lines lose money, total loss ${-p['loss_amount']:,.0f} "
          f"= {p['share_of_profit_wiped']:.0%} of gross profit wiped out")
    print(margin_by_discount(lines).to_string(index=False), "\n")

    print("== Finding 5: Does a late delivery make customers stop buying? ==")
    print(repeat_purchase_test(orders).to_string(), "\n")

    print("== Finding 6: Annual cost of late delivery (assumption-based) ==")
    promise = {"First Class": 2, "Second Class": 4}
    annual_profit = k["profit"] * annualise_factor(orders)
    for name, a in COST_SCENARIOS.items():
        now, new = cost_what_if(orders, promise, a)
        print(f"{name:<5} cost today ${sum(now.values()):>9,.0f}/yr ({sum(now.values()) / annual_profit:.1%} of profit)"
              f" -> with realistic promises ${sum(new.values()):>9,.0f}/yr | saving ${sum(now.values()) - sum(new.values()):,.0f}/yr")
    now, _ = cost_what_if(orders, promise)
    print("Base-case breakdown:", {COST_LABELS[c]: f"${v:,.0f}" for c, v in now.items()})


# Low / base / high assumptions, to show how sensitive the cost estimate is.
COST_SCENARIOS = {
    "Low": dict(DEFAULT_COST_ASSUMPTIONS, contact_rate=0.15, comp_rate=0.05, churn_uplift=0.01),
    "Base": DEFAULT_COST_ASSUMPTIONS,
    "High": dict(DEFAULT_COST_ASSUMPTIONS, contact_rate=0.40, comp_rate=0.20, churn_uplift=0.05),
}


def repeat_purchase_test(orders: pd.DataFrame, window_days: int = 180) -> pd.DataFrame:
    """Compare repeat-purchase rates after a late vs. an on-time first order.

    Only first orders placed at least `window_days` before the end of the data are used,
    so every customer had the same amount of time to come back.
    """
    o = orders.sort_values("order_date").copy()
    o["next_order"] = o.groupby("customer_id")["order_date"].shift(-1)
    o["nth"] = o.groupby("customer_id").cumcount()
    cutoff = o["order_date"].max() - pd.Timedelta(days=window_days)
    first = o[(o["nth"] == 0) & (o["order_date"] < cutoff) & ~o["is_cancelled"]].copy()
    first["came_back"] = (first["next_order"] - first["order_date"]).dt.days <= window_days
    out = first.groupby("is_late").agg(customers=("customer_id", "size"), repeat_rate=("came_back", "mean"))
    out.index = out.index.map({False: "First order on time", True: "First order late"})
    return out


if __name__ == "__main__":
    main()
