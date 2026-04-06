"""
Entry signal detection: VWAP reclaim, breakout, and pullback entry.
"""
import pandas as pd
import numpy as np


def detect_vwap_reclaim(df):
    """
    Detect VWAP reclaim: price crosses above VWAP after being below it.
    Returns list of (index, price) tuples where reclaim signals occur.
    """
    if "VWAP" not in df.columns:
        return []

    signals = []
    below_vwap = False

    for i in range(1, len(df)):
        prev_close = df["Close"].iloc[i - 1]
        curr_close = df["Close"].iloc[i]
        vwap = df["VWAP"].iloc[i]
        prev_vwap = df["VWAP"].iloc[i - 1]

        if prev_close < prev_vwap:
            below_vwap = True

        if below_vwap and curr_close > vwap:
            signals.append({
                "type": "vwap_reclaim",
                "index": df.index[i],
                "price": curr_close,
                "vwap": vwap,
            })
            below_vwap = False

    return signals


def detect_breakout(df, premarket_high=None, prev_day_high=None):
    """
    Detect breakout: price breaks above pre-market high or previous day's high.
    Returns list of signal dicts.
    """
    signals = []

    # Track running pre-market high if not provided
    if premarket_high is None:
        running_high = df["High"].iloc[0]
    else:
        running_high = premarket_high

    for i in range(1, len(df)):
        curr_high = df["High"].iloc[i]
        curr_close = df["Close"].iloc[i]

        # Break of running pre-market high
        if premarket_high is None:
            # Update running high from previous candles
            running_high = df["High"].iloc[:i].max()

        if curr_close > running_high:
            signals.append({
                "type": "breakout_pm_high",
                "index": df.index[i],
                "price": curr_close,
                "level": running_high,
            })

        # Break of previous day high
        if prev_day_high is not None and curr_close > prev_day_high:
            signals.append({
                "type": "breakout_prev_day_high",
                "index": df.index[i],
                "price": curr_close,
                "level": prev_day_high,
            })

    return signals


def detect_pullback_entry(df):
    """
    Detect pullback entry: after a fresh breakout, price pulls back below VWAP,
    then re-enters above VWAP — entry on the re-cross.
    Returns list of signal dicts.
    """
    if "VWAP" not in df.columns:
        return []

    signals = []
    breakout_occurred = False
    pulled_back = False
    breakout_high = df["High"].iloc[0] if len(df) > 0 else 0

    for i in range(1, len(df)):
        curr_close = df["Close"].iloc[i]
        curr_high = df["High"].iloc[i]
        vwap = df["VWAP"].iloc[i]
        running_high = df["High"].iloc[:i].max()

        # Detect fresh breakout (new high)
        if curr_high > running_high * 1.001:  # small buffer to avoid noise
            breakout_occurred = True
            breakout_high = curr_high
            pulled_back = False

        # After breakout, check for pullback below VWAP
        if breakout_occurred and curr_close < vwap:
            pulled_back = True

        # After pullback, check for re-entry above VWAP
        if pulled_back and curr_close > vwap:
            signals.append({
                "type": "pullback_entry",
                "index": df.index[i],
                "price": curr_close,
                "vwap": vwap,
                "breakout_high": breakout_high,
            })
            breakout_occurred = False
            pulled_back = False

    return signals


def detect_all_signals(df, prev_day_high=None):
    """
    Run all signal detectors and return combined, deduplicated signals sorted by time.
    """
    all_signals = []

    all_signals.extend(detect_vwap_reclaim(df))
    all_signals.extend(detect_breakout(df, prev_day_high=prev_day_high))
    all_signals.extend(detect_pullback_entry(df))

    # Sort by time and deduplicate (keep first signal per candle)
    if not all_signals:
        return []

    all_signals.sort(key=lambda s: s["index"])

    # Deduplicate: only one signal per timestamp
    seen = set()
    unique = []
    for sig in all_signals:
        ts = sig["index"]
        if ts not in seen:
            seen.add(ts)
            unique.append(sig)

    return unique
