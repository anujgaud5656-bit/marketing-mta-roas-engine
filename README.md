# Marketing Multi-Touch Attribution & Ad Spend ROI Optimization Engine

An end-to-end analytics platform designed for an Indian D2C e-commerce brand to evaluate **Paid Search, Social Media, Email, and Affiliate** performance across **Last-Click, Linear, Time-Decay (7-day half-life), and Markov Chain (Removal Effects)** attribution models.

## Architecture & Project Structure

```text
DATA_PROJECT/
├── app/
│   └── dashboard.py                    # Interactive Streamlit + Plotly BI dashboard & variance alerts
├── data/
│   ├── raw/                            # Source extracts (CRM, clickstream, ledger, benchmarks)
│   └── processed/                      # Attribution summary, RFM segments & time-series outputs
├── docs/
│   ├── eer_diagram_1.png               # MySQL Star Schema EER diagram (Part 1)
│   ├── eer_diagram_2.png               # MySQL Star Schema EER diagram (Part 2)
│   ├── dashboard_tab1.png              # Attribution & ROAS Comparison view
│   ├── dashboard_tab2.png              # Budget Reallocation Simulator view
│   └── dashboard_tab3.png              # Spend Trends & Variance Alerts view
├── sql/
│   └── project sql.mwb                 # MySQL Workbench schema model (marketing_mta_dw)
├── src/
│   ├── generate_data.py                # Synthetic multi-source dataset generator
│   ├── etl_pipeline.py                 # Automated staging, cleansing & star-schema loader
│   ├── attribution_models.py           # Heuristic + Markov Chain MTA engine
│   ├── stats_validation.py             # Data quality audit, Chi-Square test & cohort analysis
│   └── advanced_analytics.py           # RFM segmentation scoring & time-series decomposition
├── .env.example                        # Environment variable template for DB credentials
├── .gitignore
├── requirements.txt
└── README.md
```

## Quick Start (How to Run)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Generate raw datasets (optional if already present)
python src/generate_data.py

# 3. Run ETL pipeline (loads star schema into MySQL)
python src/etl_pipeline.py

# 4. Run attribution models (Last-Click, Linear, Time-Decay, Markov Chain)
python src/attribution_models.py

# 5. Run statistical & data quality validation
python src/stats_validation.py

# 6. Launch interactive Streamlit dashboard
streamlit run app/dashboard.py
```

