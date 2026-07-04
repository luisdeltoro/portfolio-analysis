#!/usr/bin/env python3
"""Compute technical indicators for a stock ticker and write JSON to disk."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pandas_ta as ta


def fetch_yfinance_data(ticker: str, cache_ttl: int = 3600, end_date: str | None = None) -> pd.DataFrame:
    """Download ~14 months of daily OHLCV data from yfinance (file-cached).

    Args:
        ticker: Stock ticker symbol.
        cache_ttl: Cache time-to-live in seconds (default: 3600 = 1 hour).
        end_date: End date in YYYY-MM-DD format. Defaults to today.
    """
    import time
    import yfinance as yf

    cache_dir = Path(__file__).resolve().parent.parent / "output" / ".cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    # Use a date-specific cache key when a custom end date is provided
    if end_date:
        cache_path = cache_dir / f"{ticker.upper()}_{end_date}.parquet"
    else:
        cache_path = cache_dir / f"{ticker.upper()}.parquet"

    if cache_path.exists() and (time.time() - cache_path.stat().st_mtime) < cache_ttl:
        print(f"  Using cached data ({cache_path.name})")
        df = pd.read_parquet(cache_path)
        return df

    end = pd.Timestamp(end_date) if end_date else pd.Timestamp.now()
    start = end - pd.DateOffset(months=14)
    df = yf.download(ticker, start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"), progress=False, auto_adjust=True)
    if df.empty:
        raise SystemExit(f"No data returned for ticker '{ticker}'")
    # yfinance may return MultiIndex columns for single ticker
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index = pd.to_datetime(df.index)
    df = fix_unadjusted_splits(df)
    df.to_parquet(cache_path)
    return df


def fix_unadjusted_splits(df: pd.DataFrame) -> pd.DataFrame:
    """Detect and fix unadjusted splits/unit changes in historical data.

    Scans for day-over-day Close drops > 50% that Yahoo Finance didn't adjust for
    (e.g. LSE pence-to-pounds conversions). Scales all data before each discontinuity
    so the entire series uses the most recent unit.
    """
    close = df["Close"].values.copy()
    price_cols = ["Open", "High", "Low", "Close"]
    for i in range(1, len(close)):
        if close[i] == 0 or pd.isna(close[i]) or pd.isna(close[i - 1]):
            continue
        ratio = close[i - 1] / close[i]
        if ratio > 2:
            # Scale all prior rows down by the detected ratio
            for col in price_cols:
                df.iloc[:i, df.columns.get_loc(col)] = df.iloc[:i][col] / ratio
            close = df["Close"].values.copy()
            print(f"  Adjusted pre-{df.index[i].strftime('%Y-%m-%d')} prices (÷{ratio:.1f})")
    return df


def load_csv_data(path: str) -> pd.DataFrame:
    """Load OHLCV data from a CSV file with columns: Date, Open, High, Low, Close, Volume."""
    df = pd.read_csv(path, parse_dates=["Date"], index_col="Date")
    required = {"Open", "High", "Low", "Close", "Volume"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"CSV missing required columns: {missing}")
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    df = fix_unadjusted_splits(df)
    return df


def compute_pivots(df: pd.DataFrame, freq: str) -> dict:
    """Compute floor pivot points from prior period's High/Low/Close.

    Args:
        df: DataFrame with DatetimeIndex and High, Low, Close columns.
        freq: Resample frequency — 'YE' for yearly, 'QE' for quarterly.

    Returns:
        dict with pp, r1, r2, s1, s2 and source info.
    """
    resampled = df.resample(freq).agg({"High": "max", "Low": "min", "Close": "last"})
    resampled = resampled.dropna()
    if len(resampled) < 2:
        return None

    prior = resampled.iloc[-2]
    h, l, c = float(prior["High"]), float(prior["Low"]), float(prior["Close"])
    pp = (h + l + c) / 3
    r1 = 2 * pp - l
    r2 = pp + (h - l)
    s1 = 2 * pp - h
    s2 = pp - (h - l)

    period_end = resampled.index[-2]
    if freq == "YE":
        source = {"year": int(period_end.year), "high": round(h, 2), "low": round(l, 2), "close": round(c, 2)}
    else:
        q = (period_end.month - 1) // 3 + 1
        source = {"quarter": f"Q{q} {period_end.year}", "high": round(h, 2), "low": round(l, 2), "close": round(c, 2)}

    return {
        "pp": round(pp, 2),
        "r1": round(r1, 2),
        "r2": round(r2, 2),
        "s1": round(s1, 2),
        "s2": round(s2, 2),
        "source": source,
    }


def series_to_list(s: pd.Series) -> list:
    """Convert a pandas Series to a JSON-safe list of floats (NaN → None)."""
    return [None if pd.isna(v) else round(float(v), 4) for v in s]


def compute_indicators(ticker: str, df: pd.DataFrame) -> dict:
    """Compute all technical indicators and return the result dict."""
    close = df["Close"]
    high = df["High"]
    low = df["Low"]

    # EMAs
    ema_periods = [21, 50, 100, 200]
    emas = {}
    for p in ema_periods:
        s = ta.ema(close, length=p)
        emas[str(p)] = {"current": round(float(s.iloc[-1]), 2) if pd.notna(s.iloc[-1]) else None, "series": series_to_list(s)}

    # Bollinger Bands
    bb = ta.bbands(close, length=20, std=2.0)
    bb_upper = bb.iloc[:, 2]  # BBU
    bb_middle = bb.iloc[:, 1]  # BBM
    bb_lower = bb.iloc[:, 0]  # BBL

    # RSI
    rsi = ta.rsi(close, length=14)

    # MACD
    macd_df = ta.macd(close, fast=12, slow=26, signal=9)
    macd_line = macd_df.iloc[:, 0]
    macd_hist = macd_df.iloc[:, 1]
    macd_signal = macd_df.iloc[:, 2]

    # Stochastic
    stoch = ta.stoch(high, low, close, k=14, d=3, smooth_k=3)
    stoch_k = stoch.iloc[:, 0]
    stoch_d = stoch.iloc[:, 1]

    # Pivots
    yearly = compute_pivots(df, "YE")
    quarterly = compute_pivots(df, "QE")

    dates = [d.strftime("%Y-%m-%d") for d in df.index]

    result = {
        "ticker": ticker,
        "generated_at": datetime.now().isoformat(),
        "current_price": round(float(close.iloc[-1]), 2),
        "price_data": {
            "dates": dates,
            "open": series_to_list(df["Open"]),
            "high": series_to_list(df["High"]),
            "low": series_to_list(df["Low"]),
            "close": series_to_list(df["Close"]),
            "volume": [int(v) if pd.notna(v) else None for v in df["Volume"]],
        },
        "ema": emas,
        "bollinger_bands": {
            "period": 20,
            "std_dev": 2,
            "upper": {"current": round(float(bb_upper.iloc[-1]), 2), "series": series_to_list(bb_upper)},
            "middle": {"current": round(float(bb_middle.iloc[-1]), 2), "series": series_to_list(bb_middle)},
            "lower": {"current": round(float(bb_lower.iloc[-1]), 2), "series": series_to_list(bb_lower)},
        },
        "rsi": {
            "period": 14,
            "current": round(float(rsi.iloc[-1]), 2) if pd.notna(rsi.iloc[-1]) else None,
            "series": series_to_list(rsi),
        },
        "macd": {
            "macd": round(float(macd_line.iloc[-1]), 2) if pd.notna(macd_line.iloc[-1]) else None,
            "signal": round(float(macd_signal.iloc[-1]), 2) if pd.notna(macd_signal.iloc[-1]) else None,
            "histogram": round(float(macd_hist.iloc[-1]), 2) if pd.notna(macd_hist.iloc[-1]) else None,
            "macd_series": series_to_list(macd_line),
            "signal_series": series_to_list(macd_signal),
            "histogram_series": series_to_list(macd_hist),
        },
        "stochastic": {
            "k": round(float(stoch_k.iloc[-1]), 2) if pd.notna(stoch_k.iloc[-1]) else None,
            "d": round(float(stoch_d.iloc[-1]), 2) if pd.notna(stoch_d.iloc[-1]) else None,
        },
        "pivots": {
            "yearly": yearly,
            "quarterly": quarterly,
        },
    }
    return result


def main():
    parser = argparse.ArgumentParser(description="Compute technical indicators for a stock ticker.")
    parser.add_argument("ticker", help="Stock ticker symbol (e.g. AMZN)")
    parser.add_argument("--file", help="Path to CSV file with OHLCV data instead of yfinance")
    parser.add_argument("--no-cache", action="store_true", help="Bypass cache and force a fresh download")
    parser.add_argument("--cache-ttl", type=int, default=3600, metavar="SECONDS",
                        help="Cache time-to-live in seconds (default: 3600 = 1 hour)")
    parser.add_argument("--end-date", metavar="YYYY-MM-DD",
                        help="End date for data (default: today). Use to analyse as of a past date.")
    args = parser.parse_args()

    ticker = args.ticker.upper()

    if args.file:
        print(f"Loading data from {args.file}...")
        df = load_csv_data(args.file)
    else:
        ttl = 0 if args.no_cache else args.cache_ttl
        label = f" (as of {args.end_date})" if args.end_date else ""
        print(f"Downloading {ticker} data from yfinance{label}...")
        df = fetch_yfinance_data(ticker, cache_ttl=ttl, end_date=args.end_date)

    print(f"Computing indicators on {len(df)} bars...")
    result = compute_indicators(ticker, df)

    output_dir = Path(__file__).resolve().parent.parent / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"{ticker}_indicators.json"
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\nSaved: {output_path}")
    print(f"Ticker: {ticker}")
    print(f"Price:  {result['current_price']}")
    print(f"RSI:    {result['rsi']['current']}")
    print(f"MACD:   {result['macd']['macd']} / Signal: {result['macd']['signal']}")
    if result["pivots"]["yearly"]:
        yp = result["pivots"]["yearly"]
        print(f"Yearly Pivot: PP={yp['pp']}  S1={yp['s1']}  R1={yp['r1']}")
    if result["pivots"]["quarterly"]:
        qp = result["pivots"]["quarterly"]
        print(f"Quarterly Pivot: PP={qp['pp']}  S1={qp['s1']}  R1={qp['r1']}")


if __name__ == "__main__":
    main()
