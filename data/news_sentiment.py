"""
News sentiment scoring for stock tickers.
Uses Finnhub for news headlines, TextBlob for sentiment analysis.
Falls back to yfinance news if Finnhub key is not set.
"""
import json
from datetime import datetime, timedelta
from textblob import TextBlob
import config
from data.cache import get_cached_sentiment, set_cached_sentiment

try:
    import finnhub
    _finnhub_client = finnhub.Client(api_key=config.FINNHUB_API_KEY) if config.FINNHUB_API_KEY else None
except ImportError:
    _finnhub_client = None


def _fetch_finnhub_news(ticker, date):
    """Fetch news from Finnhub for a ticker around the given date."""
    if not _finnhub_client:
        return []

    from_date = (date - timedelta(days=2)).strftime("%Y-%m-%d")
    to_date = date.strftime("%Y-%m-%d")

    try:
        news = _finnhub_client.company_news(ticker, _from=from_date, to=to_date)
        return [{"headline": n.get("headline", ""), "summary": n.get("summary", "")} for n in news[:20]]
    except Exception:
        return []


def _fetch_yfinance_news(ticker):
    """Fallback: fetch news via yfinance."""
    try:
        import yfinance as yf
        tk = yf.Ticker(ticker)
        news = tk.news or []
        return [{"headline": n.get("title", ""), "summary": n.get("publisher", "")} for n in news[:10]]
    except Exception:
        return []


def _score_headlines(articles):
    """
    Score a list of news articles using TextBlob sentiment.
    Returns average polarity score (-1 to 1) and list of headline strings.
    """
    if not articles:
        return 0.0, []

    scores = []
    headlines = []
    for article in articles:
        text = article.get("headline", "")
        if not text:
            continue
        headlines.append(text)
        blob = TextBlob(text)
        scores.append(blob.sentiment.polarity)

    if not scores:
        return 0.0, []

    avg_score = sum(scores) / len(scores)
    return avg_score, headlines


def get_sentiment(ticker, date):
    """
    Get sentiment score for a ticker on a given date.
    Returns dict with 'score' and 'headlines', or None if no news found.
    Uses cache to avoid redundant API calls.
    """
    date_str = date.strftime("%Y-%m-%d")

    # Check cache
    cached = get_cached_sentiment(ticker, date_str)
    if cached is not None:
        return cached

    # Fetch news
    articles = _fetch_finnhub_news(ticker, date)
    if not articles:
        articles = _fetch_yfinance_news(ticker)

    if not articles:
        return None

    score, headlines = _score_headlines(articles)

    # Cache the result
    set_cached_sentiment(ticker, date_str, score, headlines)

    return {"score": score, "headlines": headlines}
