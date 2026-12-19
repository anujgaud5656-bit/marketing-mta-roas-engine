import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random

np.random.seed(42)
random.seed(42)

print("Generating enterprise marketing datasets...")

channels = ['Paid Search', 'Social Media', 'Email', 'Affiliate']
start_date = datetime(2025, 10, 1)
end_date = datetime(2026, 3, 31)
days_range = (end_date - start_date).days

# 1. CRM / ERP Customer Extracts
n_customers = 40000
segments = ['High Value', 'Mid Market', 'Budget', 'At Risk']
regions = ['West', 'North', 'South', 'East']

crm_customers = pd.DataFrame({
    'customer_id': [f"CUST_{100000 + i}" for i in range(n_customers)],
    'signup_date': [(start_date + timedelta(days=random.randint(0, days_range - 20))).strftime('%Y-%m-%d') for _ in range(n_customers)],
    'customer_segment': np.random.choice(segments, size=n_customers, p=[0.20, 0.45, 0.25, 0.10]),
    'region': np.random.choice(regions, size=n_customers, p=[0.30, 0.28, 0.27, 0.15]),
    'account_status': np.random.choice(['Active', 'Churned', 'Prospect'], size=n_customers, p=[0.65, 0.15, 0.20]),
    'erp_lifetime_value_inr': np.round(np.random.gamma(shape=2.0, scale=4500.0, size=n_customers), 2)
})

# 2. Clickstream Telemetry Logs (~150k+ rows)
rows = []
event_id = 1
campaigns = {
    'Paid Search': ['PS_Brand_01', 'PS_Generic_02'],
    'Social Media': ['SM_IG_Reels', 'SM_FB_Retarget'],
    'Email': ['EM_Drip_01', 'EM_Newsletter'],
    'Affiliate': ['AF_Coupon_01', 'AF_Cashback_02']
}

cust_signup_map = dict(zip(crm_customers['customer_id'], pd.to_datetime(crm_customers['signup_date'])))

for cust_id in crm_customers['customer_id']:
    n_touches = np.random.choice([2, 3, 4, 5, 6], p=[0.20, 0.30, 0.25, 0.15, 0.10])
    converted = 1 if random.random() < (0.05 + 0.04 * n_touches) else 0
    base_dt = cust_signup_map[cust_id] + timedelta(hours=random.randint(8, 22), minutes=random.randint(0, 59))
    
    for t in range(n_touches):
        if t == 0:
            ch = np.random.choice(channels, p=[0.35, 0.40, 0.10, 0.15])
        elif t == n_touches - 1:
            ch = np.random.choice(channels, p=[0.25, 0.15, 0.35, 0.25])
        else:
            ch = np.random.choice(channels, p=[0.25, 0.30, 0.25, 0.20])
            
        cmp_id = random.choice(campaigns[ch])
        ts = base_dt + timedelta(hours=random.randint(2, 48) * t, minutes=random.randint(1, 59))
        is_conv = 1 if (t == n_touches - 1 and converted == 1) else 0
        rev = round(np.random.uniform(1200, 8500), 2) if is_conv == 1 else 0.0
        
        rows.append([
            f"TEL_{event_id}", cust_id, ts.strftime('%Y-%m-%d %H:%M:%S'),
            ch, cmp_id, np.random.choice(['Mobile', 'Desktop', 'Tablet'], p=[0.70, 0.26, 0.04]),
            is_conv, rev
        ])
        event_id += 1

clickstream = pd.DataFrame(rows, columns=[
    'event_id', 'customer_id', 'event_timestamp', 'channel', 'campaign_id', 'device_type', 'is_conversion', 'order_revenue_inr'
])

# Injecting real-world logging anomalies (missing tags & duplicate events)
clickstream.loc[clickstream.sample(frac=0.015).index, 'campaign_id'] = np.nan
dup_sample = clickstream.sample(n=1200)
clickstream = pd.concat([clickstream, dup_sample], ignore_index=True)

# 3. Financial Ledger (Daily Ad Spend)
dates = pd.date_range(start_date, end_date, freq='D')
ledger_rows = []
txn_id = 1
base_daily_spend = {'Paid Search': 18000, 'Social Media': 15000, 'Email': 3500, 'Affiliate': 9500}

for dt in dates:
    for ch in channels:
        for cmp_id in campaigns[ch]:
            spend = round(base_daily_spend[ch] * np.random.uniform(0.75, 1.35) / 2, 2)
            impressions = int(spend * np.random.uniform(18, 45))
            clicks = int(impressions * np.random.uniform(0.015, 0.045))
            ledger_rows.append([
                f"GL_{txn_id}", dt.strftime('%Y-%m-%d'), ch, cmp_id,
                spend, impressions, clicks, 'INR', 'Posted'
            ])
            txn_id += 1

financial_ledger = pd.DataFrame(ledger_rows, columns=[
    'ledger_txn_id', 'posting_date', 'channel', 'campaign_id',
    'ad_spend_inr', 'impressions', 'clicks', 'currency', 'gl_status'
])

# 4. External Benchmark Feeds
bench_rows = []
months = pd.date_range(start_date, end_date, freq='MS')
bench_defaults = {
    'Paid Search': (3.2, 0.032, 28.0),
    'Social Media': (2.6, 0.018, 19.5),
    'Email': (4.8, 0.041, 6.5),
    'Affiliate': (3.5, 0.029, 22.0)
}

for m in months:
    for ch, (roas, ctr, cpc) in bench_defaults.items():
        bench_rows.append([
            m.strftime('%Y-%m'), ch,
            round(roas * np.random.uniform(0.95, 1.05), 2),
            round(ctr * np.random.uniform(0.92, 1.08), 4),
            round(cpc * np.random.uniform(0.90, 1.10), 2)
        ])

benchmarks = pd.DataFrame(bench_rows, columns=[
    'benchmark_month', 'channel', 'industry_avg_roas', 'industry_avg_ctr', 'industry_avg_cpc_inr'
])

# Export raw extracts
crm_customers.to_csv('crm_erp_customers.csv', index=False)
clickstream.to_csv('clickstream_telemetry.csv', index=False)
financial_ledger.to_csv('financial_ledger_spend.csv', index=False)
benchmarks.to_csv('external_benchmarks.csv', index=False)

print("Export complete:")
print(f"  crm_erp_customers.csv      : {len(crm_customers):,} rows")
print(f"  clickstream_telemetry.csv  : {len(clickstream):,} rows")
print(f"  financial_ledger_spend.csv : {len(financial_ledger):,} rows")
print(f"  external_benchmarks.csv    : {len(benchmarks):,} rows")