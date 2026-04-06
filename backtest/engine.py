"""
Backtesting engine: simulates trades on historical data using the strategy's
screening filters and entry signals.

Supports multi-resolution data for long backtests (3+ years):
- 1m for last 30 days, 2m for 30-60 days, 15m for 60-730 days, 60m for 730+ days
- Volume thresholds scale with interval size
- Sentiment filter is relaxed for historical data (no reliable old news)
"""
import pandas as pd
from datetime import datetime, timedelta
import pytz
import time
import config
from data.fetcher import (
    fetch_bulk_intraday, fetch_float_shares,
    fetch_previous_day_highs_bulk, filter_premarket,
    _get_small_cap_universe,
)
from strategy.indicators import add_emas, compute_vwap, is_above_emas
from strategy.signals import detect_all_signals
from strategy.rules import SessionRules

ET = pytz.timezone(config.TIMEZONE)

# Volume threshold multipliers per interval (a 15m bar aggregates ~15x more volume than 1m)
INTERVAL_VOLUME_SCALE = {
    "1m": 1,
    "2m": 2,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "60m": 60,
}


def _passes_filters(ticker, pm_data, date, float_cache, interval="1m"):
    """
    Check if a ticker passes all screening filters on pre-market data.
    Returns (passed: bool, info: dict).
    """
    if pm_data.empty or len(pm_data) < 2:
        return False, {}

    last_price = pm_data["Close"].iloc[-1]
    if not (config.PRICE_MIN <= last_price <= config.PRICE_MAX):
        return False, {"fail": "price"}

    float_shares = float_cache.get(ticker)
    if float_shares is None or float_shares >= config.MAX_FLOAT:
        return False, {"fail": "float"}

    # Volume filter: skip if pre-market volume is all zeros (yfinance limitation)
    total_vol = pm_data["Volume"].sum()
    if total_vol > 0:
        scale = INTERVAL_VOLUME_SCALE.get(interval, 1)
        vol_threshold = config.MIN_VOLUME_1MIN * scale
        high_vol = pm_data[pm_data["Volume"] >= vol_threshold]
        if high_vol.empty:
            return False, {"fail": "volume"}

    pm_ema = add_emas(pm_data, config.EMA_SHORT, config.EMA_LONG)
    latest = pm_ema.iloc[-1]
    if not is_above_emas(latest, config.EMA_SHORT, config.EMA_LONG):
        return False, {"fail": "ema"}

    return True, {
        "last_price": last_price,
        "float_shares": float_shares,
    }


def _simulate_trade(entry_price, df_after_entry, capital, tp_pct, sl_pct):
    """
    Simulate a trade from entry_price forward through df_after_entry candles.
    Returns trade result dict.
    """
    position_size = capital * (config.DEFAULT_POSITION_SIZE_PCT / 100)
    shares = int(position_size / entry_price)
    if shares == 0:
        return None

    tp_price = entry_price * (1 + tp_pct / 100)
    sl_price = entry_price * (1 - sl_pct / 100)

    exit_price = None
    exit_reason = None
    hold_bars = 0

    for i in range(len(df_after_entry)):
        bar = df_after_entry.iloc[i]
        hold_bars += 1

        if bar["Low"] <= sl_price:
            exit_price = sl_price
            exit_reason = "stop_loss"
            break

        if bar["High"] >= tp_price:
            exit_price = tp_price
            exit_reason = "take_profit"
            break

    if exit_price is None:
        exit_price = df_after_entry["Close"].iloc[-1] if len(df_after_entry) > 0 else entry_price
        exit_reason = "session_end"
        hold_bars = len(df_after_entry)

    pnl = (exit_price - entry_price) * shares
    pnl_pct = ((exit_price - entry_price) / entry_price) * 100

    return {
        "entry_price": round(entry_price, 4),
        "exit_price": round(exit_price, 4),
        "shares": shares,
        "pnl": round(pnl, 2),
        "pnl_pct": round(pnl_pct, 2),
        "exit_reason": exit_reason,
        "hold_bars": hold_bars,
    }


