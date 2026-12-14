"""
Step 1 - Clean the raw DataCo dataset and save analysis-ready files.

Input : archive/DataCoSupplyChainDataset.csv   (180,519 order lines, 53 columns)
Output: data/processed/order_lines.parquet     (one row per product line, used by the dashboard)
        data/processed/orders.parquet          (one row per order, used for delivery KPIs)
        data/processed/orders_for_powerbi.xlsx (same order table, for Excel / Power BI)

Run:  .venv/bin/python src/prepare_data.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "archive" / "DataCoSupplyChainDataset.csv"
OUT = ROOT / "data" / "processed"

# Only keep the columns we need. Customer names, emails, streets and passwords
# are personal data and add nothing to the analysis, so they are dropped.
COLUMNS = {
    "Order Id": "order_id",
    "Order Customer Id": "customer_id",  # anonymous number, not personal data
    "order date (DateOrders)": "order_date",
    "shipping date (DateOrders)": "ship_date",
    "Days for shipment (scheduled)": "days_scheduled",
    "Days for shipping (real)": "days_actual",
    "Delivery Status": "delivery_status",
    "Shipping Mode": "shipping_mode",
    "Market": "market",
    "Order Region": "region",
    "Order Country": "country",
    "Customer Segment": "customer_segment",
    "Category Name": "category",
    "Department Name": "department",
    "Product Name": "product",
    "Order Item Quantity": "quantity",
    "Order Item Discount Rate": "discount_rate",
    "Sales": "sales",
    "Order Profit Per Order": "profit",
}


def load_raw() -> pd.DataFrame:
    # The file is not UTF-8 (it contains accented city names), so latin1 is required.
    df = pd.read_csv(RAW, encoding="latin1", usecols=list(COLUMNS))
    return df.rename(columns=COLUMNS)


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["order_date"] = pd.to_datetime(df["order_date"], format="%m/%d/%Y %H:%M")
    df["ship_date"] = pd.to_datetime(df["ship_date"], format="%m/%d/%Y %H:%M")
    df["region"] = df["region"].str.replace(r"\s+", " ", regex=True).str.strip()  # "South of  USA" -> "South of USA"
    df["product"] = df["product"].str.strip()

    # Cancelled shipments never left the warehouse, so they cannot be "late" or "on time".
    df["is_cancelled"] = df["delivery_status"].eq("Shipping canceled")
    df["is_late"] = df["delivery_status"].eq("Late delivery")
    df["delay_days"] = df["days_actual"] - df["days_scheduled"]  # > 0 means late
    df["order_month"] = df["order_date"].dt.to_period("M").dt.to_timestamp()
    return df


def to_orders(lines: pd.DataFrame) -> pd.DataFrame:
    """Collapse product lines into one row per order.

    Delivery status and shipping mode are identical for every line of an order
    (checked: 0 conflicts), so we take the first value; money columns are summed.
    """
    first = [
        "customer_id", "order_date", "order_month", "days_scheduled", "days_actual", "delay_days",
        "delivery_status", "is_late", "is_cancelled", "shipping_mode",
        "market", "region", "country", "customer_segment",
    ]
    agg = {c: "first" for c in first}
    agg.update({"sales": "sum", "profit": "sum", "quantity": "sum"})
    orders = lines.groupby("order_id", as_index=False).agg(agg)
    orders["n_lines"] = lines.groupby("order_id").size().values
    return orders


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = clean(load_raw())
    orders = to_orders(lines)

    lines.to_parquet(OUT / "order_lines.parquet", index=False)
    orders.to_parquet(OUT / "orders.parquet", index=False)
    orders.to_excel(OUT / "orders_for_powerbi.xlsx", index=False)

    print(f"Order lines : {len(lines):,}")
    print(f"Orders      : {len(orders):,}  (cancelled: {orders['is_cancelled'].sum():,})")
    print(f"Date range  : {lines['order_date'].min():%Y-%m-%d} -> {lines['order_date'].max():%Y-%m-%d}")
    print(f"Saved to    : {OUT}")


if __name__ == "__main__":
    main()
