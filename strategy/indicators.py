"""
Technical indicators: EMA, VWAP calculations on price DataFrames.
"""
import pandas as pd
import numpy as np


def compute_ema(series, period):
    """
    Compute Exponential Moving Average on a pandas Series.
    """
    return series.ewm(span=period, adjust=False).mean()


def add_emas(df, short=8, long=15):
    """
    Add EMA columns to a price DataFrame.
    Expects 'Close' column.
    Returns DataFrame with EMA_8 and EMA_15 columns added.
    """
    df = df.copy()
    df[f"EMA_{short}"] = compute_ema(df["Close"], short)
    df[f"EMA_{long}"] = compute_ema(df["Close"], long)
    return df


def compute_vwap(df):
    """
    Compute VWAP (Volume Weighted Average Price).
    Resets at the start of each trading session (by date).
    Expects columns: High, Low, Close, Volume
    """
    df = df.copy()
    # Typical price
    df["TP"] = (df["High"] + df["Low"] + df["Close"]) / 3
    df["TPxVol"] = df["TP"] * df["Volume"]

    # Group by date to reset VWAP each session
    df["_date"] = df.index.date
    df["CumTPxVol"] = df.groupby("_date")["TPxVol"].cumsum()
    df["CumVol"] = df.groupby("_date")["Volume"].cumsum()

    df["VWAP"] = np.where(df["CumVol"] > 0, df["CumTPxVol"] / df["CumVol"], df["Close"])

    df.drop(columns=["TP", "TPxVol", "_date", "CumTPxVol", "CumVol"], inplace=True)
    return df


def is_above_emas(row, short=8, long=15):
    """
    Check if the current close is above both EMAs.
    """
    ema_short_col = f"EMA_{short}"
    ema_long_col = f"EMA_{long}"
    return row["Close"] > row[ema_short_col] and row["Close"] > row[ema_long_col]
