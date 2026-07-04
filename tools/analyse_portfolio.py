#!/usr/bin/env python3
"""Analyse an entire portfolio: parse ticker files, compute indicators, and generate charts.

Accepts a single file, multiple files, or a directory containing .txt portfolio files.
Portfolio files use the format: ###CATEGORY,EXCHANGE:TICKER,...,###CATEGORY,...
"""

import argparse
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

from indicators import fetch_yfinance_data, compute_indicators
from chart import build_chart
from chart_interactive import build_interactive_chart

# Default cache TTL for portfolio runs (24 hours).
# Processing many tickers benefits from a longer cache window.
DEFAULT_CACHE_TTL = 86400  # seconds

# Map portfolio exchange prefixes to Yahoo Finance ticker suffixes.
# Add new entries here when you encounter unsupported exchanges.
EXCHANGE_TO_YAHOO_SUFFIX = {
    "TSX": ".TO",
    "TSXV": ".V",
    "CSE": ".CN",
    "LSE": ".L",
    "LSX": ".L",
    "ASX": ".AX",
    "MIL": ".MI",
    "FRA": ".F",
    "GETTEX": ".DE",
    # US exchanges need no suffix
    "NYSE": "",
    "NASDAQ": "",
    "AMEX": "",
    "OTC": "",
}

# Explicit overrides for tickers whose Yahoo symbol differs entirely.
# Format: "EXCHANGE:TICKER" -> "YAHOO_TICKER"
TICKER_OVERRIDES = {
    "LSX:EWG2LD": "SGBS.L",
}


def to_yahoo_ticker(exchange: str, ticker: str) -> str:
    """Convert an exchange:ticker pair to a Yahoo Finance compatible ticker."""
    key = f"{exchange}:{ticker}"
    if key in TICKER_OVERRIDES:
        return TICKER_OVERRIDES[key]

    suffix = EXCHANGE_TO_YAHOO_SUFFIX.get(exchange, "")
    if suffix:
        return f"{ticker}{suffix}"
    return ticker


def parse_portfolio_file(path: Path) -> list[dict]:
    """Parse a portfolio .txt file and return a list of {category, exchange, ticker} dicts."""
    text = path.read_text().strip()
    entries = []
    category = "Uncategorized"

    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        if token.startswith("###"):
            category = token.lstrip("#").strip()
            continue
        if ":" in token:
            exchange, ticker = token.split(":", 1)
        else:
            exchange, ticker = "", token
        entries.append({"category": category, "exchange": exchange, "ticker": ticker})

    return entries


def collect_tickers(inputs: list[str]) -> list[dict]:
    """Collect tickers from a mix of files and directories."""
    entries = []
    for inp in inputs:
        p = Path(inp)
        if p.is_dir():
            for f in sorted(p.glob("*.txt")):
                entries.extend(parse_portfolio_file(f))
        elif p.is_file():
            entries.extend(parse_portfolio_file(p))
        else:
            print(f"Warning: skipping '{inp}' (not a file or directory)")
    return entries


def main():
    parser = argparse.ArgumentParser(
        description="Generate indicators and charts for all stocks in portfolio file(s).",
    )
    parser.add_argument("inputs", nargs="+", help="Portfolio .txt file(s) or directory containing them")
    parser.add_argument("--no-cache", action="store_true", help="Bypass yfinance cache")
    parser.add_argument("--cache-ttl", type=int, default=DEFAULT_CACHE_TTL, metavar="SECONDS",
                        help=f"Cache TTL in seconds (default: {DEFAULT_CACHE_TTL} = 24h)")
    parser.add_argument("--skip-chart", action="store_true", help="Only compute indicators, skip chart generation")
    parser.add_argument("--end-date", metavar="YYYY-MM-DD",
                        help="End date for data (default: today). Use to analyse as of a past date.")
    args = parser.parse_args()

    entries = collect_tickers(args.inputs)
    if not entries:
        raise SystemExit("No tickers found in the provided input(s).")

    # Deduplicate by resolved Yahoo ticker, keep first occurrence
    seen = set()
    unique = []
    for e in entries:
        resolved = to_yahoo_ticker(e["exchange"], e["ticker"])
        if resolved not in seen:
            seen.add(resolved)
            unique.append(e)

    if args.end_date:
        print(f"Analysing as of {args.end_date}")
    print(f"Found {len(unique)} unique tickers across {len(entries)} total entries\n")

    output_dir = Path(__file__).resolve().parent.parent / "output"
    output_dir.mkdir(exist_ok=True)

    ttl = 0 if args.no_cache else args.cache_ttl
    succeeded = []
    failed = []

    for i, entry in enumerate(unique, 1):
        original = entry["ticker"]
        exchange = entry["exchange"]
        yahoo_ticker = to_yahoo_ticker(exchange, original)
        label = f"[{i}/{len(unique)}] {exchange}:{original}" if exchange else f"[{i}/{len(unique)}] {original}"
        if yahoo_ticker != original:
            label += f" -> {yahoo_ticker}"
        print(f"{label} ({entry['category']})")

        try:
            df = fetch_yfinance_data(yahoo_ticker, cache_ttl=ttl, end_date=args.end_date)
            result = compute_indicators(original, df)

            json_path = output_dir / f"{original}_indicators.json"
            with open(json_path, "w") as f:
                json.dump(result, f, indent=2)
            print(f"  Indicators saved: {json_path.name}")

            if not args.skip_chart:
                png_path = output_dir / f"{original}_technical.png"
                build_chart(result, png_path)
                html_path = output_dir / f"{original}_technical.html"
                build_interactive_chart(result, html_path)

            succeeded.append(original)
        except (SystemExit, Exception) as e:
            print(f"  FAILED: {e}")
            failed.append(original)

        print()

    print("=" * 50)
    print(f"Done: {len(succeeded)} succeeded, {len(failed)} failed")
    if failed:
        print(f"Failed tickers: {', '.join(failed)}")


if __name__ == "__main__":
    main()
