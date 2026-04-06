"""
Market data retrieval: price data, float, and pre-market gainers.
Uses yfinance as primary source, Finnhub as secondary.
Supports multi-resolution fetching for long backtests.
"""
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz
import time
import config
from data.cache import (
    get_cached_prices, set_cached_prices,
    get_cached_float, set_cached_float,
)

ET = pytz.timezone(config.TIMEZONE)


def _best_interval_for_date(date):
    """
    Determine the best available yfinance interval given how far back the date is.
    Returns (interval_str, max_period_days).
    """
    now = datetime.now()
    if hasattr(date, 'date'):
        days_ago = (now.date() - date.date()).days if hasattr(date, 'date') else (now - date).days
    else:
        days_ago = (now.date() - date).days if hasattr(date, 'date') else (now - date).days

    if days_ago <= 29:
        return "1m"
    elif days_ago <= 59:
        return "2m"
    elif days_ago <= 729:
        return "15m"
    else:
        return "60m"


def fetch_intraday(ticker, date, interval=None, use_cache=True):
    """
    Fetch intraday data for a ticker on a given date, including pre/post market.
    Auto-selects best interval based on how far back the date is.
    Returns DataFrame with columns: Open, High, Low, Close, Volume
    """
    if interval is None:
        interval = _best_interval_for_date(date)

    date_str = date.strftime("%Y-%m-%d")

    if use_cache:
        cached = get_cached_prices(ticker, date_str, interval)
        if cached is not None and len(cached) > 0:
            return cached, interval

    start = date.strftime("%Y-%m-%d")
    end = (date + timedelta(days=1)).strftime("%Y-%m-%d")

    try:
        tk = yf.Ticker(ticker)
        df = tk.history(start=start, end=end, interval=interval, prepost=True)
        if df.empty:
            return pd.DataFrame(), interval

        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC").tz_convert(ET)
        else:
            df.index = df.index.tz_convert(ET)

        df = df[["Open", "High", "Low", "Close", "Volume"]]

        if use_cache and len(df) > 0:
            set_cached_prices(ticker, date_str, df, interval)

        return df, interval
    except Exception as e:
        print(f"Error fetching {ticker} for {date_str} ({interval}): {e}")
        return pd.DataFrame(), interval


def fetch_intraday_1m(ticker, date, use_cache=True):
    """Backwards-compatible 1m fetch."""
    df, _ = fetch_intraday(ticker, date, interval="1m", use_cache=use_cache)
    return df


def fetch_bulk_intraday(ticker, start_date, end_date):
    """
    Fetch intraday data in bulk for a date range. Uses the best interval
    available and chunks requests to respect yfinance limits:
    - 1m/2m: max 7 days per request
    - 5m/15m/30m: max 60 days per request
    - 60m: max 730 days per request
    Returns list of (date, DataFrame, interval) tuples grouped by day.
    """
    results = []
    now = datetime.now()

    # Determine which interval zones apply to our date range
    # Zone boundaries (days ago from now -> interval)
    zones = [
        (0, 7, "1m", 7),        # last 7 days: 1m, 7-day chunks
        (7, 59, "2m", 7),       # 7-59 days ago: 2m, 7-day chunks
        (59, 729, "15m", 55),   # 59-729 days ago: 15m, 55-day chunks
        (729, 9999, "60m", 200), # 729+ days ago: 60m, 200-day chunks
    ]

    for zone_start_days, zone_end_days, interval, chunk_size in zones:
        zone_start = max(start_date, now - timedelta(days=zone_end_days))
        zone_end = min(end_date, now - timedelta(days=zone_start_days))

        zone_start = zone_start.replace(hour=0, minute=0, second=0, microsecond=0)
        zone_end = zone_end.replace(hour=0, minute=0, second=0, microsecond=0)

        if zone_start > zone_end:
            continue

        # Fetch in chunks
        chunk_start = zone_start
        while chunk_start <= zone_end:
            chunk_end = min(chunk_start + timedelta(days=chunk_size), zone_end)

            try:
                tk = yf.Ticker(ticker)
                df = tk.history(
                    start=chunk_start.strftime("%Y-%m-%d"),
                    end=(chunk_end + timedelta(days=1)).strftime("%Y-%m-%d"),
                    interval=interval,
                    prepost=True,
                )
                if not df.empty:
                    if df.index.tz is None:
                        df.index = df.index.tz_localize("UTC").tz_convert(ET)
                    else:
                        df.index = df.index.tz_convert(ET)

                    df = df[["Open", "High", "Low", "Close", "Volume"]]

                    for date_val, day_df in df.groupby(df.index.date):
                        if day_df.index[0].weekday() < 5:
                            results.append((
                                datetime.combine(date_val, datetime.min.time()),
                                day_df,
                                interval,
                            ))
            except Exception as e:
                print(f"  Chunk error {ticker} ({interval}, "
                      f"{chunk_start.strftime('%Y-%m-%d')} to {chunk_end.strftime('%Y-%m-%d')}): {e}")

            chunk_start = chunk_end + timedelta(days=1)
            time.sleep(0.3)

    results.sort(key=lambda x: x[0])
    return results


