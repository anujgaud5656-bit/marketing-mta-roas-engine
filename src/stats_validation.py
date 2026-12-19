import os
import pandas as pd
import numpy as np
from scipy import stats
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import create_engine

load_dotenv()

DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASS", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "marketing_mta_dw")

encoded_pass = quote_plus(DB_PASS)
engine = create_engine(f"mysql+pymysql://{DB_USER}:{encoded_pass}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

print("Running statistical & data quality audit...")

# 1. Data Quality & Reconciliation Audit
dq_touch = pd.read_sql("""
    SELECT 
        COUNT(*) AS total_rows,
        COUNT(DISTINCT event_id) AS unique_events,
        SUM(CASE WHEN campaign_id = 'CMP_UNATTRIBUTED' THEN 1 ELSE 0 END) AS imputed_tags,
        SUM(order_revenue_inr) AS total_revenue_inr
    FROM fact_touchpoints
""", engine)

print("\n--- DATA QUALITY AUDIT ---")
print(dq_touch.to_string(index=False))

# 2. Hypothesis Testing (Chi-Square: Does Channel affect Conversion Rate?)
df_ch = pd.read_sql("SELECT channel, is_conversion FROM fact_touchpoints", engine)
contingency = pd.crosstab(df_ch["channel"], df_ch["is_conversion"])
chi2, p_val, dof, _ = stats.chi2_contingency(contingency)

print("\n--- HYPOTHESIS TEST: CHANNEL vs CONVERSION ---")
print(f"Chi-Square Statistic : {chi2:.2f}")
print(f"P-Value              : {p_val:.4e}")
print("Result               : Statistically Significant (p < 0.05)" if p_val < 0.05 else "Result: Not Significant")

# 3. Cohort Analysis (Conversion Rate by Signup Month)
df_cohort = pd.read_sql("""
    SELECT 
        DATE_FORMAT(c.signup_date, '%%Y-%%m') AS cohort_month,
        COUNT(DISTINCT c.customer_id) AS cohort_size,
        SUM(t.is_conversion) AS conversions,
        ROUND(SUM(t.order_revenue_inr), 2) AS cohort_revenue_inr
    FROM dim_customers c
    JOIN fact_touchpoints t ON c.customer_id = t.customer_id
    GROUP BY cohort_month
    ORDER BY cohort_month
""", engine)
df_cohort["conv_rate_pct"] = ((df_cohort["conversions"] / df_cohort["cohort_size"]) * 100).round(2)

print("\n--- COHORT CONVERSION SUMMARY ---")
print(df_cohort.to_string(index=False))