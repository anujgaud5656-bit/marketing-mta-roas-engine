import os
import streamlit as st
import pandas as pd
import plotly.express as px
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import create_engine

load_dotenv()

st.set_page_config(page_title="Marketing Multi-Touch Attribution Engine", layout="wide")

# ==========================================
# 1. MYSQL CONNECTION & DATA LOAD
# ==========================================
DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASS", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "marketing_mta_dw")

@st.cache_data
def load_data():
    encoded_pass = quote_plus(DB_PASS)
    engine = create_engine(f"mysql+pymysql://{DB_USER}:{encoded_pass}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
    mta = pd.read_sql("SELECT * FROM mart_attribution_summary", engine)
    spend_trend = pd.read_sql("""
        SELECT d.month_name, d.month, s.channel, SUM(s.ad_spend_inr) AS spend_inr
        FROM fact_ad_spend s
        JOIN dim_date d ON s.date_key = d.date_key
        GROUP BY d.month_name, d.month, s.channel
        ORDER BY d.month
    """, engine)
    conv_count = pd.read_sql("SELECT SUM(is_conversion) AS total_conv FROM fact_touchpoints", engine).iloc[0, 0]
    bench = pd.read_csv("data/raw/external_benchmarks.csv")
    return mta, spend_trend, int(conv_count), bench

df_mta, df_trend, total_conversions, df_bench = load_data()

# ==========================================
# 2. HEADER & SIDEBAR FILTERS
# ==========================================
st.title("Marketing Multi-Touch Attribution & ROAS Optimization")
st.markdown("Executive decision support comparing **Last-Click, Linear, Time-Decay, and Markov Chain** attribution models.")

selected_channels = st.sidebar.multiselect(
    "Filter Channels",
    options=df_mta["channel"].tolist(),
    default=df_mta["channel"].tolist()
)
df_filtered = df_mta[df_mta["channel"].isin(selected_channels)].copy()

# ==========================================
# 3. TOP KPI CARDS
# ==========================================
total_spend = df_filtered["total_spend_inr"].sum()
markov_rev = df_filtered["markov_rev_inr"].sum()
overall_roas = markov_rev / total_spend if total_spend > 0 else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Ad Spend", f"₹{total_spend/1e5:,.2f} L")
c2.metric("Markov Attributed Revenue", f"₹{markov_rev/1e5:,.2f} L")
c3.metric("Overall Markov ROAS", f"{overall_roas:.2f}x")
c4.metric("Total Conversions", f"{total_conversions:,}")

st.divider()

# ==========================================
# 4. ATTRIBUTION MODEL COMPARISON & TABS
# ==========================================
tab1, tab2, tab3 = st.tabs(["Attribution & ROAS Comparison", "Budget Reallocation Simulator", "Spend Trends & Variance Alerts"])

with tab1:
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Attributed Revenue by Model (INR)")
        rev_melt = df_filtered.melt(
            id_vars="channel",
            value_vars=["last_click_rev_inr", "linear_rev_inr", "time_decay_rev_inr", "markov_rev_inr"],
            var_name="Model", value_name="Revenue"
        )
        model_labels = {
            "last_click_rev_inr": "Last-Click",
            "linear_rev_inr": "Linear",
            "time_decay_rev_inr": "Time-Decay",
            "markov_rev_inr": "Markov Chain"
        }
        rev_melt["Model"] = rev_melt["Model"].map(model_labels)
        fig_rev = px.bar(rev_melt, x="channel", y="Revenue", color="Model", barmode="group",
                         color_discrete_sequence=["#94a3b8", "#64748b", "#0284c7", "#0f172a"])
        st.plotly_chart(fig_rev, use_container_width=True)

    with col2:
        st.subheader("ROAS Shift: Last-Click vs Markov Chain")
        roas_melt = df_filtered.melt(
            id_vars="channel",
            value_vars=["roas_last_click", "roas_markov"],
            var_name="Model", value_name="ROAS"
        )
        roas_melt["Model"] = roas_melt["Model"].map({"roas_last_click": "Last-Click ROAS", "roas_markov": "Markov ROAS"})
        fig_roas = px.bar(roas_melt, x="channel", y="ROAS", color="Model", barmode="group",
                          color_discrete_sequence=["#94a3b8", "#0d9488"])
        st.plotly_chart(fig_roas, use_container_width=True)

    st.subheader("Channel Attribution & Removal Effect Matrix")
    st.dataframe(df_filtered.style.format({
        "total_spend_inr": "₹{:,.0f}",
        "last_click_rev_inr": "₹{:,.0f}",
        "linear_rev_inr": "₹{:,.0f}",
        "time_decay_rev_inr": "₹{:,.0f}",
        "markov_rev_inr": "₹{:,.0f}",
        "removal_effect_pct": "{:.2f}%",
        "roas_last_click": "{:.2f}x",
        "roas_linear": "{:.2f}x",
        "roas_time_decay": "{:.2f}x",
        "roas_markov": "{:.2f}x"
    }), use_container_width=True)

with tab2:
    st.subheader("Interactive Ad Spend Reallocation Simulator")
    st.markdown("Adjust channel budgets below to simulate expected revenue impact based on Markov Chain ROAS.")
    
    sim_cols = st.columns(len(df_mta))
    new_spends = {}
    for idx, row in df_mta.iterrows():
        with sim_cols[idx]:
            pct_change = st.slider(
                f"{row['channel']} (%)",
                min_value=-30, max_value=30, value=0, step=5, key=f"sl_{row['channel']}"
            )
            new_spends[row["channel"]] = row["total_spend_inr"] * (1 + pct_change / 100.0)
            
    df_sim = df_mta.copy()
    df_sim["simulated_spend"] = df_sim["channel"].map(new_spends)
    df_sim["projected_rev"] = df_sim["simulated_spend"] * df_sim["roas_markov"]
    
    orig_total_rev = df_sim["markov_rev_inr"].sum()
    sim_total_rev = df_sim["projected_rev"].sum()
    rev_delta = sim_total_rev - orig_total_rev
    
    m1, m2, m3 = st.columns(3)
    m1.metric("Simulated Total Spend", f"₹{df_sim['simulated_spend'].sum()/1e5:,.2f} L",
              delta=f"₹{(df_sim['simulated_spend'].sum() - df_sim['total_spend_inr'].sum())/1e5:,.2f} L")
    m2.metric("Projected Revenue", f"₹{sim_total_rev/1e5:,.2f} L", delta=f"₹{rev_delta/1e5:,.2f} L")
    m3.metric("Projected Portfolio ROAS", f"{(sim_total_rev / df_sim['simulated_spend'].sum()):.2f}x")

with tab3:
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Monthly Ad Spend Trend by Channel")
        fig_trend = px.line(df_trend, x="month_name", y="spend_inr", color="channel", markers=True)
        st.plotly_chart(fig_trend, use_container_width=True)
    with col_b:
        st.subheader("Internal Markov ROAS vs Industry Benchmark")
        bench_avg = df_bench.groupby("channel")["industry_avg_roas"].mean().reset_index()
        comp = df_filtered[["channel", "roas_markov"]].merge(bench_avg, on="channel", how="left")
        comp["variance"] = (comp["roas_markov"] - comp["industry_avg_roas"]).round(2)
        comp_melt = comp.melt(id_vars="channel", value_vars=["roas_markov", "industry_avg_roas"],
                              var_name="Source", value_name="ROAS")
        comp_melt["Source"] = comp_melt["Source"].map({"roas_markov": "Our Markov ROAS", "industry_avg_roas": "Industry Benchmark"})
        fig_bench = px.bar(comp_melt, x="channel", y="ROAS", color="Source", barmode="group",
                           color_discrete_sequence=["#0f172a", "#f59e0b"])
        st.plotly_chart(fig_bench, use_container_width=True)

    st.subheader("Automated ROAS Variance Alerts")
    for _, r in comp.iterrows():
        diff = r["variance"]
        if pd.isna(diff):
            continue
        if diff < -0.25:
            st.error(f"**ALERT — {r['channel']}:** Markov ROAS ({r['roas_markov']:.2f}x) is **{abs(diff):.2f}x below** industry benchmark ({r['industry_avg_roas']:.2f}x). Review targeting or reallocate budget.")
        elif diff > 0.25:
            st.success(f"**OUTPERFORMING — {r['channel']}:** Markov ROAS ({r['roas_markov']:.2f}x) is **{diff:.2f}x above** industry benchmark ({r['industry_avg_roas']:.2f}x). Consider scaling spend.")
        else:
            st.info(f"**ON TARGET — {r['channel']}:** Markov ROAS ({r['roas_markov']:.2f}x) is aligned with industry benchmark ({r['industry_avg_roas']:.2f}x).")