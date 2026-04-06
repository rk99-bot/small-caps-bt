"""
UI components for the Streamlit dashboard: stock cards and charts.
"""
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd


def create_candlestick_chart(df, ticker, signals=None):
    """
    Create a candlestick chart with EMA lines, VWAP, and signal markers.
    """
    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.7, 0.3],
    )

    # Candlesticks
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            name="Price",
        ),
        row=1, col=1,
    )

    # EMA lines
    if "EMA_8" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["EMA_8"], name="EMA 8",
                       line=dict(color="orange", width=1)),
            row=1, col=1,
        )
    if "EMA_15" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["EMA_15"], name="EMA 15",
                       line=dict(color="purple", width=1)),
            row=1, col=1,
        )

    # VWAP
    if "VWAP" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["VWAP"], name="VWAP",
                       line=dict(color="blue", width=1.5, dash="dash")),
            row=1, col=1,
        )

    # Signal markers
    if signals:
        for sig in signals:
            color_map = {
                "vwap_reclaim": "green",
                "breakout_pm_high": "blue",
                "breakout_prev_day_high": "cyan",
                "pullback_entry": "orange",
            }
            fig.add_trace(
                go.Scatter(
                    x=[sig["index"]],
                    y=[sig["price"]],
                    mode="markers",
                    marker=dict(
                        symbol="triangle-up",
                        size=14,
                        color=color_map.get(sig["type"], "red"),
                    ),
                    name=sig["type"].replace("_", " ").title(),
                    showlegend=True,
                ),
                row=1, col=1,
            )

    # Volume bars
    colors = ["red" if c < o else "green" for c, o in zip(df["Close"], df["Open"])]
    fig.add_trace(
        go.Bar(x=df.index, y=df["Volume"], name="Volume",
               marker_color=colors, opacity=0.5),
        row=2, col=1,
    )

    fig.update_layout(
        title=f"{ticker} Pre-Market",
        xaxis_rangeslider_visible=False,
        height=500,
        template="plotly_dark",
        margin=dict(l=40, r=40, t=40, b=20),
    )

    return fig


def format_number(n):
    """Format large numbers for display (e.g., 15.2M)."""
    if n is None:
        return "N/A"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(n))
