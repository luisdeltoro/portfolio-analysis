#!/usr/bin/env python3
"""Read a technical indicators JSON file and generate a PNG chart."""

import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
from datetime import datetime


def load_indicators(path: str) -> dict:
    """Load indicator data from JSON file."""
    with open(path) as f:
        return json.load(f)


def build_chart(data: dict, output_path: Path):
    """Build and save the technical analysis chart."""
    dates_str = data["price_data"]["dates"]
    dates = [datetime.strptime(d, "%Y-%m-%d") for d in dates_str]
    close = np.array(data["price_data"]["close"], dtype=float)

    bg_color = "#1a1a2e"
    grid_color = "#2a2a4e"
    text_color = "#e0e0e0"

    fig, (ax_price, ax_macd, ax_rsi) = plt.subplots(
        3, 1, figsize=(16, 12), gridspec_kw={"height_ratios": [70, 15, 15]},
        facecolor=bg_color, sharex=True,
    )

    for ax in (ax_price, ax_macd, ax_rsi):
        ax.set_facecolor(bg_color)
        ax.tick_params(colors=text_color)
        ax.grid(True, color=grid_color, alpha=0.5, linewidth=0.5)
        for spine in ax.spines.values():
            spine.set_color(grid_color)

    # --- Price panel ---
    ax_price.plot(dates, close, color="#ffffff", linewidth=1.2, label="Close", zorder=5)

    # EMAs
    ema_colors = {"21": "#f5a623", "50": "#4fc3f7", "100": "#ab47bc", "200": "#e53935"}
    for period, color in ema_colors.items():
        series = data["ema"][period]["series"]
        vals = np.array(series, dtype=float)
        ax_price.plot(dates, vals, color=color, linewidth=1, label=f"EMA {period}", alpha=0.85)

    # Bollinger Bands
    bb = data["bollinger_bands"]
    bb_upper = np.array(bb["upper"]["series"], dtype=float)
    bb_middle = np.array(bb["middle"]["series"], dtype=float)
    bb_lower = np.array(bb["lower"]["series"], dtype=float)
    ax_price.plot(dates, bb_upper, color="#9c27b0", linewidth=0.8, linestyle="--", alpha=0.7)
    ax_price.plot(dates, bb_lower, color="#9c27b0", linewidth=0.8, linestyle="--", alpha=0.7)
    ax_price.plot(dates, bb_middle, color="#9c27b0", linewidth=0.6, linestyle=":", alpha=0.5)
    ax_price.fill_between(dates, bb_upper, bb_lower, color="#9c27b0", alpha=0.08)

    # Pivot lines
    y_min, y_max = np.nanmin(close) * 0.95, np.nanmax(close) * 1.05
    pivot_label_x = dates[-1]

    if data["pivots"].get("yearly"):
        yp = data["pivots"]["yearly"]
        pivot_colors = {"pp": "#ffeb3b", "r1": "#ff5252", "r2": "#ff1744", "s1": "#69f0ae", "s2": "#00e676"}
        for key, color in pivot_colors.items():
            val = yp[key]
            if y_min <= val <= y_max:
                ax_price.axhline(y=val, color=color, linewidth=1, linestyle="-", alpha=0.7)
                ax_price.text(pivot_label_x, val, f" Y-{key.upper()} {val:.0f}", color=color,
                              fontsize=7, va="bottom", ha="left", alpha=0.9)

    if data["pivots"].get("quarterly"):
        qp = data["pivots"]["quarterly"]
        pivot_colors_q = {"pp": "#fff176", "r1": "#ef9a9a", "r2": "#e57373", "s1": "#a5d6a7", "s2": "#81c784"}
        for key, color in pivot_colors_q.items():
            val = qp[key]
            if y_min <= val <= y_max:
                ax_price.axhline(y=val, color=color, linewidth=0.8, linestyle="-.", alpha=0.6)
                ax_price.text(pivot_label_x, val, f" Q-{key.upper()} {val:.0f}", color=color,
                              fontsize=7, va="top", ha="left", alpha=0.8)

    # Info box
    info_lines = [
        f"{data['ticker']}  ${data['current_price']:.2f}",
        f"RSI: {data['rsi']['current']}",
        f"MACD: {data['macd']['macd']} / Sig: {data['macd']['signal']}",
        f"Stoch: K={data['stochastic']['k']} D={data['stochastic']['d']}",
    ]
    for i, period in enumerate(["21", "50", "100", "200"]):
        info_lines.append(f"EMA{period}: {data['ema'][period]['current']}")

    info_text = "\n".join(info_lines)
    props = dict(boxstyle="round,pad=0.5", facecolor="#0d0d1a", edgecolor=grid_color, alpha=0.9)
    ax_price.text(0.01, 0.98, info_text, transform=ax_price.transAxes, fontsize=8,
                  verticalalignment="top", color=text_color, fontfamily="monospace", bbox=props)

    ax_price.set_ylabel("Price ($)", color=text_color)
    ax_price.set_title(f"{data['ticker']} — Technical Analysis", color=text_color, fontsize=14, pad=10)
    ax_price.legend(loc="upper right", fontsize=7, facecolor=bg_color, edgecolor=grid_color,
                    labelcolor=text_color, ncol=3)

    # --- MACD panel ---
    macd_series = data["macd"].get("macd_series", [])
    signal_series = data["macd"].get("signal_series", [])
    hist_series = data["macd"].get("histogram_series", [])

    if macd_series:
        macd_vals = np.array(macd_series, dtype=float)
        signal_vals = np.array(signal_series, dtype=float)
        hist_vals = np.array(hist_series, dtype=float)

        ax_macd.plot(dates, macd_vals, color="#4fc3f7", linewidth=1.2, label="MACD")
        ax_macd.plot(dates, signal_vals, color="#f5a623", linewidth=1.2, label="Signal")

        hist_colors = ["#69f0ae" if (v >= 0 or np.isnan(v)) else "#ff5252" for v in hist_vals]
        ax_macd.bar(dates, hist_vals, color=hist_colors, alpha=0.6, width=1.0, label="Histogram")

        ax_macd.axhline(y=0, color=text_color, linewidth=0.5, linestyle=":", alpha=0.3)

    ax_macd.set_ylabel("MACD (12/26/9)", color=text_color)
    ax_macd.legend(loc="upper right", fontsize=7, facecolor=bg_color, edgecolor=grid_color,
                   labelcolor=text_color, ncol=3)

    # --- RSI panel ---
    rsi_series = np.array(data["rsi"]["series"], dtype=float)
    ax_rsi.plot(dates, rsi_series, color="#4fc3f7", linewidth=1.2)
    ax_rsi.axhline(y=70, color="#ff5252", linewidth=0.8, linestyle="--", alpha=0.7)
    ax_rsi.axhline(y=30, color="#69f0ae", linewidth=0.8, linestyle="--", alpha=0.7)
    ax_rsi.axhline(y=50, color=text_color, linewidth=0.5, linestyle=":", alpha=0.3)
    ax_rsi.fill_between(dates, 70, 100, color="#ff5252", alpha=0.08)
    ax_rsi.fill_between(dates, 0, 30, color="#69f0ae", alpha=0.08)
    ax_rsi.set_ylim(0, 100)
    ax_rsi.set_ylabel("RSI (14)", color=text_color)
    ax_rsi.set_xlabel("Date", color=text_color)

    ax_rsi.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax_rsi.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    fig.autofmt_xdate(rotation=30)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, facecolor=bg_color, bbox_inches="tight")
    plt.close(fig)
    print(f"Chart saved: {output_path}")


def open_file(path: Path):
    """Open a file with the system default viewer."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", str(path)])
        elif system == "Linux":
            subprocess.Popen(["xdg-open", str(path)])
        elif system == "Windows":
            subprocess.Popen(["start", "", str(path)], shell=True)
    except Exception:
        pass  # Non-critical — user can open manually


def main():
    parser = argparse.ArgumentParser(description="Generate a technical analysis chart from indicator JSON.")
    parser.add_argument("ticker", nargs="?", help="Ticker symbol (looks for output/<TICKER>_indicators.json)")
    parser.add_argument("--file", help="Explicit path to indicators JSON file")
    args = parser.parse_args()

    if args.file:
        json_path = Path(args.file)
    elif args.ticker:
        json_path = Path(__file__).resolve().parent.parent / "output" / f"{args.ticker.upper()}_indicators.json"
    else:
        parser.error("Provide a ticker or --file path")

    if not json_path.exists():
        raise SystemExit(f"File not found: {json_path}")

    data = load_indicators(str(json_path))
    ticker = data["ticker"]

    output_dir = Path(__file__).resolve().parent.parent / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"{ticker}_technical.png"

    build_chart(data, output_path)
    open_file(output_path)


if __name__ == "__main__":
    main()