def filter_premarket(df):
    """
    Filter a DataFrame to only pre-market candles (4:00 AM - 9:30 AM ET).
    """
    if df.empty:
        return df

    pm_start = df.index.normalize() + pd.Timedelta(hours=config.PREMARKET_START_HOUR, minutes=config.PREMARKET_START_MIN)
    pm_end = df.index.normalize() + pd.Timedelta(hours=config.PREMARKET_END_HOUR, minutes=config.PREMARKET_END_MIN)

    mask = (df.index >= pm_start[0]) & (df.index < pm_end[0])
    return df[mask]


def fetch_premarket_data(ticker, date):
    """
    Fetch only pre-market candles for a given date.
    Auto-selects best available interval.
    """
    df, interval = fetch_intraday(ticker, date)
    if df.empty:
        return df
    return filter_premarket(df)


def fetch_daily_data(ticker, start_date, end_date):
    """Fetch daily OHLCV data for a ticker over a date range."""
    try:
        tk = yf.Ticker(ticker)
        df = tk.history(
            start=start_date.strftime("%Y-%m-%d"),
            end=(end_date + timedelta(days=1)).strftime("%Y-%m-%d"),
            interval="1d",
        )
        if df.empty:
            return pd.DataFrame()
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        return df
    except Exception as e:
        print(f"Error fetching daily data for {ticker}: {e}")
        return pd.DataFrame()


def fetch_previous_day_high(ticker, date):
    """
    Get the high price from the previous trading day.
    """
    prev_date = date - timedelta(days=1)
    while prev_date.weekday() >= 5:
        prev_date -= timedelta(days=1)

    try:
        tk = yf.Ticker(ticker)
        hist = tk.history(
            start=prev_date.strftime("%Y-%m-%d"),
            end=date.strftime("%Y-%m-%d"),
            interval="1d",
        )
        if not hist.empty:
            return hist["High"].iloc[-1]
    except Exception:
        pass
    return None


def fetch_previous_day_highs_bulk(ticker, start_date, end_date):
    """
    Fetch daily highs in bulk and return a dict of {date: high_price}.
    Much more efficient than per-day calls for backtesting.
    """
    try:
        tk = yf.Ticker(ticker)
        hist = tk.history(
            start=(start_date - timedelta(days=5)).strftime("%Y-%m-%d"),
            end=(end_date + timedelta(days=1)).strftime("%Y-%m-%d"),
            interval="1d",
        )
        if hist.empty:
            return {}

        highs = {}
        dates = hist.index.tolist()
        for i in range(1, len(dates)):
            # Map each date to the previous day's high
            highs[dates[i].date() if hasattr(dates[i], 'date') else dates[i]] = hist["High"].iloc[i - 1]
        return highs
    except Exception:
        return {}


def fetch_float_shares(ticker):
    """
    Get float shares for a ticker. Checks cache first, then yfinance.
    """
    cached = get_cached_float(ticker)
    if cached is not None:
        return cached

    try:
        tk = yf.Ticker(ticker)
        info = tk.info
        float_shares = info.get("floatShares")
        if float_shares is not None:
            set_cached_float(ticker, float_shares)
            return float_shares
    except Exception as e:
        print(f"Error fetching float for {ticker}: {e}")

    return None


def fetch_premarket_gainers():
    """
    Get a list of potential small-cap pre-market movers.
    """
    try:
        screener = yf.Screener()
        screener.set_predefined_body("small_cap_gainers")
        result = screener.response
        quotes = result.get("quotes", [])
        tickers = [q["symbol"] for q in quotes if q.get("symbol")]
        return tickers[:50]
    except Exception:
        pass
    return _get_small_cap_universe()


def _get_small_cap_universe():
    """
    Universe of commonly traded US small caps for backtesting.
    Expanded list covering stocks that have been in the $4-15 range over 3 years.
    """
    return [
        "SOFI", "MARA", "RIOT", "OPEN", "SKLZ", "WISH", "CLOV",
        "BB", "NOK", "SNDL", "TLRY", "ACB", "PLUG", "FCEL", "BLNK",
        "WKHS", "RIDE", "NKLA", "QS", "LAZR", "ASTS", "IONQ",
        "RKLB", "SPCE", "JOBY", "DNA", "ME",
        "GEVO", "CLNE", "STEM", "ARRY", "CHPT", "LCID",
        "BGFV", "ATER", "BBIG", "PRTS", "MNMD", "HIMS",
        "AFRM", "BYND", "COUR", "DM", "GENI", "MAPS",
        "MVST", "OPAD", "PAYO", "RBOT", "TTCF", "VLD",
    ]


def fetch_multi_day_intraday(ticker, start_date, end_date):
    """
    Fetch intraday data across multiple days for backtesting.
    Returns combined DataFrame.
    """
    all_data = []
    current = start_date
    while current <= end_date:
        if current.weekday() < 5:
            df, _ = fetch_intraday(ticker, current)
            if not df.empty:
                all_data.append(df)
            time.sleep(0.5)
        current += timedelta(days=1)

    if all_data:
        return pd.concat(all_data).sort_index()
    return pd.DataFrame()
