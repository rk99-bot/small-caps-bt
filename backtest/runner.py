"""
CLI runner for the backtesting engine.
Usage: python -m backtest.runner --start 2025-03-01 --end 2025-03-31 --capital 10000
"""
import argparse
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from backtest.engine import run_backtest
from backtest.metrics import compute_metrics, print_metrics, trades_to_dataframe


def main():
    parser = argparse.ArgumentParser(description="Backtest Small Cap Pre-Market Strategy")
    parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--capital", type=float, default=config.DEFAULT_CAPITAL,
                        help=f"Starting capital (default: ${config.DEFAULT_CAPITAL:,.0f})")
    parser.add_argument("--tp", type=float, default=config.DEFAULT_TAKE_PROFIT_PCT,
                        help=f"Take profit %% (default: {config.DEFAULT_TAKE_PROFIT_PCT}%%)")
    parser.add_argument("--sl", type=float, default=config.DEFAULT_STOP_LOSS_PCT,
                        help=f"Stop loss %% (default: {config.DEFAULT_STOP_LOSS_PCT}%%)")
    parser.add_argument("--tickers", nargs="*", default=None,
                        help="Specific tickers to test (default: auto-select universe)")
    parser.add_argument("--output", default=config.TRADE_LOG_PATH,
                        help="Path to save trade log CSV")

    args = parser.parse_args()

    start_date = datetime.strptime(args.start, "%Y-%m-%d")
    end_date = datetime.strptime(args.end, "%Y-%m-%d")

    print(f"\nBacktest: {args.start} to {args.end}")
    print(f"Capital: ${args.capital:,.0f} | TP: {args.tp}% | SL: {args.sl}%")
    if args.tickers:
        print(f"Tickers: {', '.join(args.tickers)}")
    print()

    # Run backtest
    trades = run_backtest(
        start_date=start_date,
        end_date=end_date,
        capital=args.capital,
        tp_pct=args.tp,
        sl_pct=args.sl,
        tickers=args.tickers,
    )

    # Compute and display metrics
    metrics = compute_metrics(trades)
    print_metrics(metrics)

    # Save trade log
    if trades:
        df = trades_to_dataframe(trades)
        os.makedirs(os.path.dirname(args.output), exist_ok=True)
        df.to_csv(args.output, index=False)
        print(f"Trade log saved to: {args.output}")
    else:
        print("No trades were generated in this period.")


if __name__ == "__main__":
    main()
