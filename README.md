# 📦 Supply Chain Performance Dashboard

**Why are 57% of orders delivered late, and what should we fix first?**

An end-to-end analysis of **180,519 order lines (65,752 orders, 2015–2018)** from the DataCo global
supply chain dataset. I cleaned the data, defined the delivery and profit KPIs, found the root cause of late
deliveries, quantified a fix with a what-if model, and built an interactive dashboard for tracking it.

**Tools:** Python (pandas) · Streamlit · Plotly · Excel / Power BI export

![Late-delivery rate by shipping mode](assets/late_by_mode.png)

---

## Business questions

1. Are we delivering on time? (On-Time Delivery rate, average delay)
2. Where does it break: by shipping mode, region, market, or product category?
3. What is the most cost-effective fix, and how much would it help?
4. Where are we losing profit?

## Key findings

| # | Finding | Evidence |
|---|---------|----------|
| 1 | **Only 42.7% of orders arrive on time.** Late orders are 1.6 days late on average. | 36,048 of 62,897 shipped orders were late |
| 2 | **The premium shipping modes are the least reliable.** | First Class is promised 1 day but always takes 2 (**100% late**). Second Class is promised 2 days but takes ~4 (**80% late**). Standard Class is only **40% late**. |
| 3 | **It is not a regional problem.** | Late rate is between 52.6% and 60.0% in every one of 23 regions, and flat across 3 years |
| 4 | **Realistic promises would cut the late rate from 57.3% to 34.3%.** | Changing First Class to 2 days and Second Class to 4 days moves ~14,500 orders to on-time, with no extra operating cost |
| 5 | **Late delivery costs an estimated ~$122K a year (~9.5% of annual profit); realistic promises would save ~$49K a year.** | Assumption-based model (support contacts, vouchers, lost repeat business); range $22K–$91K saved per year across low and high scenarios. See [cost model](#cost-of-late-delivery) |
| 6 | **Loss-making order lines wipe out 49% of gross profit.** | 18.7% of lines are sold at a loss ($3.7M). Margin falls from 11.7% at a 0–5% discount to 9.3% at a 20–25% discount |

![What-if analysis](assets/what_if.png)

## Cost of late delivery

Late rates only matter to a business once they are turned into money. The dataset has no cost data, so I
built a simple, transparent model. Each late order can trigger:

| Cost driver | Base-case assumption |
|---|---|
| Customer service contact | 25% of late orders × $5 per contact |
| Voucher / partial refund | 10% of late orders × 10% of order value |
| Lost repeat business | 3% of late-order customers don't return × 2 lost future orders × avg profit per order ($60) |

| Scenario | Annual cost today | With realistic promises | Annual saving |
|---|---|---|---|
| Low | $56K (4.3% of profit) | $33K | **$22K** |
| **Base** | **$122K (9.5% of profit)** | **$73K** | **$49K** |
| High | $225K (17.5% of profit) | $134K | **$91K** |

![Cost of late delivery](assets/cost_of_late.png)

**Why the churn effect is an assumption and not measured:** I tested whether customers whose first order
arrived late were less likely to come back within 180 days. They were not: 56.6% came back vs. 55.3% after an
on-time first order, across 11,755 customers. Real-world customers do react to late deliveries, so this is a
sign that the dataset is simulated. The assumptions are therefore adjustable with sliders on the dashboard.

## Recommendations

1. **Quick win:** reset First Class and Second Class delivery promises to match actual lead times. Estimated saving: ~$49K a year (range $22K–$91K).
2. **Medium term:** renegotiate carrier SLAs so that premium modes are actually faster, and charge a premium only when they are.
3. **Monitor** on-time delivery by **shipping mode** each week, not only by region.
4. **Cap discounts above 15%** and review products that are repeatedly sold at a loss.

## Dashboard

![Dashboard: delivery performance tab](assets/dashboard_delivery.jpg)

The Streamlit app has four tabs:

- **Delivery performance:** KPI cards, late rate by shipping mode, promised vs. actual days, monthly trend, and late rate by region
- **What-if:** change the promised days for each shipping mode and see the new late rate and **annual cost** update instantly. The cost assumptions can be adjusted with sliders
- **Profitability:** loss-making lines, margin by discount level, and top categories
- **Findings & recommendations**

All four tabs can be filtered by month range, market, shipping mode, and customer segment.

![Dashboard: what-if tab](assets/dashboard_what_if.jpg)

## How to run

You need [Python](https://www.python.org/downloads/) 3.12 or newer. The data is already in this repo, so there is
nothing else to download.

**1. Get the code** (or click **Code → Download ZIP** on GitHub, unzip it, and open a terminal in that folder)

```bash
git clone https://github.com/edmond1473/supply-chain-performance-dashboard.git
cd supply-chain-performance-dashboard
```

**2. Install and start**

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Windows (Command Prompt):

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The dashboard opens at http://localhost:8501. If Streamlit asks for an email the first time, just press Enter.
Press `Ctrl+C` in the terminal to stop it.

### Optional: rebuild the data from the raw file

Only needed if you want to re-run the cleaning step. Download "DataCo Smart Supply Chain for Big Data Analysis"
from Kaggle, put `DataCoSupplyChainDataset.csv` in `./archive/`, then:

```bash
python src/prepare_data.py     # clean the data: raw CSV -> data/processed/
```

To print all KPIs and findings in the terminal (works without the raw file):

```bash
python src/analysis.py
```

## Project structure

```
├── app.py                 # Streamlit dashboard
├── src/
│   ├── prepare_data.py    # cleaning: encoding, dates, drop personal data, order-level table
│   ├── metrics.py         # KPI definitions (single source of truth)
│   └── analysis.py        # prints the findings above, with a sanity check on the "late" definition
├── data/processed/        # cleaned parquet files (+ Excel export for Power BI)
└── assets/                # chart images and dashboard screenshots
```

## Method notes

- **Unit of analysis:** delivery KPIs are calculated per **order** (65,752), not per product line (180,519), so that orders with many lines are not counted several times. Shipping mode and delivery status are identical across all lines of an order (verified).
- **Late definition:** an order is late when actual days are greater than promised days. This matches the dataset's own `Late delivery` label for 100% of orders (checked in `analysis.py`).
- **Cancelled shipments** (4.3%) are excluded from on-time metrics because they never shipped.
- **Privacy:** customer names, emails, and street addresses are dropped during cleaning.
- **Limitation:** actual shipping days are spread very evenly (e.g., Standard Class is 2–6 days in almost equal shares), which suggests the dataset is partly simulated. The method transfers to real data, but the exact numbers should be read as illustrative.
