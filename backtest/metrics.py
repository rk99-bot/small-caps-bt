"""
Performance metrics for backtesting results.
"""
import pandas as pd
import numpy as np


def compute_metrics(trades):
    """
    Compute performance metrics from a list of trade dicts.
    Each trade should have: entry_price, exit_price, pnl, pnl_pct, capital_used

    Returns a dict of metrics.
    """
    if not trades:
        return {
            "total_trades": 0,
            "win_rate": 0.0,
            "total_pnl": 0.0,
            "avg_pnl": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0,
            "sharpe_ratio": 0.0,
        }

    df = pd.DataFrame(trades)

    wins = df[df["pnl"] > 0]
    losses = df[df["pnl"] <= 0]

    total_pnl = df["pnl"].sum()
    gross_profit = wins["pnl"].sum() if len(wins) > 0 else 0
    gross_loss = abs(losses["pnl"].sum()) if len(losses) > 0 else 0

    # Profit factor
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf") if gross_profit > 0 else 0

    # Drawdown
    cumulative_pnl = df["pnl"].cumsum()
    running_max = cumulative_pnl.cummax()
    drawdown = cumulative_pnl - running_max
    max_drawdown = abs(drawdown.min()) if len(drawdown) > 0 else 0

    # Sharpe ratio (annualized, assuming ~252 trading days)
    if len(df) > 1 and df["pnl_pct"].std() > 0:
        sharpe = (df["pnl_pct"].mean() / df["pnl_pct"].std()) * np.sqrt(252)
    else:
        sharpe = 0.0

    return {
        "total_trades": len(df),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": len(wins) / len(df) * 100,
        "total_pnl": round(total_pnl, 2),
        "avg_pnl": round(df["pnl"].mean(), 2),
        "avg_win": round(wins["pnl"].mean(), 2) if len(wins) > 0 else 0,
        "avg_loss": round(losses["pnl"].mean(), 2) if len(losses) > 0 else 0,
        "best_trade": round(df["pnl"].max(), 2),
        "worst_trade": round(df["pnl"].min(), 2),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown": round(max_drawdown, 2),
        "sharpe_ratio": round(sharpe, 2),
        "avg_hold_bars": int(df["hold_bars"].mean()) if "hold_bars" in df.columns else 0,
    }


def trades_to_dataframe(trades):
    """Convert trade list to a formatted DataFrame for display/export."""
    if not trades:
        return pd.DataFrame()

    df = pd.DataFrame(trades)
    cols = ["date", "ticker", "signal_type", "entry_price", "exit_price",
            "pnl", "pnl_pct", "hold_bars"]
    available = [c for c in cols if c in df.columns]
    return df[available]


def print_metrics(metrics):
    """Pretty-print metrics to console."""
    print("\n" + "=" * 50)
    print("  BACKTEST RESULTS")
    print("=" * 50)
    print(f"  Total Trades:    {metrics['total_trades']}")
    print(f"  Win Rate:        {metrics['win_rate']:.1f}%")
    print(f"  Total P&L:       ${metrics['total_pnl']:,.2f}")
    print(f"  Avg P&L/Trade:   ${metrics['avg_pnl']:,.2f}")
    print(f"  Avg Win:         ${metrics['avg_win']:,.2f}")
    print(f"  Avg Loss:        ${metrics['avg_loss']:,.2f}")
    print(f"  Best Trade:      ${metrics.get('best_trade', 0):,.2f}")
    print(f"  Worst Trade:     ${metrics.get('worst_trade', 0):,.2f}")
    print(f"  Profit Factor:   {metrics['profit_factor']:.2f}")
    print(f"  Max Drawdown:    ${metrics['max_drawdown']:,.2f}")
    print(f"  Sharpe Ratio:    {metrics['sharpe_ratio']:.2f}")
    if metrics.get("avg_hold_bars"):
        print(f"  Avg Hold (bars): {metrics['avg_hold_bars']}")
    print("=" * 50 + "\n")
