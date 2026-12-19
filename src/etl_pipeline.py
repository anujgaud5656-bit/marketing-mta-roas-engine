import os
import pandas as pd
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text

load_dotenv()

# ==========================================
# 1. MYSQL DATABASE CONNECTION
# ==========================================
DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASS", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "marketing_mta_dw")

encoded_pass = quote_plus(DB_PASS)
engine = create_engine(f"mysql+pymysql://{DB_USER}:{encoded_pass}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

print("Starting ETL pipeline...")

# ==========================================
# 2. EXTRACT RAW CSV FILES
# ==========================================
df_customers = pd.read_csv("data/raw/crm_erp_customers.csv")
df_clickstream = pd.read_csv("data/raw/clickstream_telemetry.csv")
df_ledger = pd.read_csv("data/raw/financial_ledger_spend.csv")

print(f"Extracted raw clickstream rows: {len(df_clickstream):,}")

# ==========================================
# 3. DATA QUALITY & CLEANSING (Staging -> Star Schema)
# ==========================================
df_clickstream.to_sql("stg_clickstream", engine, if_exists="replace", index=False, chunksize=10000)
df_ledger.to_sql("stg_financial_ledger", engine, if_exists="replace", index=False, chunksize=5000)

initial_count = len(df_clickstream)
df_clickstream_clean = df_clickstream.drop_duplicates(subset=["event_id"]).copy()
dups_removed = initial_count - len(df_clickstream_clean)

null_cmps = df_clickstream_clean["campaign_id"].isna().sum()
df_clickstream_clean["campaign_id"] = df_clickstream_clean["campaign_id"].fillna("CMP_UNATTRIBUTED")

print(f"Data Quality Audit -> Duplicates removed: {dups_removed:,} | Missing campaign tags fixed: {null_cmps:,}")

# ==========================================
# 4. TRANSFORM & BUILD DIMENSION TABLES
# ==========================================
df_customers["signup_date"] = pd.to_datetime(df_customers["signup_date"]).dt.date

campaign_names = {
    "PS_Brand_01": "Paid Search - Brand Keywords",
    "PS_Generic_02": "Paid Search - Generic Acquisition",
    "SM_IG_Reels": "Instagram Reels Awareness",
    "SM_FB_Retarget": "Facebook Cart Retargeting",
    "EM_Drip_01": "Automated Onboarding Drip",
    "EM_Newsletter": "Weekly Promotional Digest",
    "AF_Coupon_01": "Coupon Partner Network",
    "AF_Cashback_02": "Cashback Loyalty Affiliates",
    "CMP_UNATTRIBUTED": "Unattributed / Direct Tag"
}

cmp_list = df_clickstream_clean[["campaign_id", "channel"]].drop_duplicates(subset=["campaign_id"]).copy()
cmp_list.loc[cmp_list["campaign_id"] == "CMP_UNATTRIBUTED", "channel"] = "Unattributed"
cmp_list["campaign_name"] = cmp_list["campaign_id"].map(campaign_names).fillna("Standard Campaign")

df_clickstream_clean["event_timestamp"] = pd.to_datetime(df_clickstream_clean["event_timestamp"])
df_ledger["posting_date"] = pd.to_datetime(df_ledger["posting_date"])

min_date = min(df_clickstream_clean["event_timestamp"].min().date(), df_ledger["posting_date"].min().date())
max_date = max(df_clickstream_clean["event_timestamp"].max().date(), df_ledger["posting_date"].max().date())
all_dates = pd.date_range(min_date, max_date, freq="D")

dim_date = pd.DataFrame({
    "date_key": all_dates.strftime("%Y%m%d").astype(int),
    "full_date": all_dates.date,
    "year": all_dates.year,
    "month": all_dates.month,
    "month_name": all_dates.strftime("%B"),
    "quarter": all_dates.quarter,
    "is_weekend": (all_dates.dayofweek >= 5).astype(int)
})

# ==========================================
# 5. TRANSFORM & BUILD FACT TABLES
# ==========================================
df_clickstream_clean["date_key"] = df_clickstream_clean["event_timestamp"].dt.strftime("%Y%m%d").astype(int)
fact_touchpoints = df_clickstream_clean[[
    "event_id", "customer_id", "campaign_id", "date_key",
    "event_timestamp", "channel", "device_type", "is_conversion", "order_revenue_inr"
]]

df_ledger["date_key"] = df_ledger["posting_date"].dt.strftime("%Y%m%d").astype(int)
fact_ad_spend = df_ledger[[
    "ledger_txn_id", "campaign_id", "date_key", "channel", "ad_spend_inr", "impressions", "clicks"
]]

# ==========================================
# 6. LOAD INTO MYSQL WAREHOUSE
# ==========================================
with engine.begin() as conn:
    conn.execute(text("SET FOREIGN_KEY_CHECKS = 0;"))
    conn.execute(text("TRUNCATE TABLE fact_touchpoints;"))
    conn.execute(text("TRUNCATE TABLE fact_ad_spend;"))
    conn.execute(text("TRUNCATE TABLE dim_customers;"))
    conn.execute(text("TRUNCATE TABLE dim_campaigns;"))
    conn.execute(text("TRUNCATE TABLE dim_date;"))
    conn.execute(text("SET FOREIGN_KEY_CHECKS = 1;"))

df_customers.to_sql("dim_customers", engine, if_exists="append", index=False, chunksize=5000)
cmp_list.to_sql("dim_campaigns", engine, if_exists="append", index=False, chunksize=1000)
dim_date.to_sql("dim_date", engine, if_exists="append", index=False, chunksize=1000)
fact_touchpoints.to_sql("fact_touchpoints", engine, if_exists="append", index=False, chunksize=10000)
fact_ad_spend.to_sql("fact_ad_spend", engine, if_exists="append", index=False, chunksize=5000)

print("ETL Pipeline completed successfully! All tables populated in MySQL.")