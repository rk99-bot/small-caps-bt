"""
Session-level trading rules: one-trade-per-ticker, pre-market window enforcement.
"""
from datetime import datetime
import pytz
import config

ET = pytz.timezone(config.TIMEZONE)


class SessionRules:
    """Tracks per-session trading rules."""

    def __init__(self):
        self.traded_tickers = set()

    def can_trade(self, ticker):
        """Returns True if this ticker hasn't been traded this session."""
        return ticker not in self.traded_tickers

    def mark_traded(self, ticker):
        """Record that a trade was taken on this ticker."""
        self.traded_tickers.add(ticker)

    def reset(self):
        """Reset for a new session."""
        self.traded_tickers.clear()


def is_premarket(dt):
    """
    Check if a datetime is within the pre-market window.
    Accepts both aware and naive datetimes (naive assumed ET).
    """
    if dt.tzinfo is not None:
        dt = dt.astimezone(ET)

    pm_start = dt.replace(hour=config.PREMARKET_START_HOUR, minute=config.PREMARKET_START_MIN, second=0)
    pm_end = dt.replace(hour=config.PREMARKET_END_HOUR, minute=config.PREMARKET_END_MIN, second=0)
    return pm_start <= dt < pm_end
