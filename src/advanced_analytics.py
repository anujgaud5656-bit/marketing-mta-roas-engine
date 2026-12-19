import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import create_engine

load_dotenv()

# ==========================================
# 1. CONNECT TO MYSQL WAREHOUSE
# ==========================================
DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASS", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "marketing_mta_dw")

encoded_pass = quote_plus(DB_PASS)
engine = create_engine(f"mysql+pymysql://{DB_USER}:{encoded_pass}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

print("Running advanced analytics (Segmentation Scoring & Time-Series Decomposition)...")

# ==========================================
# 2. CUSTOMER SEGMENTATION SCORING (RFM)
# ==========================================
df_rfm = pd.read_sql("""
    SELECT
        customer_id,
        MAX(event_timestamp) AS last_event_date,
        COUNT(event_id) AS frequency_touchpoints,
        SUM(is_conversion) AS conversions,
        SUM(order_revenue_inr) AS monetary_inr
    FROM fact_touchpoints
    GROUP BY customer_id
""", engine)

df_rfm["last_event_date"] = pd.to_datetime(df_rfm["last_event_date"])
snapshot_date = df_rfm["last_event_date"].max() + pd.Timedelta(days=1)
df_rfm["recency_days"] = (snapshot_date - df_rfm["last_event_date"]).dt.days

# RFM scoring (1 to 3 scale; simple & robust against ties)
df_rfm["r_score"] = pd.qcut(df_rfm["recency_days"].rank(method="first"), 3, labels=[3, 2, 1]).astype(int)
df_rfm["f_score"] = pd.qcut(df_rfm["frequency_touchpoints"].rank(method="first"), 3, labels=[1, 2, 3]).astype(int)
df_rfm["m_score"] = np.where(df_rfm["monetary_inr"] > 0,
                             pd.qcut(df_rfm["monetary_inr"].rank(method="first"), 3, labels=[1, 2, 3]), 1).astype(int)

df_rfm["rfm_total"] = df_rfm["r_score"] + df_rfm["f_score"] + df_rfm["m_score"]

def assign_segment(row):
    if row["monetary_inr"] > 0 and row["rfm_total"] >= 7:
        return "High-Value Buyers"
    elif row["monetary_inr"] > 0:
        return "Standard Buyers"
    elif row["frequency_touchpoints"] >= 4:
        return "Engaged Non-Buyers"
    else:
        return "Low-Engagement Prospects"

df_rfm["segment"] = df_rfm.apply(assign_segment, axis=1)

seg_summary = df_rfm.groupby("segment").agg(
    customers=("customer_id", "count"),
    avg_touchpoints=("frequency_touchpoints", "mean"),
    avg_recency_days=("recency_days", "mean"),
    total_revenue_inr=("monetary_inr", "sum")
).round(2).reset_index()

seg_summary.to_csv("data/processed/customer_segmentation_summary.csv", index=False)
df_rfm[["customer_id", "recency_days", "frequency_touchpoints", "monetary_inr", "rfm_total", "segment"]].to_sql(
    "mart_customer_segments", engine, if_exists="replace", index=False, chunksize=5000
)

print("\n--- CUSTOMER SEGMENTATION (RFM) SUMMARY ---")
print(seg_summary.to_string(index=False))

# ==========================================
# 3. TIME-SERIES DECOMPOSITION (Additive: Trend + Seasonal + Residual)
# ==========================================
df_daily = pd.read_sql("""
    SELECT
        d.full_date,
        SUM(t.order_revenue_inr) AS daily_revenue_inr
    FROM fact_touchpoints t
    JOIN dim_date d ON t.date_key = d.date_key
    GROUP BY d.full_date
    ORDER BY d.full_date
""", engine)

df_daily["full_date"] = pd.to_datetime(df_daily["full_date"])
df_daily = df_daily.set_index("full_date").asfreq("D", fill_value=0.0)

# 7-day rolling average for Trend
df_daily["trend_7d"] = df_daily["daily_revenue_inr"].rolling(window=7, center=True).mean()

# Weekly seasonal component (average deviation by day of week)
df_daily["detrended"] = df_daily["daily_revenue_inr"] - df_daily["trend_7d"]
df_daily["day_of_week"] = df_daily.index.dayofweek
seasonal_map = df_daily.groupby("day_of_week")["detrended"].mean()
df_daily["seasonal"] = df_daily["day_of_week"].map(seasonal_map)

# Residual component
df_daily["residual"] = df_daily["daily_revenue_inr"] - df_daily["trend_7d"] - df_daily["seasonal"]

df_ts_out = df_daily.reset_index()[["full_date", "daily_revenue_inr", "trend_7d", "seasonal", "residual"]].round(2)
df_ts_out.to_csv("data/processed/revenue_ts_decomposition.csv", index=False)

print("\n--- TIME-SERIES DECOMPOSITION (Last 7 Days Preview) ---")
print(df_ts_out.tail(7).to_string(index=False))
print("\nSaved: 'data/processed/customer_segmentation_summary.csv', 'data/processed/revenue_ts_decomposition.csv', and MySQL table 'mart_customer_segments'.")
