import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import create_engine
from collections import defaultdict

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

print("Loading warehouse data from MySQL...")
df_touch = pd.read_sql("SELECT customer_id, event_timestamp, channel, is_conversion, order_revenue_inr FROM fact_touchpoints ORDER BY customer_id, event_timestamp", engine)
df_spend = pd.read_sql("SELECT channel, SUM(ad_spend_inr) AS total_spend_inr FROM fact_ad_spend GROUP BY channel", engine)

df_touch["event_timestamp"] = pd.to_datetime(df_touch["event_timestamp"])
channels = sorted(df_touch["channel"].unique().tolist())

# ==========================================
# 2. BUILD CUSTOMER JOURNEYS
# ==========================================
print("Constructing customer conversion paths...")
journeys = []
for cust_id, grp in df_touch.groupby("customer_id"):
    grp = grp.sort_values("event_timestamp")
    path = grp["channel"].tolist()
    timestamps = grp["event_timestamp"].tolist()
    converted = int(grp["is_conversion"].max())
    revenue = float(grp["order_revenue_inr"].sum())
    journeys.append((cust_id, path, timestamps, converted, revenue))

conv_journeys = [j for j in journeys if j[3] == 1]
print(f"Total Journeys: {len(journeys):,} | Converted Journeys: {len(conv_journeys):,}")

# ==========================================
# 3. HEURISTIC MODELS (Last-Click, Linear, Time-Decay)
# ==========================================
last_click_rev = defaultdict(float)
linear_rev = defaultdict(float)
time_decay_rev = defaultdict(float)

HALF_LIFE_DAYS = 7.0
decay_lambda = np.log(2) / HALF_LIFE_DAYS

for cust_id, path, timestamps, converted, revenue in conv_journeys:
    n = len(path)
    # Last-Click
    last_click_rev[path[-1]] += revenue
    
    # Linear
    share = revenue / n
    for ch in path:
        linear_rev[ch] += share
        
    # Time-Decay
    conv_time = timestamps[-1]
    weights = [np.exp(-decay_lambda * max((conv_time - ts).total_seconds() / 86400.0, 0.0)) for ts in timestamps]
    w_sum = sum(weights)
    for ch, w in zip(path, weights):
        time_decay_rev[ch] += revenue * (w / w_sum)

# ==========================================
# 4. MARKOV CHAIN MODEL (Removal Effect)
# ==========================================
print("Running Markov Chain Attribution (Removal Effects)...")
transitions = defaultdict(lambda: defaultdict(int))

for _, path, _, converted, _ in journeys:
    full_path = ["START"] + path + (["CONVERSION"] if converted == 1 else ["NULL"])
    for i in range(len(full_path) - 1):
        transitions[full_path[i]][full_path[i + 1]] += 1

trans_probs = {}
for src, dests in transitions.items():
    total = sum(dests.values())
    trans_probs[src] = {d: cnt / total for d, cnt in dests.items()}

def calc_conversion_prob(probs_dict, removed_channel=None):
    states = set(probs_dict.keys()) - {"CONVERSION", "NULL"}
    if removed_channel:
        states.discard(removed_channel)
    V = {s: 0.0 for s in states}
    V["CONVERSION"] = 1.0
    V["NULL"] = 0.0
    if removed_channel:
        V[removed_channel] = 0.0

    for _ in range(200):
        diff = 0.0
        new_V = V.copy()
        for s in states:
            val = sum(p * V.get(nxt, 0.0) for nxt, p in probs_dict[s].items())
            diff = max(diff, abs(val - V[s]))
            new_V[s] = val
        V = new_V
        if diff < 1e-8:
            break
    return V.get("START", 0.0)

base_conv_prob = calc_conversion_prob(trans_probs)
removal_effects = {}
for ch in channels:
    prob_without = calc_conversion_prob(trans_probs, removed_channel=ch)
    removal_effects[ch] = 1.0 - (prob_without / base_conv_prob) if base_conv_prob > 0 else 0.0

total_effect = sum(removal_effects.values())
total_revenue = sum(j[4] for j in conv_journeys)
markov_rev = {ch: total_revenue * (removal_effects[ch] / total_effect) for ch in channels}

# ==========================================
# 5. CONSOLIDATE RESULTS & CALCULATE ROAS
# ==========================================
summary = pd.DataFrame({"channel": channels})
summary = summary.merge(df_spend, on="channel", how="left")
summary["last_click_rev_inr"] = summary["channel"].map(last_click_rev).round(2)
summary["linear_rev_inr"] = summary["channel"].map(linear_rev).round(2)
summary["time_decay_rev_inr"] = summary["channel"].map(time_decay_rev).round(2)
summary["markov_rev_inr"] = summary["channel"].map(markov_rev).round(2)
summary["removal_effect_pct"] = (summary["channel"].map(removal_effects) * 100).round(2)

for model_col, roas_col in [
    ("last_click_rev_inr", "roas_last_click"),
    ("linear_rev_inr", "roas_linear"),
    ("time_decay_rev_inr", "roas_time_decay"),
    ("markov_rev_inr", "roas_markov"),
]:
    summary[roas_col] = (summary[model_col] / summary["total_spend_inr"]).round(2)

# Save to CSV and MySQL reporting mart
summary.to_csv("data/processed/mta_model_comparison.csv", index=False)
summary.to_sql("mart_attribution_summary", engine, if_exists="replace", index=False)

print("\n=== MULTI-TOUCH ATTRIBUTION SUMMARY ===")
print(summary.to_string(index=False))
print("\nSaved to 'data/processed/mta_model_comparison.csv' and MySQL table 'mart_attribution_summary'.")