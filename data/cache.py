"""
SQLite-backed cache for market data, float info, and sentiment scores.
Respects API rate limits by avoiding redundant fetches.
"""
import sqlite3
import json
import time
from datetime import datetime, timedelta
import pandas as pd
import config


def get_connection():
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS price_cache (
            ticker TEXT,
            date TEXT,
            interval TEXT,
            data TEXT,
            fetched_at REAL,
            PRIMARY KEY (ticker, date, interval)
        );
        CREATE TABLE IF NOT EXISTS float_cache (
            ticker TEXT PRIMARY KEY,
            float_shares REAL,
            fetched_at REAL
        );
        CREATE TABLE IF NOT EXISTS sentiment_cache (
            ticker TEXT,
            date TEXT,
            score REAL,
            headlines TEXT,
            fetched_at REAL,
            PRIMARY KEY (ticker, date)
        );
    """)
    conn.close()


def get_cached_prices(ticker, date_str, interval="1m"):
    conn = get_connection()
    row = conn.execute(
        "SELECT data FROM price_cache WHERE ticker=? AND date=? AND interval=?",
        (ticker, date_str, interval),
    ).fetchone()
    conn.close()
    if row:
        return pd.read_json(row[0], orient="split")
    return None


def set_cached_prices(ticker, date_str, df, interval="1m"):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO price_cache (ticker, date, interval, data, fetched_at) VALUES (?,?,?,?,?)",
        (ticker, date_str, interval, df.to_json(orient="split", date_format="iso"), time.time()),
    )
    conn.commit()
    conn.close()


def get_cached_float(ticker, max_age_hours=24):
    conn = get_connection()
    row = conn.execute(
        "SELECT float_shares, fetched_at FROM float_cache WHERE ticker=?",
        (ticker,),
    ).fetchone()
    conn.close()
    if row and (time.time() - row[1]) < max_age_hours * 3600:
        return row[0]
    return None


def set_cached_float(ticker, float_shares):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO float_cache (ticker, float_shares, fetched_at) VALUES (?,?,?)",
        (ticker, float_shares, time.time()),
    )
    conn.commit()
    conn.close()


def get_cached_sentiment(ticker, date_str):
    conn = get_connection()
    row = conn.execute(
        "SELECT score, headlines FROM sentiment_cache WHERE ticker=? AND date=?",
        (ticker, date_str),
    ).fetchone()
    conn.close()
    if row:
        return {"score": row[0], "headlines": json.loads(row[1])}
    return None


def set_cached_sentiment(ticker, date_str, score, headlines):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO sentiment_cache (ticker, date, score, headlines, fetched_at) VALUES (?,?,?,?,?)",
        (ticker, date_str, score, json.dumps(headlines), time.time()),
    )
    conn.commit()
    conn.close()


# Initialize the database on import
init_db()
