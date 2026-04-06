"""
Pre-market stock screener. Applies all filtering criteria to candidate tickers.
"""
import pandas as pd
from datetime import datetime
import config
from data.fetcher import fetch_premarket_data, fetch_float_shares
from data.news_sentiment import get_sentiment
from strategy.indicators import add_emas, compute_vwap, is_above_emas
from strategy.rules import SessionRules, is_premarket


def screen_ticker(ticker, date, session_rules=None):
    """
    Apply all screening filters to a single ticker for a given date.
    Returns a dict with filter results, or None if the ticker fails any filter.
    """
    result = {"ticker": ticker, "date": date.strftime("%Y-%m-%d"), "filters": {}}

    # --- 1. One trade per session ---
    if session_rules and not session_rules.can_trade(ticker):
        return None

    # --- 2. Fetch pre-market data ---
    pm_data = fetch_premarket_data(ticker, date)
    if pm_data.empty or len(pm_data) < 2:
        return None

    # --- 3. Price filter: $4-$15 ---
    last_price = pm_data["Close"].iloc[-1]
    if not (config.PRICE_MIN <= last_price <= config.PRICE_MAX):
        result["filters"]["price"] = False
        return None
    result["filters"]["price"] = True
    result["last_price"] = last_price

    # --- 4. Float filter: < 25M ---
    float_shares = fetch_float_shares(ticker)
    if float_shares is None or float_shares >= config.MAX_FLOAT:
        result["filters"]["float"] = False
        return None
    result["filters"]["float"] = True
    result["float_shares"] = float_shares

    # --- 5. Volume filter: > 10K on any 1-min candle ---
    high_vol_candles = pm_data[pm_data["Volume"] >= config.MIN_VOLUME_1MIN]
    if high_vol_candles.empty:
        result["filters"]["volume"] = False
        return None
    result["filters"]["volume"] = True
    result["max_1min_volume"] = int(pm_data["Volume"].max())

    # --- 6. EMA filter: above 8 and 15 EMA ---
    pm_with_ema = add_emas(pm_data, config.EMA_SHORT, config.EMA_LONG)
    latest = pm_with_ema.iloc[-1]
    if not is_above_emas(latest, config.EMA_SHORT, config.EMA_LONG):
        result["filters"]["ema"] = False
        return None
    result["filters"]["ema"] = True

    # --- 7. Sentiment filter: positive news ---
    sentiment = get_sentiment(ticker, date)
    if sentiment is None or sentiment["score"] < config.SENTIMENT_THRESHOLD:
        result["filters"]["sentiment"] = False
        return None
    result["filters"]["sentiment"] = True
    result["sentiment_score"] = sentiment["score"]
    result["headlines"] = sentiment.get("headlines", [])[:3]

    # --- All filters passed ---
    result["passed"] = True
    result["pm_data"] = pm_with_ema
    result["vwap_data"] = compute_vwap(pm_with_ema)
    return result


def screen_universe(tickers, date, session_rules=None):
    """
    Screen a list of tickers and return those that pass all filters.
    """
    passed = []
    for ticker in tickers:
        try:
            result = screen_ticker(ticker, date, session_rules)
            if result and result.get("passed"):
                passed.append(result)
        except Exception as e:
            print(f"Error screening {ticker}: {e}")
    return passed
