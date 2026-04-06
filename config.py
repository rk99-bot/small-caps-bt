"""
Configuration for Small Cap Pre-Market Trading Strategy
"""
import os

# --- API Keys (set as environment variables) ---
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")
ALPHA_VANTAGE_API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY", "")

# --- Strategy Parameters ---
PRICE_MIN = 4.0
PRICE_MAX = 15.0
MAX_FLOAT = 25_000_000  # 25 million shares
MIN_VOLUME_1MIN = 10_000  # minimum volume on a 1-min candle
EMA_SHORT = 8
EMA_LONG = 15

# --- Pre-Market Window (Eastern Time) ---
PREMARKET_START_HOUR = 4
PREMARKET_START_MIN = 0
PREMARKET_END_HOUR = 9
PREMARKET_END_MIN = 30

# --- Backtest Defaults ---
DEFAULT_CAPITAL = 10_000
DEFAULT_TAKE_PROFIT_PCT = 5.0   # percent
DEFAULT_STOP_LOSS_PCT = 2.0     # percent
DEFAULT_POSITION_SIZE_PCT = 10.0  # percent of capital per trade

# --- Sentiment ---
SENTIMENT_THRESHOLD = 0.1  # TextBlob polarity threshold for "positive"

# --- Screener ---
SCREENER_POLL_INTERVAL_SEC = 60  # seconds between screener polls
TIMEZONE = "US/Eastern"

# --- Dashboard ---
DASHBOARD_REFRESH_SEC = 60

# --- Paths ---
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "cache.db")
TRADE_LOG_PATH = os.path.join(os.path.dirname(__file__), "backtest", "trade_log.csv")
ALERTS_DB_PATH = os.path.join(os.path.dirname(__file__), "data", "alerts.db")
