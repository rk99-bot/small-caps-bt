"""
Streamlit dashboard for the Small Cap Pre-Market Trading Strategy.
Displays live screener alerts and backtest results.

Run: streamlit run dashboard/app.py
"""
import sys
import os
import json
import sqlite3
from datetime import datetime, timedelta

import streamlit as st
import pandas as pd
import pytz

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from dashboard.components import create_candlestick_chart, format_number
from strategy.indicators import add_emas, compute_vwap
from strategy.signals import detect_all_signals
from data.fetcher import fetch_premarket_data, fetch_previous_day_high

ET = pytz.timezone(config.TIMEZONE)

st.set_page_config(
    page_title="Small Cap Pre-Market Screener",
    page_icon="📈",
    layout="wide",
)


def load_alerts():
    """Load latest alerts from the alerts database."""
    if not os.path.exists(config.ALERTS_DB_PATH):
        return []
    try:
        conn = sqlite3.connect(config.ALERTS_DB_PATH)
        df = pd.read_sql_query(
            "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT 50", conn
        )
        conn.close()
        if df.empty:
            return []
        return df.to_dict("records")
    except Exception:
        return []


def load_trade_log():
    """Load backtest trade log if available."""
    if os.path.exists(config.TRADE_LOG_PATH):
        return pd.read_csv(config.TRADE_LOG_PATH)
    return pd.DataFrame()


# --- Sidebar ---
st.sidebar.title("Strategy Parameters")
st.sidebar.markdown("---")

price_min = st.sidebar.slider("Min Price ($)", 1.0, 10.0, config.PRICE_MIN, 0.5)
price_max = st.sidebar.slider("Max Price ($)", 5.0, 30.0, config.PRICE_MAX, 0.5)
max_float = st.sidebar.number_input("Max Float (M)", value=config.MAX_FLOAT // 1_000_000, step=5)
min_vol = st.sidebar.number_input("Min 1-min Volume (K)", value=config.MIN_VOLUME_1MIN // 1000, step=5)
sentiment_thresh = st.sidebar.slider("Sentiment Threshold", -1.0, 1.0, config.SENTIMENT_THRESHOLD, 0.05)

st.sidebar.markdown("---")
st.sidebar.markdown("**Pre-Market Window**")
st.sidebar.markdown(f"{config.PREMARKET_START_HOUR}:{config.PREMARKET_START_MIN:02d} - "
                     f"{config.PREMARKET_END_HOUR}:{config.PREMARKET_END_MIN:02d} ET")

now_et = datetime.now(ET)
st.sidebar.markdown(f"**Current Time (ET):** {now_et.strftime('%H:%M:%S')}")

is_premarket = (
    now_et.hour >= config.PREMARKET_START_HOUR
    and (now_et.hour < config.PREMARKET_END_HOUR
         or (now_et.hour == config.PREMARKET_END_HOUR and now_et.minute < config.PREMARKET_END_MIN))
)
status = "🟢 ACTIVE" if is_premarket else "🔴 CLOSED"
st.sidebar.markdown(f"**Pre-Market Status:** {status}")

# --- Main Content ---
st.title("Small Cap Pre-Market Screener")
st.markdown("Real-time screening for pre-market trading signals based on your strategy.")

# --- Tabs ---
tab_alerts, tab_backtest, tab_manual = st.tabs(["Live Alerts", "Backtest Results", "Manual Lookup"])

# --- Live Alerts Tab ---
with tab_alerts:
    alerts = load_alerts()

    if not alerts:
        st.info("No alerts yet. Start the screener runner (`python screener_runner.py`) "
                "during pre-market hours to generate alerts.")
    else:
        st.success(f"{len(alerts)} alerts found")

        for alert in alerts:
            with st.expander(
                f"**{alert.get('ticker', '?')}** — ${alert.get('price', 0):.2f} | "
                f"{alert.get('signal_type', '').replace('_', ' ').title()} | "
                f"{alert.get('timestamp', '')}"
            ):
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Price", f"${alert.get('price', 0):.2f}")
                col2.metric("Float", format_number(alert.get("float_shares")))
                col3.metric("Volume", format_number(alert.get("volume")))
                col4.metric("Sentiment", f"{alert.get('sentiment_score', 0):.2f}")

                headlines = alert.get("headlines", "")
                if headlines:
                    if isinstance(headlines, str):
                        try:
                            headlines = json.loads(headlines)
                        except Exception:
                            headlines = [headlines]
                    st.markdown("**Recent Headlines:**")
                    for h in headlines[:3]:
                        st.markdown(f"- {h}")

# --- Backtest Results Tab ---
with tab_backtest:
    trade_log = load_trade_log()

    if trade_log.empty:
        st.info("No backtest results found. Run the backtest first:\n\n"
                "```\npython -m backtest.runner --start 2025-03-01 --end 2025-03-31\n```")
    else:
        st.success(f"{len(trade_log)} trades in backtest log")

        # Summary metrics
        if "pnl" in trade_log.columns:
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total Trades", len(trade_log))
            col2.metric("Win Rate", f"{(trade_log['pnl'] > 0).mean() * 100:.1f}%")
            col3.metric("Total P&L", f"${trade_log['pnl'].sum():,.2f}")
            col4.metric("Avg P&L", f"${trade_log['pnl'].mean():,.2f}")

        st.dataframe(trade_log, use_container_width=True)

        # P&L distribution chart
        if "pnl" in trade_log.columns:
            import plotly.express as px
            fig = px.histogram(trade_log, x="pnl", nbins=20, title="P&L Distribution",
                               color_discrete_sequence=["#00CC96"])
            fig.update_layout(template="plotly_dark")
            st.plotly_chart(fig, use_container_width=True)

# --- Manual Lookup Tab ---
with tab_manual:
    st.markdown("Look up any ticker and view pre-market data with strategy signals.")

    col1, col2 = st.columns([1, 3])
    ticker = col1.text_input("Ticker", value="SOFI").upper()
    lookup_date = col2.date_input("Date", value=datetime.now().date())

    if st.button("Analyze"):
        with st.spinner(f"Fetching pre-market data for {ticker}..."):
            date_dt = datetime.combine(lookup_date, datetime.min.time())
            pm_data = fetch_premarket_data(ticker, date_dt)

            if pm_data.empty:
                st.warning(f"No pre-market data found for {ticker} on {lookup_date}")
            else:
                pm_data = add_emas(pm_data, config.EMA_SHORT, config.EMA_LONG)
                pm_data = compute_vwap(pm_data)

                prev_high = fetch_previous_day_high(ticker, date_dt)
                signals = detect_all_signals(pm_data, prev_day_high=prev_high)

                # Display chart
                fig = create_candlestick_chart(pm_data, ticker, signals)
                st.plotly_chart(fig, use_container_width=True)

                # Display signals
                if signals:
                    st.success(f"{len(signals)} signals detected")
                    for sig in signals:
                        st.markdown(
                            f"- **{sig['type'].replace('_', ' ').title()}** "
                            f"at {sig['index'].strftime('%H:%M')} — ${sig['price']:.2f}"
                        )
                else:
                    st.info("No entry signals detected in this pre-market session.")

                # Raw data
                with st.expander("Raw Pre-Market Data"):
                    st.dataframe(pm_data, use_container_width=True)

# --- Auto-refresh ---
if is_premarket:
    import time
    time.sleep(config.DASHBOARD_REFRESH_SEC)
    st.rerun()
