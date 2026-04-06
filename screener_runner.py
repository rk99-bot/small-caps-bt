"""
Live screener runner. Runs during pre-market hours, polls every 60 seconds,
applies all strategy filters and detects entry signals, then writes alerts
to the alerts database for the dashboard to display.

Usage: python screener_runner.py
"""
import sys
import os
import time
import json
import sqlite3
from datetime import datetime

import pytz

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from data.fetcher import fetch_premarket_data, fetch_premarket_gainers, fetch_previous_day_high, fetch_float_shares
from data.news_sentiment import get_sentiment
from strategy.indicators import add_emas, compute_vwap, is_above_emas
from strategy.signals import detect_all_signals
from strategy.rules import SessionRules, is_premarket

ET = pytz.timezone(config.TIMEZONE)


def init_alerts_db():
    """Initialize the alerts database."""
    os.makedirs(os.path.dirname(config.ALERTS_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(config.ALERTS_DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT,
            price REAL,
            signal_type TEXT,
            float_shares REAL,
            volume INTEGER,
            sentiment_score REAL,
            headlines TEXT,
            timestamp TEXT,
            date TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_alert(alert):
    """Save an alert to the database."""
    conn = sqlite3.connect(config.ALERTS_DB_PATH)
    conn.execute(
        """INSERT INTO alerts
           (ticker, price, signal_type, float_shares, volume, sentiment_score, headlines, timestamp, date)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            alert["ticker"],
            alert["price"],
            alert["signal_type"],
            alert.get("float_shares"),
            alert.get("volume"),
            alert.get("sentiment_score"),
            json.dumps(alert.get("headlines", [])),
            alert["timestamp"],
            alert["date"],
        ),
    )
    conn.commit()
    conn.close()


def run_scan(tickers, session_rules, today):
    """Run one screening cycle across all tickers."""
    alerts = []

    for ticker in tickers:
        if not session_rules.can_trade(ticker):
            continue

        try:
            pm_data = fetch_premarket_data(ticker, today)
            if pm_data.empty or len(pm_data) < 2:
                continue

            # Price filter
            last_price = pm_data["Close"].iloc[-1]
            if not (config.PRICE_MIN <= last_price <= config.PRICE_MAX):
                continue

            # Float filter
            float_shares = fetch_float_shares(ticker)
            if float_shares is None or float_shares >= config.MAX_FLOAT:
                continue

            # Volume filter
            if pm_data["Volume"].max() < config.MIN_VOLUME_1MIN:
                continue

            # EMA filter
            pm_ema = add_emas(pm_data, config.EMA_SHORT, config.EMA_LONG)
            latest = pm_ema.iloc[-1]
            if not is_above_emas(latest, config.EMA_SHORT, config.EMA_LONG):
                continue

            # Sentiment filter
            sentiment = get_sentiment(ticker, today)
            if sentiment is None or sentiment["score"] < config.SENTIMENT_THRESHOLD:
                continue

            # Signal detection
            pm_enriched = compute_vwap(pm_ema)
            prev_high = fetch_previous_day_high(ticker, today)
            signals = detect_all_signals(pm_enriched, prev_day_high=prev_high)

            if not signals:
                continue

            # Take first signal, create alert
            sig = signals[0]
            now_str = datetime.now(ET).strftime("%Y-%m-%d %H:%M:%S")

            alert = {
                "ticker": ticker,
                "price": sig["price"],
                "signal_type": sig["type"],
                "float_shares": float_shares,
                "volume": int(pm_data["Volume"].max()),
                "sentiment_score": sentiment["score"],
                "headlines": sentiment.get("headlines", [])[:3],
                "timestamp": now_str,
                "date": today.strftime("%Y-%m-%d"),
            }

            save_alert(alert)
            alerts.append(alert)
            session_rules.mark_traded(ticker)

            print(f"  ALERT: {ticker} | {sig['type']} @ ${sig['price']:.2f} | "
                  f"Float: {float_shares / 1e6:.1f}M | Sentiment: {sentiment['score']:.2f}")

        except Exception as e:
            print(f"  Error scanning {ticker}: {e}")

    return alerts


def main():
    print("=" * 60)
    print("  SMALL CAP PRE-MARKET SCREENER")
    print("=" * 60)

    init_alerts_db()
    session_rules = SessionRules()

    print("Fetching universe of small-cap candidates...")
    tickers = fetch_premarket_gainers()
    print(f"Scanning {len(tickers)} tickers")
    print(f"Pre-market window: {config.PREMARKET_START_HOUR}:{config.PREMARKET_START_MIN:02d} - "
          f"{config.PREMARKET_END_HOUR}:{config.PREMARKET_END_MIN:02d} ET")
    print()

    total_alerts = 0

    while True:
        now = datetime.now(ET)

        if not is_premarket(now):
            if now.hour >= config.PREMARKET_END_HOUR:
                print(f"\nPre-market session ended. Total alerts today: {total_alerts}")
                break
            else:
                print(f"[{now.strftime('%H:%M:%S')}] Waiting for pre-market to open...")
                time.sleep(60)
                continue

        today = now.replace(hour=0, minute=0, second=0, microsecond=0).replace(tzinfo=None)

        print(f"\n[{now.strftime('%H:%M:%S')}] Running scan...")
        new_alerts = run_scan(tickers, session_rules, today)
        total_alerts += len(new_alerts)

        if not new_alerts:
            print(f"  No new signals this cycle.")

        print(f"  Sleeping {config.SCREENER_POLL_INTERVAL_SEC}s until next scan...")
        time.sleep(config.SCREENER_POLL_INTERVAL_SEC)


if __name__ == "__main__":
    main()