def run_backtest(start_date, end_date, capital=None, tp_pct=None, sl_pct=None,
                 tickers=None, skip_sentiment=True):
    """
    Run backtest over a date range using bulk data fetching.

    Args:
        skip_sentiment: If True, skip sentiment filter (historical news unreliable).
                        Default True for backtesting.
    """
    capital = capital or config.DEFAULT_CAPITAL
    tp_pct = tp_pct if tp_pct is not None else config.DEFAULT_TAKE_PROFIT_PCT
    sl_pct = sl_pct if sl_pct is not None else config.DEFAULT_STOP_LOSS_PCT

    if tickers is None:
        tickers = _get_small_cap_universe()

    all_trades = []

    # Pre-fetch float data for all tickers (bulk, cached)
    print(f"Pre-fetching float data for {len(tickers)} tickers...")
    float_cache = {}
    for ticker in tickers:
        try:
            fs = fetch_float_shares(ticker)
            if fs is not None:
                float_cache[ticker] = fs
        except Exception:
            pass
        time.sleep(0.2)

    # Filter tickers by float upfront
    eligible_tickers = [t for t in tickers if float_cache.get(t, float('inf')) < config.MAX_FLOAT]
    print(f"  {len(eligible_tickers)} tickers pass float filter (< {config.MAX_FLOAT / 1e6:.0f}M)")

    if not eligible_tickers:
        print("No tickers pass the float filter. Try expanding the universe.")
        return []

    # Process each ticker in bulk
    for i, ticker in enumerate(eligible_tickers):
        print(f"\n[{i + 1}/{len(eligible_tickers)}] Processing {ticker}...")

        try:
            # Fetch all intraday data in bulk
            bulk_data = fetch_bulk_intraday(ticker, start_date, end_date)
            if not bulk_data:
                print(f"  No data available for {ticker}")
                continue

            # Fetch daily highs in bulk for breakout detection
            prev_highs = fetch_previous_day_highs_bulk(ticker, start_date, end_date)

            trade_count = 0
            for date_dt, day_df, interval in bulk_data:
                # Filter to pre-market
                pm_data = filter_premarket(day_df)
                if pm_data.empty or len(pm_data) < 2:
                    continue

                # Apply filters
                passed, info = _passes_filters(ticker, pm_data, date_dt, float_cache, interval)
                if not passed:
                    continue

                # Add indicators
                pm_enriched = add_emas(pm_data, config.EMA_SHORT, config.EMA_LONG)
                pm_enriched = compute_vwap(pm_enriched)

                # Get previous day high
                date_key = date_dt.date() if hasattr(date_dt, 'date') else date_dt
                prev_day_high = prev_highs.get(date_key)

                # Detect entry signals
                signals = detect_all_signals(pm_enriched, prev_day_high=prev_day_high)
                if not signals:
                    continue

                # Take first signal
                first_signal = signals[0]
                try:
                    entry_idx = pm_enriched.index.get_loc(first_signal["index"])
                except KeyError:
                    continue
                df_after = pm_enriched.iloc[entry_idx + 1:]

                if len(df_after) == 0:
                    continue

                trade = _simulate_trade(first_signal["price"], df_after, capital, tp_pct, sl_pct)

                if trade:
                    trade["ticker"] = ticker
                    trade["date"] = date_dt.strftime("%Y-%m-%d")
                    trade["signal_type"] = first_signal["type"]
                    trade["signal_time"] = str(first_signal["index"])
                    trade["interval"] = interval
                    all_trades.append(trade)
                    trade_count += 1

            if trade_count > 0:
                print(f"  {trade_count} trades found")
            else:
                print(f"  No trades")

        except Exception as e:
            print(f"  Error processing {ticker}: {e}")

        time.sleep(0.3)  # Rate limit courtesy between tickers

    return all_trades
